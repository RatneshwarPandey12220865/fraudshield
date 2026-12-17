from datetime import datetime, timedelta

import numpy as np

from app.ml.feature_engineering import HistoryItem, TxnInput, compute_features, human_reasons
from app.ml.training import calibrate_thresholds
from app.services.monitoring_service import psi

NOW = datetime(2026, 3, 1, 2, 30)


def txn(**kw):
    base = dict(account_id="A1", amount=5000.0, occurred_at=NOW, txn_type="online_payment",
                merchant_category="crypto", channel="web", device_id="NEW", is_international=True, account_age_days=400)
    return TxnInput(**{**base, **kw})


def test_features_velocity_device_and_ratio():
    history = [HistoryItem(NOW - timedelta(minutes=m), 500.0, "D1", "grocery") for m in (10, 20, 50)]
    history.append(HistoryItem(NOW - timedelta(days=10), 500.0, "D1", "fuel"))
    history.append(HistoryItem(NOW - timedelta(days=40), 99999.0, "D1", "fuel"))  # outside the 30-day window
    history.append(HistoryItem(NOW + timedelta(minutes=5), 1.0, "D1", "fuel"))  # future -> ignored
    f = compute_features(txn(), history)
    assert f["txn_count_1h"] == 3
    assert f["txn_count_30d"] == 4
    assert f["avg_amount_30d"] == 500.0
    assert f["amount_to_avg_ratio"] == 10.0
    assert f["is_new_device"] == 1 and f["is_new_merchant_category"] == 1
    assert f["is_night"] == 1 and f["is_high_risk_category"] == 1
    assert f["minutes_since_last_txn"] == 10.0
    reasons = " ".join(human_reasons(f))
    assert "10.0×" in reasons and "device" in reasons and "crypto" in reasons


def test_features_without_history():
    f = compute_features(txn(device_id=None), [])
    assert f["txn_count_30d"] == 0 and f["amount_to_avg_ratio"] == 1.0
    assert f["is_new_device"] == 0


def test_threshold_calibration_orders_bands():
    rng = np.random.default_rng(0)
    y = np.r_[np.zeros(950), np.ones(50)].astype(int)
    scores = np.r_[rng.integers(0, 40, 950), rng.integers(30, 100, 50)]
    t = calibrate_thresholds(y, scores)
    assert 5 <= t["medium"] < t["high"] <= 95


def test_psi_identical_and_shifted():
    ref = [0.1] * 10
    assert psi(ref, ref) == 0
    assert psi(ref, [0.5, 0.5] + [0.0] * 8) > 0.25
