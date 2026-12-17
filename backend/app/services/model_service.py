"""Model lifecycle: bootstrap, retrain, register versions (DB) and optional MLflow tracking."""

from __future__ import annotations

import logging
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.ml import prediction as ml
from app.ml.synthetic import generate_transactions
from app.ml.training import train
from app.models import ModelVersion

logger = logging.getLogger(__name__)


def log_to_mlflow(bundle: dict) -> None:
    if not settings.MLFLOW_TRACKING_URI:
        return
    try:
        import mlflow
    except ImportError:
        logger.warning("MLFLOW_TRACKING_URI is set but mlflow is not installed")
        return
    mlflow.set_tracking_uri(settings.MLFLOW_TRACKING_URI)
    mlflow.set_experiment("fraudshield")
    with mlflow.start_run(run_name=bundle["version"]):
        mlflow.log_params({"algorithm": bundle["algorithm"], "training_rows": bundle["training_rows"],
                           "feature_version": bundle["feature_version"], **{f"threshold_{k}": v for k, v in
                                                                            bundle["thresholds"].items()}})
        mlflow.log_metrics({k: v for k, v in bundle["metrics"].items() if isinstance(v, (int, float))})
        for name, scores in bundle["comparison"].items():
            mlflow.log_metrics({f"{name}_{k}": v for k, v in scores.items()})


def register(db: Session, bundle: dict, activate: bool = True) -> ModelVersion:
    mv = db.scalar(select(ModelVersion).where(ModelVersion.version == bundle["version"]))
    if mv is None:
        mv = ModelVersion(version=bundle["version"], algorithm=bundle["algorithm"],
                          feature_version=bundle["feature_version"], metrics=bundle["metrics"],
                          comparison=bundle["comparison"], thresholds=bundle["thresholds"],
                          training_rows=bundle["training_rows"],
                          trained_at=datetime.fromisoformat(bundle["trained_at"]))
        db.add(mv)
    if activate:
        db.execute(update(ModelVersion).values(is_active=False))
        mv.is_active = True
    db.commit()
    return mv


def train_and_activate(db: Session, n_accounts: int | None = None, seed: int = 42) -> ModelVersion:
    df = generate_transactions(n_accounts=n_accounts or settings.BOOTSTRAP_ACCOUNTS, seed=seed)
    bundle = train(df, seed=seed)
    ml.save_bundle(bundle, activate=True)
    log_to_mlflow(bundle)
    logger.info("Trained %s (%s) metrics=%s", bundle["version"], bundle["algorithm"], bundle["metrics"])
    return register(db, bundle)


def ensure_model(db: Session) -> None:
    """Called at startup: load the active artifact, training one on synthetic data if none exists."""
    bundle = ml.load_active_bundle()
    if bundle is None:
        if not settings.BOOTSTRAP_MODEL_IF_MISSING:
            logger.warning("No model artifact found; /transactions will fail until one is trained")
            return
        logger.info("No model artifact found - training a bootstrap model on synthetic data")
        train_and_activate(db)
        return
    ml.set_active_bundle(bundle)
    register(db, bundle)
