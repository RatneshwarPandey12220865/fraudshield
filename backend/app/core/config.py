from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    PROJECT_NAME: str = "FraudShield"
    API_V1_PREFIX: str = "/api/v1"

    DATABASE_URL: str = "sqlite:///./fraudshield.db"
    AUTO_CREATE_TABLES: bool = True

    SECRET_KEY: str = "change-me-in-production-use-a-long-random-string"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CORS_ORIGINS: list[str] = ["http://localhost:5174", "http://localhost:3001"]

    # Upstream systems (payment switch, core banking) send transactions with this key in X-API-Key.
    INGEST_API_KEY: str = "dev-ingest-key-change-me"

    USE_CELERY: bool = False
    REDIS_URL: str = "redis://localhost:6379/1"

    # ML
    MODEL_DIR: str = "./artifacts"
    BOOTSTRAP_MODEL_IF_MISSING: bool = True  # train on synthetic data at startup when no artifact exists
    BOOTSTRAP_ACCOUNTS: int = 400
    MLFLOW_TRACKING_URI: str | None = None  # e.g. http://localhost:5000 to log training runs
    DRIFT_WINDOW_DAYS: int = 7
    BUSINESS_UTC_OFFSET_MINUTES: int = 330  # IST; time-of-day features use local business time


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
