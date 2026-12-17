from collections import Counter, defaultdict
from decimal import Decimal

from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import SessionLocal
from app.core.deps import DB, AdminUser, CurrentUser
from app.models import (
    AlertStatus,
    AuditLog,
    FraudAlert,
    FraudPrediction,
    InvestigationCase,
    ModelVersion,
    RiskLevel,
    Transaction,
)
from app.schemas import ModelMetricsOut, ModelVersionOut, RiskAnalytics
from app.services import model_service
from app.services.monitoring_service import drift_report, live_metrics
from app.services.scoring_service import to_local

router = APIRouter(tags=["analytics & models"])


@router.get("/analytics/risk", response_model=RiskAnalytics)
def risk_analytics(_: CurrentUser, db: DB):
    total = db.scalar(select(func.count(Transaction.id))) or 0
    by_level = {k.value: v for k, v in db.execute(
        select(FraudPrediction.risk_level, func.count()).group_by(FraudPrediction.risk_level)).all()}
    open_alerts = db.scalar(select(func.count()).where(FraudAlert.status != AlertStatus.CLOSED)) or 0
    at_risk = db.scalars(select(Transaction.amount).join(FraudAlert, FraudAlert.transaction_id == Transaction.id)
                         .where(FraudAlert.status != AlertStatus.CLOSED)).all()
    avg_score = db.scalar(select(func.avg(FraudPrediction.risk_score))) or 0.0

    alert_rows = db.execute(select(FraudAlert.created_at, FraudAlert.risk_level)).all()
    per_day: dict[str, Counter] = defaultdict(Counter)
    for created, level in alert_rows:
        per_day[to_local(created).date().isoformat()][level.value] += 1

    cats = db.execute(
        select(Transaction.merchant_category, func.count(), func.avg(FraudPrediction.risk_score))
        .join(FraudPrediction).group_by(Transaction.merchant_category)
        .order_by(func.avg(FraudPrediction.risk_score).desc()).limit(8)
    ).all()
    scores = db.scalars(select(FraudPrediction.risk_score)).all()
    histogram = Counter(min(s // 10, 9) for s in scores)
    outcomes = {k.value: v for k, v in db.execute(
        select(InvestigationCase.status, func.count()).group_by(InvestigationCase.status)).all()}

    return RiskAnalytics(
        total_transactions=total,
        by_level={lvl.value: by_level.get(lvl.value, 0) for lvl in RiskLevel},
        open_alerts=open_alerts,
        amount_at_risk=sum((Decimal(a) for a in at_risk), Decimal("0")).quantize(Decimal("0.01")),
        avg_risk_score=round(float(avg_score), 2),
        alerts_per_day=[{"date": d, "medium": c.get("medium", 0), "high": c.get("high", 0)}
                        for d, c in sorted(per_day.items())][-30:],
        top_categories=[{"category": c, "transactions": n, "avg_score": round(float(s or 0), 1)} for c, n, s in cats],
        score_histogram=[{"bucket": f"{b * 10}-{b * 10 + 9 if b < 9 else 100}", "count": histogram.get(b, 0)}
                         for b in range(10)],
        case_outcomes=outcomes,
    )


@router.get("/models/metrics", response_model=ModelMetricsOut)
def model_metrics(_: CurrentUser, db: DB):
    versions = db.scalars(select(ModelVersion).order_by(ModelVersion.id.desc())).all()
    active = next((v for v in versions if v.is_active), None)
    return ModelMetricsOut(active=active, live=live_metrics(db), drift=drift_report(db), versions=versions)


@router.get("/models", response_model=list[ModelVersionOut])
def list_models(_: CurrentUser, db: DB):
    return db.scalars(select(ModelVersion).order_by(ModelVersion.id.desc())).all()


def _retrain_job(seed: int) -> None:
    with SessionLocal() as db:
        model_service.train_and_activate(db, seed=seed)


@router.post("/models/retrain", status_code=status.HTTP_202_ACCEPTED)
def retrain(admin: AdminUser, db: DB, background: BackgroundTasks, seed: int = 42):
    """Retrain on a fresh synthetic sample and activate the new version (runs in the background)."""
    if settings.USE_CELERY:
        from app.tasks import retrain_task

        retrain_task.delay(seed)
    else:
        background.add_task(_retrain_job, seed)
    db.add(AuditLog(user_id=admin.id, action="model.retrain_requested", entity_type="model", details={"seed": seed}))
    db.commit()
    return {"status": "accepted"}


@router.post("/models/{version_id}/activate", response_model=ModelVersionOut)
def activate(version_id: int, admin: AdminUser, db: DB):
    """Roll back / forward to a previously trained model version."""
    from app.ml import prediction as ml

    mv = db.get(ModelVersion, version_id)
    if mv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Model version not found")
    path = ml.artifacts_dir() / f"{mv.version}.joblib"
    if not path.exists():
        raise HTTPException(status.HTTP_409_CONFLICT, "Artifact file for this version is missing")
    import joblib

    bundle = joblib.load(path)
    ml.save_bundle(bundle, activate=True)
    model_service.register(db, bundle, activate=True)
    db.add(AuditLog(user_id=admin.id, action="model.activated", entity_type="model", entity_id=mv.id))
    db.commit()
    return mv
