import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import models  # noqa: F401  (registers tables)
from app.api.v1.router import api_router
from app.core.config import settings
from app.core.database import Base, SessionLocal, engine
from app.services.model_service import ensure_model

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    if settings.AUTO_CREATE_TABLES:
        Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        ensure_model(db)
    yield


app = FastAPI(
    title=f"{settings.PROJECT_NAME} API",
    description="Real-time transaction risk scoring with explainable ML, alerting and case management. "
                "Scores are decision support for human investigators, not automatic fraud verdicts.",
    version="1.0.0",
    lifespan=lifespan,
)
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(api_router, prefix=settings.API_V1_PREFIX)


@app.get("/health", tags=["health"])
def health():
    from app.ml import prediction as ml

    try:
        version = ml.get_bundle()["version"]
    except RuntimeError:
        version = None
    return {"status": "ok", "service": settings.PROJECT_NAME, "model_version": version}
