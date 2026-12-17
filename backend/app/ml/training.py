"""Model training, evaluation, threshold calibration and artifact creation.

Used by `training/train.py` (CLI), the startup bootstrap and the /models/retrain endpoint.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

from app.ml.feature_engineering import FEATURE_VERSION, FEATURES, NUMERIC_FEATURES
from app.ml.preprocessing import build_preprocessor, transformed_to_original

logger = logging.getLogger(__name__)

try:
    from xgboost import XGBClassifier
except ImportError:  # XGBoost is optional; LR and RF are always available
    XGBClassifier = None


def candidate_models(pos_weight: float, seed: int) -> dict:
    models = {
        "logistic_regression": LogisticRegression(max_iter=2000, class_weight="balanced"),
        "random_forest": RandomForestClassifier(n_estimators=200, min_samples_leaf=2, class_weight="balanced_subsample",
                                                n_jobs=-1, random_state=seed),
    }
    if XGBClassifier is not None:
        models["xgboost"] = XGBClassifier(n_estimators=300, max_depth=5, learning_rate=0.08, subsample=0.9,
                                          colsample_bytree=0.9, scale_pos_weight=pos_weight, eval_metric="aucpr",
                                          random_state=seed, n_jobs=-1)
    return models


def to_scores(proba: np.ndarray) -> np.ndarray:
    return np.rint(proba * 100).astype(int)


def calibrate_thresholds(y: np.ndarray, scores: np.ndarray, target_recall: float = 0.90,
                         target_precision: float = 0.80) -> dict:
    """Pick risk-band cut-offs on validation data instead of hard-coding 30/70.

    medium: highest score that still catches `target_recall` of fraud  -> few frauds slip through as "low"
    high:   lowest score (above medium) whose alerts are `target_precision` precise -> "high" means likely fraud
    """
    medium = 30
    for t in range(100, 0, -1):
        if recall_score(y, scores >= t, zero_division=0) >= target_recall:
            medium = t
            break
    medium = int(np.clip(medium, 5, 50))

    high = 70
    for t in range(medium + 1, 101):
        flagged = scores >= t
        if flagged.sum() >= 5 and precision_score(y, flagged, zero_division=0) >= target_precision:
            high = t
            break
    return {"medium": medium, "high": int(np.clip(high, medium + 10, 95))}


def evaluate(y: np.ndarray, proba: np.ndarray, thresholds: dict) -> dict:
    scores = to_scores(proba)
    alert = scores >= thresholds["medium"]
    high = scores >= thresholds["high"]
    tn, fp, fn, tp = confusion_matrix(y, alert, labels=[0, 1]).ravel()
    return {
        "roc_auc": round(float(roc_auc_score(y, proba)), 4),
        "pr_auc": round(float(average_precision_score(y, proba)), 4),
        "precision": round(float(precision_score(y, alert, zero_division=0)), 4),
        "recall": round(float(recall_score(y, alert, zero_division=0)), 4),
        "f1": round(float(f1_score(y, alert, zero_division=0)), 4),
        "precision_high": round(float(precision_score(y, high, zero_division=0)), 4),
        "recall_high": round(float(recall_score(y, high, zero_division=0)), 4),
        "false_positive_rate": round(float(fp / (fp + tn)) if (fp + tn) else 0.0, 4),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def reference_distribution(X: pd.DataFrame) -> dict:
    """Decile bins + proportions per numeric feature, used later for PSI drift monitoring."""
    ref = {}
    for col in NUMERIC_FEATURES:
        values = X[col].astype(float).to_numpy()
        edges = np.unique(np.quantile(values, np.linspace(0, 1, 11)))
        if len(edges) < 3:
            continue
        counts, _ = np.histogram(np.clip(values, edges[0], edges[-1]), bins=edges)
        ref[col] = {"edges": edges.tolist(), "proportions": (counts / counts.sum()).tolist()}
    return ref


def train(df: pd.DataFrame, seed: int = 42) -> dict:
    """Train all candidates, select the best by validation PR-AUC, and return a serialisable model bundle."""
    X, y = df[FEATURES], df["is_fraud"].to_numpy()
    X_train, X_tmp, y_train, y_tmp = train_test_split(X, y, test_size=0.4, stratify=y, random_state=seed)
    X_val, X_test, y_val, y_test = train_test_split(X_tmp, y_tmp, test_size=0.5, stratify=y_tmp, random_state=seed)
    pos_weight = float((y_train == 0).sum() / max((y_train == 1).sum(), 1))

    comparison, fitted = {}, {}
    for name, clf in candidate_models(pos_weight, seed).items():
        pipe = Pipeline([("pre", build_preprocessor()), ("clf", clf)])
        pipe.fit(X_train, y_train)
        val_proba = pipe.predict_proba(X_val)[:, 1]
        comparison[name] = {"val_pr_auc": round(float(average_precision_score(y_val, val_proba)), 4),
                            "val_roc_auc": round(float(roc_auc_score(y_val, val_proba)), 4)}
        fitted[name] = (pipe, val_proba)
        logger.info("%s: %s", name, comparison[name])

    best = max(comparison, key=lambda n: comparison[n]["val_pr_auc"])
    pipeline, val_proba = fitted[best]
    thresholds = calibrate_thresholds(y_val, to_scores(val_proba))
    test_metrics = evaluate(y_test, pipeline.predict_proba(X_test)[:, 1], thresholds)

    # Unsupervised baseline: Isolation Forest fitted on legitimate training traffic only.
    iso = Pipeline([("pre", build_preprocessor()),
                    ("iso", IsolationForest(n_estimators=200, contamination="auto", random_state=seed))])
    iso.fit(X_train[y_train == 0])
    iso_raw = -iso.score_samples(X_train)
    iso_range = (float(np.percentile(iso_raw, 1)), float(np.percentile(iso_raw, 99.9)))
    test_iso = -iso.score_samples(X_test)
    comparison["isolation_forest"] = {"test_pr_auc": round(float(average_precision_score(y_test, test_iso)), 4),
                                      "test_roc_auc": round(float(roc_auc_score(y_test, test_iso)), 4)}

    background = X_train.sample(min(200, len(X_train)), random_state=seed)
    version = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return {
        "version": f"fs-{version}",
        "algorithm": best,
        "feature_version": FEATURE_VERSION,
        "features": FEATURES,
        "pipeline": pipeline,
        "anomaly_model": iso,
        "anomaly_range": iso_range,
        "thresholds": thresholds,
        "metrics": test_metrics,
        "comparison": comparison,
        "reference_distribution": reference_distribution(X_train),
        "background": background,
        "transformed_to_original": transformed_to_original(),
        "training_rows": int(len(df)),
        "fraud_rate": round(float(y.mean()), 4),
        "trained_at": datetime.now(timezone.utc).isoformat(),
    }
