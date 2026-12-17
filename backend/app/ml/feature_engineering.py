"""Feature engineering shared by offline training and online scoring.

The *same* `compute_features` function runs on synthetic/historical data during training and on live
transactions in the API, which avoids training/serving skew.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

FEATURE_VERSION = "v1"

MERCHANT_CATEGORIES = [
    "grocery", "restaurants", "fuel", "utilities", "travel", "electronics", "fashion", "entertainment",
    "healthcare", "gift_cards", "crypto", "money_transfer", "gambling",
]
HIGH_RISK_CATEGORIES = {"gift_cards", "crypto", "money_transfer", "gambling"}
TXN_TYPES = ["online_payment", "pos", "atm_withdrawal", "transfer", "upi"]
CHANNELS = ["web", "mobile", "pos_terminal", "atm"]

NUMERIC_FEATURES = [
    "amount",
    "log_amount",
    "hour",
    "is_night",
    "day_of_week",
    "account_age_days",
    "txn_count_1h",
    "txn_count_24h",
    "txn_count_30d",
    "avg_amount_30d",
    "amount_to_avg_ratio",
    "minutes_since_last_txn",
    "is_new_device",
    "is_new_merchant_category",
    "is_international",
    "is_high_risk_category",
]
CATEGORICAL_FEATURES = ["merchant_category", "txn_type", "channel"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES

MAX_GAP_MINUTES = 30 * 24 * 60


@dataclass(frozen=True)
class TxnInput:
    account_id: str
    amount: float
    occurred_at: datetime
    txn_type: str
    merchant_category: str
    channel: str
    device_id: str | None
    is_international: bool
    account_age_days: int


@dataclass(frozen=True)
class HistoryItem:
    occurred_at: datetime
    amount: float
    device_id: str | None
    merchant_category: str


def compute_features(txn: TxnInput, history: list[HistoryItem]) -> dict:
    """`history` = earlier transactions of the same account (any order; later ones are ignored)."""
    now = txn.occurred_at
    window_30d = [h for h in history if now - timedelta(days=30) <= h.occurred_at < now]
    count_1h = sum(1 for h in window_30d if h.occurred_at >= now - timedelta(hours=1))
    count_24h = sum(1 for h in window_30d if h.occurred_at >= now - timedelta(hours=24))

    if window_30d:
        avg = sum(h.amount for h in window_30d) / len(window_30d)
        last = max(h.occurred_at for h in window_30d)
        minutes_since = min((now - last).total_seconds() / 60, MAX_GAP_MINUTES)
        known_devices = {h.device_id for h in window_30d if h.device_id}
        known_categories = {h.merchant_category for h in window_30d}
        is_new_device = int(bool(txn.device_id) and txn.device_id not in known_devices)
        is_new_category = int(txn.merchant_category not in known_categories)
    else:
        avg = txn.amount
        minutes_since = MAX_GAP_MINUTES
        is_new_device = int(bool(txn.device_id))
        is_new_category = 1

    return {
        "amount": round(txn.amount, 2),
        "log_amount": round(math.log1p(max(txn.amount, 0)), 4),
        "hour": now.hour,
        "is_night": int(now.hour < 6),
        "day_of_week": now.weekday(),
        "account_age_days": int(txn.account_age_days),
        "txn_count_1h": count_1h,
        "txn_count_24h": count_24h,
        "txn_count_30d": len(window_30d),
        "avg_amount_30d": round(avg, 2),
        "amount_to_avg_ratio": round(txn.amount / avg, 4) if avg > 0 else 1.0,
        "minutes_since_last_txn": round(minutes_since, 1),
        "is_new_device": is_new_device,
        "is_new_merchant_category": is_new_category,
        "is_international": int(txn.is_international),
        "is_high_risk_category": int(txn.merchant_category in HIGH_RISK_CATEGORIES),
        "merchant_category": txn.merchant_category,
        "txn_type": txn.txn_type,
        "channel": txn.channel,
    }


def human_reasons(f: dict) -> list[str]:
    """Plain-language risk indicators for analysts (complements the model's SHAP explanation)."""
    reasons = []
    if f["amount_to_avg_ratio"] >= 3 and f["txn_count_30d"] > 0:
        reasons.append(f"Amount is {f['amount_to_avg_ratio']:.1f}× the account's 30-day average")
    if f["txn_count_1h"] >= 3:
        reasons.append(f"{f['txn_count_1h']} transactions in the previous hour (velocity)")
    if f["is_new_device"] and f["txn_count_30d"] > 0:
        reasons.append("Transaction from a device not seen in the last 30 days")
    if f["account_age_days"] < 7:
        reasons.append(f"Account is only {f['account_age_days']} day(s) old")
    if f["is_high_risk_category"]:
        reasons.append(f"High-risk merchant category: {f['merchant_category'].replace('_', ' ')}")
    if f["is_night"]:
        reasons.append("Unusual time of day (00:00–06:00)")
    if f["is_international"]:
        reasons.append("International transaction")
    if f["amount"] <= 50 and f["txn_count_1h"] >= 2:
        reasons.append("Repeated very small amounts (possible card testing)")
    return reasons
