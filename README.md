# FraudShield – Financial Fraud Detection Platform

FraudShield is a real-time transaction monitoring platform. Upstream systems push transactions to the
API, and each one is scored by an ML model within milliseconds. Risky transactions raise alerts that
analysts see live over WebSockets, each with a SHAP explanation. Analysts work investigation cases, and
their decisions feed back into live model-quality monitoring.

> **Decision support, not a verdict.** A risk score prioritises human review. The system never blocks
> customers or labels anything as fraud on its own; only an analyst's case decision does that.

## Stack

| Layer | Technology |
|---|---|
| Frontend | React 18 + TypeScript, Tailwind CSS v4, shadcn-style components, Recharts, native WebSocket |
| API | FastAPI, Pydantic v2, JWT (analysts) + API key (upstream systems), WebSockets |
| Data | PostgreSQL / SQLite, SQLAlchemy 2.0, Alembic |
| ML | pandas, NumPy, scikit-learn (Logistic Regression, Random Forest, Isolation Forest), XGBoost, SHAP |
| MLOps | Versioned joblib artifacts + `model_versions` table, MLflow tracking (optional), PSI drift monitoring |
| Jobs | Celery + Redis for retraining (optional) |

## Architecture

```
Payment switch / core banking ──X-API-Key──┐
Analyst UI (React) ───────────JWT──────────┤
                                           ▼
                                  FastAPI  /api/v1
     ┌──────────── Transaction processing engine ─────────────┐
     │ validate → idempotency (external_id) → 30-day account  │
     │ history → feature engineering → ML scoring → explain   │
     └──────────────┬─────────────────────────────────────────┘
                    ▼
     risk ≥ medium → fraud_alert + investigation_case → WebSocket broadcast
                    ▼
   PostgreSQL: transactions · transaction_features · fraud_predictions · fraud_alerts
               investigation_cases · model_versions · audit_logs
```

### ML pipeline (`app/ml/`)

| File | Responsibility |
|---|---|
| `feature_engineering.py` | **One** `compute_features()` used for both training and live scoring (no training/serving skew): amount, log amount, hour/night, account age, velocity (1h/24h/30d), amount ÷ 30-day average, minutes since last transaction, new device, new merchant category, international, high-risk category |
| `synthetic.py` | Simulates account histories with account takeover, card testing and new-account fraud, plus hard negatives and label noise |
| `preprocessing.py` | Scaling + fixed-vocabulary one-hot encoding |
| `training.py` | Trains LR / RF / XGBoost; picks the best by validation PR-AUC; **calibrates risk-band thresholds on validation data**; evaluates on a held-out test set; fits an Isolation Forest baseline; stores reference distributions for drift |
| `explainability.py` | SHAP (Tree/Linear explainer), folded back from one-hot columns to original features; occlusion fallback if SHAP is unavailable |
| `prediction.py` | Artifact registry (active version pointer) and real-time scoring |

Sample run (400 synthetic accounts, ~17k transactions, 1.6% fraud):

| Model | Validation PR-AUC |
|---|---|
| Logistic Regression | 0.75 |
| Random Forest | 0.82 |
| **XGBoost (selected)** | **0.86** |
| Isolation Forest (unsupervised baseline, test) | 0.53 |

Test set with the calibrated thresholds: precision 0.74, recall 0.78, false-positive rate 0.4%.

**Risk bands.** Instead of fixed 30/70 cut-offs, *medium* is the highest score that still catches 90% of
fraud on validation data. *High* is the lowest score above that where alerts are at least 80% precise.

## Run locally

```bash
cd backend
python -m venv .venv && .venv\Scripts\activate        # source .venv/bin/activate on macOS/Linux
pip install -r requirements.txt
python -m training.train                               # optional: startup trains a model if none exists
uvicorn app.main:app --reload --port 8001              # http://localhost:8001/docs

# in another terminal – stream synthetic traffic so alerts appear live
python scripts/simulate_stream.py --url http://localhost:8001/api/v1 --rate 3

cd ../frontend
npm install
npm run dev                                            # http://localhost:5174
```

The **first registered user becomes admin**. Later sign-ups are read-only viewers until an admin
promotes them on the Team page.

### Docker

```bash
docker compose up --build
# API http://localhost:8001/docs · UI http://localhost:3001 · MLflow http://localhost:5000
```

### Training & evaluation CLI

```bash
python -m training.train --accounts 1500 --seed 7      # train, compare, register, activate
python -m training.evaluate --seed 2027                # out-of-sample check on a fresh sample
```

## API

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/auth/register` · `/auth/login` · `/auth/refresh` | Authentication |
| POST | `/transactions` | Ingest + score (JWT or `X-API-Key`; idempotent on `external_id`) |
| GET | `/transactions` · `/transactions/{id}` | List / detail with prediction |
| POST | `/predict` | What-if scoring with explanation (nothing stored) |
| GET | `/alerts` · `/alerts/{id}` | Alerts with transaction, explanation and case |
| GET / PATCH | `/cases` · `/cases/{id}` | Assign, change status, add notes (history is append-only) |
| GET | `/analytics/risk` | Dashboard aggregates |
| GET | `/models/metrics` | Offline metrics, live precision, false positives, latency, PSI drift |
| GET / POST | `/models` · `/models/retrain` · `/models/{id}/activate` | Versioning, retraining, rollback |
| WS | `/ws/alerts?token=` | Live alert stream |

## Tests

```bash
cd backend && pytest -q
```

The 12 tests cover:

- Feature engineering: time windows, velocity and new device.
- Threshold calibration and PSI.
- API-key and role-based access, and idempotent ingestion.
- The full alert → case → label workflow and `/predict`.
- The live WebSocket alert stream.

Tests use a throwaway SQLite database by default. To run them against PostgreSQL, as CI does, point
`TEST_DATABASE_URL` at an empty database (its tables are dropped and recreated):

```bash
TEST_DATABASE_URL=postgresql+psycopg://user:pass@localhost:5432/fraudshield_test pytest -q
```

## Database migrations

The schema is managed by Alembic; `alembic/versions/0001_initial_schema.py` creates every table.

- **Docker** runs `alembic upgrade head` before starting the API, with `AUTO_CREATE_TABLES=false`.
- **Local dev** creates tables on startup (`AUTO_CREATE_TABLES=true`), so no setup is needed. If you later
  switch such a database to migrations, run `alembic stamp head` once.
- **Changing a model**: `alembic revision --autogenerate -m "describe change"`, review the file, then
  `alembic upgrade head`. CI fails if the models and migrations drift apart (`alembic check`).

## Responsible-use notes
- All training data is synthetic; no real customer data is included.
- Protected attributes (gender, religion, etc.) are not used as features.
- Analyst decisions (`confirmed_fraud` / `false_positive`) are stored as labels for monitoring and future
  retraining. Watch the live false-positive share for customer impact.
