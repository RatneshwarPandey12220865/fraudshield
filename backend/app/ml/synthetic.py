"""Synthetic labelled transaction generator (no real customer data is used anywhere in this project).

Simulates account histories and injects realistic fraud patterns:
  * account takeover   – new device, burst of high-value purchases in risky categories, often at night
  * card testing       – several tiny online payments in quick succession, sometimes followed by a large one
  * new-account fraud  – freshly opened accounts moving large amounts out quickly
plus "hard negatives": legitimate large purchases (travel, electronics) that a naive rule would flag.

Features are produced with the same `compute_features` used in production.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta

import numpy as np
import pandas as pd

from app.ml.feature_engineering import HistoryItem, TxnInput, compute_features

LEGIT_CATEGORIES = ["grocery", "restaurants", "fuel", "utilities", "travel", "electronics", "fashion",
                    "entertainment", "healthcare"]
FRAUD_CATEGORIES = ["electronics", "gift_cards", "crypto", "money_transfer", "gambling"]
CATEGORY_TYPE = {"fuel": "pos", "grocery": "pos", "restaurants": "pos", "utilities": "upi",
                 "money_transfer": "transfer"}


def generate_transactions(n_accounts: int = 400, days: int = 60, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    start = datetime(2026, 1, 1)
    raw: list[dict] = []

    def add(acc, t, amount, cat, channel, device, intl, age0, fraud):
        txn_type = CATEGORY_TYPE.get(cat, "online_payment" if channel in ("web", "mobile") else "pos")
        raw.append({"account_id": acc, "occurred_at": t, "amount": round(float(max(amount, 1.0)), 2),
                    "merchant_category": cat, "txn_type": txn_type, "channel": channel, "device_id": device,
                    "is_international": bool(intl), "account_age_days": age0 + (t - start).days, "is_fraud": int(fraud)})

    for a in range(n_accounts):
        acc = f"ACC{a:05d}"
        age0 = int(rng.integers(0, 10)) if rng.random() < 0.07 else int(rng.integers(30, 3650))
        mean_amt = float(np.exp(rng.normal(7.0, 0.8)))  # median around ₹1,100
        rate = rng.uniform(0.2, 1.2)  # transactions per day
        devices = [f"D{a}-{i}" for i in range(int(rng.integers(1, 3)))]
        cats = list(rng.choice(LEGIT_CATEGORIES, size=4, replace=False))
        if rng.random() < 0.25:  # plenty of honest customers use "risky" categories too
            cats.append(str(rng.choice(["money_transfer", "gift_cards", "crypto", "gambling"])))
        channel = str(rng.choice(["mobile", "web", "pos_terminal"], p=[0.5, 0.2, 0.3]))
        night_owl = rng.random() < 0.08
        traveller = rng.random() < 0.10

        for _ in range(int(rng.poisson(rate * days))):
            day = int(rng.integers(0, days))
            hour = int(rng.integers(0, 6)) if night_owl and rng.random() < 0.3 else int(np.clip(rng.normal(14, 4), 6, 23))
            t = start + timedelta(days=day, hours=hour, minutes=int(rng.integers(0, 60)))
            amt = mean_amt * float(np.exp(rng.normal(0, 0.5)))
            cat = str(rng.choice(cats))
            device = str(rng.choice(devices))
            if rng.random() < 0.04:  # hard negative: legitimate big-ticket purchase
                amt *= rng.uniform(3, 10)
                cat = str(rng.choice(["travel", "electronics", "money_transfer"]))
            if rng.random() < 0.02:  # new phone / browser
                device = f"D{a}-new{int(rng.integers(0, 3))}"
            intl = rng.random() < (0.25 if traveller else 0.01)
            # ~0.2% label noise (e.g. first-party fraud that looks perfectly normal)
            add(acc, t, amt, cat, channel, device, intl, age0, rng.random() < 0.002)

        if rng.random() < 0.12:  # account takeover
            t0 = start + timedelta(days=int(rng.integers(5, days)), hours=int(rng.integers(0, 24)),
                                   minutes=int(rng.integers(0, 60)))
            # attackers sometimes operate from a known device (SIM swap / remote-access malware)
            dev = str(rng.choice(devices)) if rng.random() < 0.25 else f"FRAUD-{a}"
            intl = rng.random() < 0.3
            multiplier = rng.uniform(1.5, 4) if rng.random() < 0.35 else rng.uniform(4, 15)
            fraud_cats = FRAUD_CATEGORIES + ["fashion", "travel"]
            for k in range(int(rng.integers(1, 6))):
                add(acc, t0 + timedelta(minutes=int(k * rng.integers(3, 40))), mean_amt * multiplier * rng.uniform(0.7, 1.3),
                    str(rng.choice(fraud_cats)), str(rng.choice(["web", "mobile"])), dev, intl, age0, True)

        if rng.random() < 0.04:  # card testing
            t0 = start + timedelta(days=int(rng.integers(5, days)), hours=int(rng.integers(0, 24)))
            dev = f"TEST-{a}"
            n = int(rng.integers(2, 7))
            for k in range(n):
                add(acc, t0 + timedelta(minutes=int(rng.integers(1, 6)) * k), rng.uniform(1, 80),
                    str(rng.choice(["electronics", "entertainment", "fashion"])), "web", dev, False, age0, True)
            if rng.random() < 0.6:
                add(acc, t0 + timedelta(minutes=2 * n + 5), mean_amt * rng.uniform(3, 20), "gift_cards", "web", dev,
                    False, age0, True)

        if age0 < 7 and rng.random() < 0.5:  # new-account fraud
            t0 = start + timedelta(days=int(rng.integers(0, 3)), hours=int(rng.integers(0, 24)))
            for k in range(int(rng.integers(1, 4))):
                add(acc, t0 + timedelta(minutes=10 * k), rng.uniform(5000, 150000),
                    str(rng.choice(["money_transfer", "crypto", "electronics"])), "mobile", devices[0],
                    rng.random() < 0.2, age0, True)

    raw.sort(key=lambda r: (r["account_id"], r["occurred_at"]))
    history: dict[str, list[HistoryItem]] = defaultdict(list)
    rows = []
    for r in raw:
        txn = TxnInput(r["account_id"], r["amount"], r["occurred_at"], r["txn_type"], r["merchant_category"],
                       r["channel"], r["device_id"], r["is_international"], r["account_age_days"])
        feats = compute_features(txn, history[r["account_id"]])
        rows.append({**feats, "is_fraud": r["is_fraud"], "account_id": r["account_id"], "occurred_at": r["occurred_at"]})
        history[r["account_id"]].append(HistoryItem(r["occurred_at"], r["amount"], r["device_id"], r["merchant_category"]))
    return pd.DataFrame(rows)
