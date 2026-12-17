from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import func, select

from app.core.database import utcnow
from app.core.deps import DB, AnalystUser, CurrentUser
from app.models import (
    AlertStatus,
    AuditLog,
    CaseStatus,
    FraudAlert,
    InvestigationCase,
    RiskLevel,
    TransactionLabel,
    User,
)
from app.schemas import AlertOut, CaseOut, CaseUpdate, Page

router = APIRouter(tags=["alerts & cases"])

TERMINAL = {CaseStatus.CONFIRMED_FRAUD, CaseStatus.FALSE_POSITIVE, CaseStatus.CLOSED}


@router.get("/alerts", response_model=Page[AlertOut])
def list_alerts(
    _: CurrentUser,
    db: DB,
    status_: AlertStatus | None = Query(None, alias="status"),
    risk_level: RiskLevel | None = None,
    limit: int = Query(50, le=200),
    offset: int = 0,
):
    stmt = select(FraudAlert).order_by(FraudAlert.id.desc())
    if status_:
        stmt = stmt.where(FraudAlert.status == status_)
    if risk_level:
        stmt = stmt.where(FraudAlert.risk_level == risk_level)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    return Page(items=db.scalars(stmt.limit(limit).offset(offset)).unique().all(), total=total, limit=limit,
                offset=offset)


@router.get("/alerts/{alert_id}", response_model=AlertOut)
def get_alert(alert_id: int, _: CurrentUser, db: DB):
    alert = db.get(FraudAlert, alert_id)
    if alert is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Alert not found")
    return alert


@router.get("/cases", response_model=Page[CaseOut])
def list_cases(
    user: CurrentUser,
    db: DB,
    status_: CaseStatus | None = Query(None, alias="status"),
    mine: bool = False,
    limit: int = Query(50, le=200),
    offset: int = 0,
):
    stmt = select(InvestigationCase).order_by(InvestigationCase.id.desc())
    if status_:
        stmt = stmt.where(InvestigationCase.status == status_)
    if mine:
        stmt = stmt.where(InvestigationCase.assigned_to == user.id)
    total = db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0
    return Page(items=db.scalars(stmt.limit(limit).offset(offset)).unique().all(), total=total, limit=limit,
                offset=offset)


@router.patch("/cases/{case_id}", response_model=CaseOut)
def update_case(case_id: int, body: CaseUpdate, user: AnalystUser, db: DB):
    case = db.get(InvestigationCase, case_id)
    if case is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    events = []
    now = utcnow().isoformat()

    if "assigned_to" in body.model_fields_set and body.assigned_to != case.assigned_to:
        if body.assigned_to is not None and db.get(User, body.assigned_to) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Assignee not found")
        case.assigned_to = body.assigned_to
        events.append({"at": now, "by": user.id, "event": "assigned", "detail": f"Assigned to user {body.assigned_to}"})

    if body.status and body.status != case.status:
        if case.status in TERMINAL and body.status not in TERMINAL:
            events.append({"at": now, "by": user.id, "event": "reopened", "detail": "Case reopened"})
        events.append({"at": now, "by": user.id, "event": "status_changed",
                       "detail": f"{case.status.value} → {body.status.value}"})
        case.status = body.status
        alert, txn = case.alert, case.alert.transaction
        if body.status in TERMINAL:
            case.closed_at = utcnow()
            alert.status = AlertStatus.CLOSED
        else:
            case.closed_at = None
            alert.status = AlertStatus.ACKNOWLEDGED
        # Analyst decisions become ground-truth labels for monitoring and future retraining.
        txn.label = {CaseStatus.CONFIRMED_FRAUD: TransactionLabel.FRAUD,
                     CaseStatus.FALSE_POSITIVE: TransactionLabel.LEGITIMATE}.get(body.status)

    if body.note:
        case.resolution_note = body.note
        events.append({"at": now, "by": user.id, "event": "note", "detail": body.note})

    if events:
        case.history = [*case.history, *events]  # reassign so SQLAlchemy detects the JSON change
        db.add(AuditLog(user_id=user.id, action="case.updated", entity_type="investigation_case", entity_id=case.id,
                        details={"events": [e["event"] for e in events]}))
        db.commit()
        db.refresh(case)  # reload relationships (e.g. assignee) changed via foreign keys
    return case
