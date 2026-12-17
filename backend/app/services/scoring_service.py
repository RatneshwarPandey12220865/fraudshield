"""Transaction ingestion: idempotency -> feature extraction -> ML scoring -> alert/case creation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import utcnow
from app.ml import prediction as ml
from app.ml.feature_engineering import FEATURE_VERSION, HistoryItem, TxnInput, compute_features
from app.models import (
    AuditLog,
    FraudAlert,
    FraudPrediction,
    InvestigationCase,
    RiskLevel,
    Transaction,
    TransactionFeatures,
    User,
)
from app.schemas import TransactionIn

LOCAL_TZ = timezone(timedelta(minutes=settings.BUSINESS_UTC_OFFSET_MINUTES))


def as_utc(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC so comparisons are consistent across databases."""
    return dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt.astimezone(timezone.utc)


def to_local(dt: datetime) -> datetime:
    """Features such as 'hour' and 'is_night' are computed in the business's local time."""
    return as_utc(dt).astimezone(LOCAL_TZ).replace(tzinfo=None)


def build_features(db: Session, body: TransactionIn, occurred_at: datetime) -> dict:
    since = occurred_at - timedelta(days=30)
    rows = db.execute(
        select(Transaction.occurred_at, Transaction.amount, Transaction.device_id, Transaction.merchant_category)
        .where(Transaction.account_id == body.account_id, Transaction.occurred_at >= since,
               Transaction.occurred_at < occurred_at)
    ).all()
    history = [HistoryItem(to_local(r[0]), float(r[1]), r[2], r[3]) for r in rows]
    txn = TxnInput(body.account_id, float(body.amount), to_local(occurred_at), body.txn_type, body.merchant_category,
                   body.channel, body.device_id, body.is_international, body.account_age_days)
    return compute_features(txn, history)


def ingest(db: Session, body: TransactionIn, principal: User | None) -> tuple[Transaction, FraudAlert | None, bool]:
    """Returns (transaction, alert or None, duplicate flag)."""
    existing = db.scalar(select(Transaction).where(Transaction.external_id == body.external_id))
    if existing:
        return existing, db.scalar(select(FraudAlert).where(FraudAlert.transaction_id == existing.id)), True

    occurred_at = as_utc(body.occurred_at) if body.occurred_at else utcnow()
    features = build_features(db, body, occurred_at)
    pred = ml.score(features)

    txn = Transaction(**body.model_dump(exclude={"occurred_at"}), occurred_at=occurred_at)
    db.add(txn)
    try:
        db.flush()
    except IntegrityError:  # concurrent request with the same external_id won the race
        db.rollback()
        existing = db.scalar(select(Transaction).where(Transaction.external_id == body.external_id))
        return existing, db.scalar(select(FraudAlert).where(FraudAlert.transaction_id == existing.id)), True

    db.add(TransactionFeatures(transaction_id=txn.id, feature_version=FEATURE_VERSION, values=features))
    prediction = FraudPrediction(transaction_id=txn.id, model_version=pred.model_version, probability=pred.probability,
                                 risk_score=pred.risk_score, risk_level=RiskLevel(pred.risk_level),
                                 anomaly_score=pred.anomaly_score, reasons=pred.reasons, explanation=pred.explanation,
                                 latency_ms=pred.latency_ms)
    db.add(prediction)
    db.flush()

    alert = None
    if prediction.risk_level in (RiskLevel.MEDIUM, RiskLevel.HIGH):
        alert = FraudAlert(transaction_id=txn.id, prediction_id=prediction.id, risk_score=prediction.risk_score,
                           risk_level=prediction.risk_level)
        db.add(alert)
        db.flush()
        db.add(InvestigationCase(alert_id=alert.id, priority=prediction.risk_level, history=[
            {"at": utcnow().isoformat(), "by": None, "event": "case_opened",
             "detail": f"Auto-opened: risk score {prediction.risk_score} ({prediction.risk_level.value})"}
        ]))

    db.add(AuditLog(user_id=principal.id if principal else None, action="transaction.scored",
                    entity_type="transaction", entity_id=txn.id,
                    details={"risk_score": pred.risk_score, "model": pred.model_version}))
    db.commit()
    db.refresh(txn)
    if alert:
        db.refresh(alert)
    return txn, alert, False


def alert_event(alert: FraudAlert) -> dict:
    t = alert.transaction
    return {
        "type": "alert.created",
        "alert": {
            "id": alert.id,
            "risk_score": alert.risk_score,
            "risk_level": alert.risk_level.value,
            "transaction_id": t.id,
            "account_id": t.account_id,
            "amount": str(t.amount),
            "merchant_category": t.merchant_category,
            "reasons": alert.prediction.reasons[:3],
            "created_at": as_utc(alert.created_at).isoformat(),
        },
    }
