"""Per-prediction explanations.

Uses SHAP when installed (TreeExplainer for tree models, LinearExplainer for logistic regression).
Without SHAP it falls back to *occlusion*: each feature is replaced by a typical training value and the
change in fraud probability is that feature's contribution. Both return the same structure.
"""

from __future__ import annotations

import logging
from collections import defaultdict

import numpy as np
import pandas as pd

from app.ml.feature_engineering import CATEGORICAL_FEATURES, FEATURES

logger = logging.getLogger(__name__)

try:
    import shap
except ImportError:
    shap = None


def _shap_explainer(bundle: dict):
    if "_shap_explainer" not in bundle:
        clf = bundle["pipeline"].named_steps["clf"]
        pre = bundle["pipeline"].named_steps["pre"]
        if bundle["algorithm"] == "logistic_regression":
            explainer = shap.LinearExplainer(clf, pre.transform(bundle["background"]))
            space = "log-odds"
        else:
            explainer = shap.TreeExplainer(clf)
            space = "log-odds" if bundle["algorithm"] == "xgboost" else "probability"
        bundle["_shap_explainer"] = (explainer, space)
    return bundle["_shap_explainer"]


def _shap_contributions(bundle: dict, X: pd.DataFrame) -> tuple[dict[str, float], float, str]:
    explainer, space = _shap_explainer(bundle)
    Xt = bundle["pipeline"].named_steps["pre"].transform(X)
    values = explainer.shap_values(Xt)
    if isinstance(values, list):  # older SHAP: one array per class
        values = values[1]
    values = np.asarray(values)
    if values.ndim == 3:  # (rows, features, classes)
        values = values[..., 1]
    base = explainer.expected_value
    base = float(np.ravel(base)[-1]) if np.ndim(base) else float(base)

    folded: dict[str, float] = defaultdict(float)
    for col_value, original in zip(values[0], bundle["transformed_to_original"]):
        folded[original] += float(col_value)
    return folded, base, space


def _occlusion_contributions(bundle: dict, X: pd.DataFrame) -> tuple[dict[str, float], float, str]:
    pipe, bg = bundle["pipeline"], bundle["background"]
    if "_baseline" not in bundle:
        bundle["_baseline"] = {c: (bg[c].mode().iloc[0] if c in CATEGORICAL_FEATURES else float(bg[c].median()))
                               for c in FEATURES}
    baseline = bundle["_baseline"]
    p = float(pipe.predict_proba(X)[0, 1])
    variants = []
    for feature in FEATURES:
        row = X.copy()
        row[feature] = baseline[feature]
        variants.append(row)
    probs = pipe.predict_proba(pd.concat(variants, ignore_index=True))[:, 1]
    folded = {feature: p - float(pv) for feature, pv in zip(FEATURES, probs)}
    base = float(pipe.predict_proba(pd.DataFrame([baseline])[FEATURES])[0, 1])
    return folded, base, "probability"


def explain(bundle: dict, features: dict, top_k: int = 8, method: str = "auto") -> dict:
    X = pd.DataFrame([features])[FEATURES]
    use_shap = shap is not None and method in ("auto", "shap")
    try:
        contributions, base, space = (_shap_contributions if use_shap else _occlusion_contributions)(bundle, X)
        used = "shap" if use_shap else "occlusion"
    except Exception:  # never fail a prediction because the explainer had trouble
        logger.exception("SHAP explanation failed, falling back to occlusion")
        contributions, base, space = _occlusion_contributions(bundle, X)
        used = "occlusion"

    ranked = sorted(contributions.items(), key=lambda kv: abs(kv[1]), reverse=True)[:top_k]
    return {
        "method": used,
        "output_space": space,
        "base_value": round(base, 4),
        "contributions": [
            {"feature": f, "value": features[f], "contribution": round(c, 4),
             "direction": "increases_risk" if c > 0 else "decreases_risk"}
            for f, c in ranked
        ],
    }
