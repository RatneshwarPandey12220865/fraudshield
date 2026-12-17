"""Request/response schemas for FraudShield."""

from datetime import datetime
from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.ml.feature_engineering import CHANNELS, MERCHANT_CATEGORIES, TXN_TYPES
from app.models import AlertStatus, CaseStatus, RiskLevel, TransactionLabel, UserRole

T = TypeVar("T")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


# --- auth -------------------------------------------------------------------------------------------
class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(ORM):
    id: int
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool


class UserRoleUpdate(BaseModel):
    role: UserRole


# --- transactions -----------------------------------------------------------------------------------
class TransactionIn(BaseModel):
    external_id: str = Field(min_length=1, max_length=100, description="Upstream ID; re-sending it is idempotent")
    account_id: str = Field(min_length=1, max_length=64)
    amount: Decimal = Field(gt=0, max_digits=18, decimal_places=2)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    txn_type: str = "online_payment"
    merchant_id: str | None = None
    merchant_category: str = "electronics"
    channel: str = "web"
    device_id: str | None = None
    is_international: bool = False
    account_age_days: int = Field(ge=0, le=36500)
    occurred_at: datetime | None = None

    @field_validator("txn_type")
    @classmethod
    def _txn_type(cls, v: str) -> str:
        if v not in TXN_TYPES:
            raise ValueError(f"must be one of {TXN_TYPES}")
        return v

    @field_validator("merchant_category")
    @classmethod
    def _category(cls, v: str) -> str:
        if v not in MERCHANT_CATEGORIES:
            raise ValueError(f"must be one of {MERCHANT_CATEGORIES}")
        return v

    @field_validator("channel")
    @classmethod
    def _channel(cls, v: str) -> str:
        if v not in CHANNELS:
            raise ValueError(f"must be one of {CHANNELS}")
        return v


class PredictionOut(ORM):
    model_version: str
    probability: float
    risk_score: int
    risk_level: RiskLevel
    anomaly_score: float
    reasons: list[str]
    explanation: dict | None
    latency_ms: float


class TransactionOut(ORM):
    id: int
    external_id: str
    account_id: str
    amount: Decimal
    currency: str
    txn_type: str
    merchant_id: str | None
    merchant_category: str
    channel: str
    device_id: str | None
    is_international: bool
    account_age_days: int
    occurred_at: datetime
    label: TransactionLabel | None
    prediction: PredictionOut | None


class ScoreResult(BaseModel):
    transaction: TransactionOut
    alert_id: int | None
    duplicate: bool = False


class PredictOut(PredictionOut):
    features: dict


# --- alerts & cases ---------------------------------------------------------------------------------
class CaseOut(ORM):
    id: int
    alert_id: int
    assigned_to: int | None
    assignee: UserOut | None
    status: CaseStatus
    priority: RiskLevel
    resolution_note: str | None
    history: list
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None


class AlertOut(ORM):
    id: int
    risk_score: int
    risk_level: RiskLevel
    status: AlertStatus
    created_at: datetime
    transaction: TransactionOut
    case: CaseOut | None


class CaseUpdate(BaseModel):
    status: CaseStatus | None = None
    assigned_to: int | None = None
    note: str | None = Field(default=None, max_length=2000)


# --- analytics & models -----------------------------------------------------------------------------
class RiskAnalytics(BaseModel):
    total_transactions: int
    by_level: dict[str, int]
    open_alerts: int
    amount_at_risk: Decimal
    avg_risk_score: float
    alerts_per_day: list[dict]
    top_categories: list[dict]
    score_histogram: list[dict]
    case_outcomes: dict[str, int]


class ModelVersionOut(ORM):
    id: int
    version: str
    algorithm: str
    feature_version: str
    metrics: dict
    comparison: dict
    thresholds: dict
    training_rows: int
    is_active: bool
    trained_at: datetime


class ModelMetricsOut(BaseModel):
    active: ModelVersionOut | None
    live: dict
    drift: dict
    versions: list[ModelVersionOut]
