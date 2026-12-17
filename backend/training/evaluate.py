"""Evaluate the active model on a *fresh* synthetic sample (different seed) – a simple out-of-sample check.

    python -m training.evaluate --accounts 300 --seed 2027
"""

import argparse
import sys
import json

from sklearn.metrics import classification_report

from app.ml import prediction as ml
from app.ml.feature_engineering import FEATURES
from app.ml.synthetic import generate_transactions
from app.ml.training import evaluate, to_scores


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--accounts", type=int, default=300)
    parser.add_argument("--seed", type=int, default=2027)
    args = parser.parse_args()

    bundle = ml.load_active_bundle()
    if bundle is None:
        raise SystemExit("No active model. Run `python -m training.train` first.")
    df = generate_transactions(n_accounts=args.accounts, seed=args.seed)
    proba = bundle["pipeline"].predict_proba(df[FEATURES])[:, 1]
    y = df["is_fraud"].to_numpy()

    print(f"Model {bundle['version']} ({bundle['algorithm']}) on {len(df):,} unseen rows")
    print(json.dumps(evaluate(y, proba, bundle["thresholds"]), indent=2))
    alerts = to_scores(proba) >= bundle["thresholds"]["medium"]
    print(classification_report(y, alerts, target_names=["legitimate", "fraud"], digits=3))


if __name__ == "__main__":
    # Windows consoles default to cp1252, which cannot print ₹ or arrows.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    main()
