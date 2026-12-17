import os
import tempfile

_tmp = tempfile.mkdtemp(prefix="fraudshield_test_")
# SQLite by default; set TEST_DATABASE_URL (e.g. postgresql+psycopg://...) to run against PostgreSQL as CI does.
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["MODEL_DIR"] = f"{_tmp}/artifacts"
os.environ["BOOTSTRAP_ACCOUNTS"] = "200"  # small, fast bootstrap model for tests
os.environ["INGEST_API_KEY"] = "test-key"
os.environ["USE_CELERY"] = "false"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.core.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402

API = "/api/v1"
INGEST = {"X-API-Key": "test-key"}


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    yield


@pytest.fixture
def client():
    with TestClient(app) as c:  # lifespan trains the bootstrap model once, then reuses the artifact
        yield c


def register(client, email, password="supersecret1", name="Test User"):
    r = client.post(f"{API}/auth/register", json={"full_name": name, "email": email, "password": password})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture
def admin(client):
    return register(client, "admin@bank.example.com")
