"""Stream synthetic transactions into a running FraudShield API so the dashboard has live data.

    python scripts/simulate_stream.py --url http://localhost:8001/api/v1 --api-key dev-ingest-key-change-me --rate 3

Most traffic is normal; every so often an account-takeover burst or card-testing sequence is injected.
"""

import argparse
import sys
import random
import time
import uuid
from datetime import datetime, timezone

import httpx

CATEGORIES = ["grocery", "restaurants", "fuel", "utilities", "travel", "electronics", "fashion", "entertainment",
              "healthcare"]


def normal_txn(acc: dict) -> dict:
    return {
        "account_id": acc["id"], "amount": round(acc["avg"] * random.lognormvariate(0, 0.5), 2),
        "merchant_category": random.choice(acc["cats"]), "txn_type": "online_payment", "channel": acc["channel"],
        "device_id": acc["device"], "is_international": random.random() < 0.01, "account_age_days": acc["age"],
    }


def takeover_burst(acc: dict) -> list[dict]:
    device = f"EVIL-{uuid.uuid4().hex[:6]}"
    return [{
        "account_id": acc["id"], "amount": round(acc["avg"] * random.uniform(5, 15), 2),
        "merchant_category": random.choice(["electronics", "gift_cards", "crypto", "money_transfer"]),
        "txn_type": "online_payment", "channel": "web", "device_id": device,
        "is_international": random.random() < 0.4, "account_age_days": acc["age"],
    } for _ in range(random.randint(3, 5))]


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8001/api/v1")
    p.add_argument("--api-key", default="dev-ingest-key-change-me")
    p.add_argument("--rate", type=float, default=2.0, help="transactions per second")
    p.add_argument("--accounts", type=int, default=150)
    p.add_argument("--count", type=int, default=0, help="stop after N transactions (0 = run forever)")
    args = p.parse_args()

    accounts = [{"id": f"LIVE{i:04d}", "avg": random.lognormvariate(7, 0.8), "age": random.randint(30, 3000),
                 "cats": random.sample(CATEGORIES, 4), "channel": random.choice(["mobile", "web"]),
                 "device": f"LD{i}"} for i in range(args.accounts)]
    sent = 0
    with httpx.Client(base_url=args.url, headers={"X-API-Key": args.api_key}, timeout=10) as client:
        while not args.count or sent < args.count:
            acc = random.choice(accounts)
            batch = takeover_burst(acc) if random.random() < 0.03 else [normal_txn(acc)]
            for txn in batch:
                txn["external_id"] = f"SIM-{uuid.uuid4().hex}"
                txn["occurred_at"] = datetime.now(timezone.utc).isoformat()
                r = client.post("/transactions", json=txn)
                if r.status_code >= 400:
                    print("error", r.status_code, r.text[:200])
                else:
                    pred = r.json()["transaction"]["prediction"]
                    flag = "🚨" if pred["risk_level"] != "low" else "  "
                    print(f"{flag} {txn['account_id']} ₹{txn['amount']:>10,.2f} {txn['merchant_category']:<15}"
                          f" score={pred['risk_score']:>3} {pred['risk_level']}")
                sent += 1
                time.sleep(1 / args.rate)


if __name__ == "__main__":
    # Windows consoles default to cp1252, which cannot print ₹ or arrows.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    main()
