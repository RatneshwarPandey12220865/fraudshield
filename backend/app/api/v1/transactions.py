from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Response, status
from sqlalchemy import func, select

from app.core.database import utcnow
from app.core.deps import DB, AnalystUser, CurrentUser, IngestPrincipal
from app.ml import prediction as ml
from app.ml.explainability import explain
from app.models import FraudPrediction, RiskLevel, Transaction
from app.schemas import Page, PredictOut, ScoreResult, TransactionIn, TransactionOut
from app.services.scoring_service import alert_event, as_utc, build_features, ingest
from app.services.ws_manager import manager

router = APIRouter(tags=["transactions"])


@router.post("/transactions", response_model=ScoreResult, status_code=status.HTTP_201_CREATED)
def submit_transaction(body: TransactionIn, principal: IngestPrincipal, db: DB, background: BackgroundTasks,
                       response: Response):
    """Ingest and score a transaction in real time. Re-sending the same `external_id` returns the original result."""
    try:
        txn, alert, duplicate = ingest(db, body, principal)
    except RuntimeError as exc:  # no model loaded
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    if duplicate:
        response.status_code = status.HTTP_200_OK
    elif alert is not None:
        background.add_task(manager.broadcast, alert_event(alert))
    return ScoreResult(transaction=txn, alert_id=alert.id if alert else None, duplicate=duplicate)


@router.get("/transactions", response_model=Page[TransactionOut])
def list_transactions(
    _: CurrentUser,
    db: DB,
    account_id: str | None = None,
    risk_level: RiskLevel | None = None,
    min_score: int | None = Query(None, ge=0, le=100),
    limit: int = Query(50, le=500),
    offset: int = 0,
):
    stmt = select(Transaction).join(FraudPrediction, isouter=True).order_by(Transaction.occurred_at.desc(),
                                                                            Transaction.id.desc())
    if account_id:
        stmt = stmt.where(Transaction.account_id == account_id)
    if risk_level:
        stmt = stmt.where(FraudPrediction.risk_level == risk_level)
    if min_score is not None:
        stmt = stmt.where(FraudPrediction.risk_score >= min_score)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    items = db.scalars(stmt.limit(limit).offset(offset)).unique().all()
    return Page(items=items, total=total, limit=limit, offset=offset)


@router.get("/transactions/{txn_id}", response_model=TransactionOut)
def get_transaction(txn_id: int, _: CurrentUser, db: DB):
    txn = db.get(Transaction, txn_id)
    if txn is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Transaction not found")
    return txn


@router.post("/predict", response_model=PredictOut)
def predict(body: TransactionIn, _: AnalystUser, db: DB):
    """What-if scoring: computes features against real account history but stores nothing."""
    occurred_at = as_utc(body.occurred_at) if body.occurred_at else utcnow()
    features = build_features(db, body, occurred_at)
    try:
        pred = ml.score(features, explain_from="low")
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from None
    if pred.explanation is None:
        pred.explanation = explain(ml.get_bundle(), features)
    return PredictOut(**pred.__dict__, features=features)
