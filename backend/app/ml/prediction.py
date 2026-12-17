"""Model registry (load / save / activate artifacts) and real-time scoring."""

from __future__ import annotations

import json
import logging
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app.core.config import settings
from app.ml.feature_engineering import FEATURES, human_reasons

logger = logging.getLogger(__name__)
_lock = threading.Lock()
_bundle: dict | None = None


def artifacts_dir() -> Path:
    path = Path(settings.MODEL_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def save_bundle(bundle: dict, activate: bool = True) -> Path:
    path = artifacts_dir() / f"{bundle['version']}.joblib"
    joblib.dump({k: v for k, v in bundle.items() if not k.startswith("_")}, path)
    meta = {k: bundle[k] for k in ("version", "algorithm", "thresholds", "metrics", "comparison", "training_rows",
                                   "fraud_rate", "trained_at", "feature_version")}
    (artifacts_dir() / f"{bundle['version']}.json").write_text(json.dumps(meta, indent=2))
    if activate:
        (artifacts_dir() / "active.json").write_text(json.dumps({"version": bundle["version"]}))
        set_active_bundle(bundle)
    return path


def load_active_bundle() -> dict | None:
    pointer = artifacts_dir() / "active.json"
    if not pointer.exists():
        return None
    version = json.loads(pointer.read_text())["version"]
    path = artifacts_dir() / f"{version}.joblib"
    if not path.exists():
        logger.warning("Active model artifact %s is missing", path)
        return None
    return joblib.load(path)


def set_active_bundle(bundle: dict) -> None:
    global _bundle
    with _lock:
        _bundle = bundle


def get_bundle() -> dict:
    global _bundle
    if _bundle is None:
        with _lock:
            if _bundle is None:
                _bundle = load_active_bundle()
    if _bundle is None:
        raise RuntimeError("No trained model is available. Run `python -m training.train` first.")
    return _bundle


@dataclass
class Prediction:
    model_version: str
    probability: float
    risk_score: int
    risk_level: str
    anomaly_score: float
    reasons: list[str]
    latency_ms: float
    explanation: dict | None = field(default=None)


def risk_level(score: int, thresholds: dict) -> str:
    if score >= thresholds["high"]:
        return "high"
    if score >= thresholds["medium"]:
        return "medium"
    return "low"


def score(features: dict, explain_from: str = "medium") -> Prediction:
    """Score one transaction. Explanations are computed for risk levels at or above `explain_from`."""
    from app.ml.explainability import explain

    start = time.perf_counter()
    bundle = get_bundle()
    X = pd.DataFrame([features])[FEATURES]
    probability = float(bundle["pipeline"].predict_proba(X)[0, 1])
    risk_score = int(np.rint(probability * 100))
    level = risk_level(risk_score, bundle["thresholds"])

    lo, hi = bundle["anomaly_range"]
    raw = float(-bundle["anomaly_model"].score_samples(X)[0])
    anomaly = float(np.clip((raw - lo) / ((hi - lo) or 1.0), 0, 1))

    order = ["low", "medium", "high"]
    explanation = explain(bundle, features) if order.index(level) >= order.index(explain_from) else None
    return Prediction(
        model_version=bundle["version"],
        probability=round(probability, 5),
        risk_score=risk_score,
        risk_level=level,
        anomaly_score=round(anomaly, 4),
        reasons=human_reasons(features),
        latency_ms=round((time.perf_counter() - start) * 1000, 2),
        explanation=explanation,
    )
