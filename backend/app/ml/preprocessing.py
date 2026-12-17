from sklearn.compose import ColumnTransformer
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.ml.feature_engineering import (
    CATEGORICAL_FEATURES,
    CHANNELS,
    MERCHANT_CATEGORIES,
    NUMERIC_FEATURES,
    TXN_TYPES,
)


def build_preprocessor() -> ColumnTransformer:
    """Scale numeric features, one-hot encode categoricals with a fixed vocabulary (unknown values -> all zeros)."""
    return ColumnTransformer(
        [
            ("num", StandardScaler(), NUMERIC_FEATURES),
            (
                "cat",
                OneHotEncoder(categories=[MERCHANT_CATEGORIES, TXN_TYPES, CHANNELS], handle_unknown="ignore",
                              sparse_output=False),
                CATEGORICAL_FEATURES,
            ),
        ]
    )


def transformed_to_original() -> list[str]:
    """For each column produced by the preprocessor, the original feature it came from (used to fold SHAP values)."""
    mapping = list(NUMERIC_FEATURES)
    for feature, vocab in zip(CATEGORICAL_FEATURES, [MERCHANT_CATEGORIES, TXN_TYPES, CHANNELS]):
        mapping.extend([feature] * len(vocab))
    return mapping
