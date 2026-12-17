"""Train, compare and register fraud models.

    python -m training.train                      # synthetic data, 400 accounts
    python -m training.train --accounts 1500 --seed 7
    python -m training.train --csv training/datasets/my_features.csv   # must contain FEATURES + is_fraud

Writes artifacts/<version>.joblib + .json, marks it active, registers it in the DB and (optionally) MLflow.
"""

import argparse
import sys
import json
import logging

import pandas as pd

from app import models  # noqa: F401
from app.core.database import Base, SessionLocal, engine
from app.ml import prediction as ml
from app.ml.feature_engineering import FEATURES
from app.ml.synthetic import generate_transactions
from app.ml.training import train
from app.services.model_service import log_to_mlflow, register


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--accounts", type=int, default=400)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--csv", help="Optional pre-computed feature file instead of synthetic data")
    parser.add_argument("--save-dataset", help="Write the generated dataset to this CSV path")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    if args.csv:
        df = pd.read_csv(args.csv)
        missing = set(FEATURES + ["is_fraud"]) - set(df.columns)
        if missing:
            raise SystemExit(f"CSV is missing columns: {sorted(missing)}")
    else:
        df = generate_transactions(n_accounts=args.accounts, seed=args.seed)
    if args.save_dataset:
        df.to_csv(args.save_dataset, index=False)

    print(f"Training on {len(df):,} rows, fraud rate {df['is_fraud'].mean():.2%}")
    bundle = train(df, seed=args.seed)
    ml.save_bundle(bundle, activate=True)
    log_to_mlflow(bundle)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        register(db, bundle)

    print("\nModel comparison (validation PR-AUC is the selection metric):")
    for name, scores in bundle["comparison"].items():
        print(f"  {name:<22} {json.dumps(scores)}")
    print(f"\nSelected: {bundle['algorithm']}  version={bundle['version']}")
    print(f"Calibrated thresholds: {bundle['thresholds']}")
    print(f"Held-out test metrics: {json.dumps(bundle['metrics'], indent=2)}")


if __name__ == "__main__":
    # Windows consoles default to cp1252, which cannot print ₹ or arrows.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    main()
