"""Production model monitoring: live precision from analyst feedback, alert rates, latency and PSI drift."""

from __future__ import annotations

from datetime import timedelta

import numpy as np
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import utcnow
from app.ml import prediction as ml
from app.models import CaseStatus, FraudAlert, FraudPrediction, InvestigationCase, Transaction, TransactionFeatures

PSI_EPS = 1e-4


def psi(expected: list[float], actual: list[float]) -> float:
    e = np.clip(np.asarray(expected, dtype=float), PSI_EPS, None)
    a = np.clip(np.asarray(actual, dtype=float), PSI_EPS, None)
    return float(np.sum((a - e) * np.log(a / e)))


def drift_report(db: Session) -> dict:
    try:
        reference = ml.get_bundle()["reference_distribution"]
    except RuntimeError:
        return {"status": "no_model", "features": {}}
    since = utcnow() - timedelta(days=settings.DRIFT_WINDOW_DAYS)
    rows = db.scalars(select(TransactionFeatures.values).where(TransactionFeatures.created_at >= since)).all()
    if len(rows) < 50:
        return {"status": "insufficient_data", "samples": len(rows), "window_days": settings.DRIFT_WINDOW_DAYS,
                "features": {}}

    features = {}
    for name, ref in reference.items():
        values = np.array([float(r[name]) for r in rows if name in r])
        edges = np.asarray(ref["edges"])
        counts, _ = np.histogram(np.clip(values, edges[0], edges[-1]), bins=edges)
        score = psi(ref["proportions"], (counts / max(counts.sum(), 1)).tolist())
        features[name] = {"psi": round(score, 4),
                          "status": "stable" if score < 0.1 else "moderate" if score < 0.25 else "significant"}
    worst = max((f["psi"] for f in features.values()), default=0.0)
    return {
        "status": "stable" if worst < 0.1 else "moderate" if worst < 0.25 else "significant",
        "samples": len(rows),
        "window_days": settings.DRIFT_WINDOW_DAYS,
        "features": dict(sorted(features.items(), key=lambda kv: kv[1]["psi"], reverse=True)),
    }


def live_metrics(db: Session) -> dict:
    total = db.scalar(select(func.count(Transaction.id))) or 0
    alerts = db.scalar(select(func.count(FraudAlert.id))) or 0
    outcomes = dict(db.execute(select(InvestigationCase.status, func.count()).group_by(InvestigationCase.status)).all())
    confirmed = outcomes.get(CaseStatus.CONFIRMED_FRAUD, 0)
    false_pos = outcomes.get(CaseStatus.FALSE_POSITIVE, 0)
    reviewed = confirmed + false_pos
    latency = db.execute(select(func.avg(FraudPrediction.latency_ms), func.max(FraudPrediction.latency_ms))).one()
    by_version = dict(db.execute(select(FraudPrediction.model_version, func.count()).group_by(FraudPrediction.model_version)).all())
    return {
        "transactions_scored": total,
        "alerts": alerts,
        "alert_rate": round(alerts / total, 4) if total else 0.0,
        "reviewed_alerts": reviewed,
        "confirmed_fraud": confirmed,
        "false_positives": false_pos,
        "alert_precision": round(confirmed / reviewed, 4) if reviewed else None,
        "false_positive_share": round(false_pos / reviewed, 4) if reviewed else None,
        "avg_latency_ms": round(float(latency[0] or 0), 2),
        "max_latency_ms": round(float(latency[1] or 0), 2),
        "predictions_by_model": by_version,
    }
