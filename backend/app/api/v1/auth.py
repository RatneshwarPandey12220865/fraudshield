from typing import Annotated

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func, select

from app.core.deps import DB, AdminUser, CurrentUser
from app.core.security import create_access_token, create_refresh_token, decode_token, hash_password, verify_password
from app.models import AuditLog, User, UserRole
from app.schemas import RefreshRequest, RegisterRequest, TokenPair, UserOut, UserRoleUpdate

router = APIRouter(tags=["auth"])


def _tokens(user: User) -> TokenPair:
    return TokenPair(access_token=create_access_token(user.id, user.role.value),
                     refresh_token=create_refresh_token(user.id))


@router.post("/auth/register", response_model=TokenPair, status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, db: DB):
    """The first account becomes admin; later sign-ups start as read-only viewers until an admin promotes them."""
    if db.scalar(select(User).where(User.email == body.email.lower())):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")
    is_first = (db.scalar(select(func.count(User.id))) or 0) == 0
    user = User(email=body.email.lower(), full_name=body.full_name, hashed_password=hash_password(body.password),
                role=UserRole.ADMIN if is_first else UserRole.VIEWER)
    db.add(user)
    db.commit()
    return _tokens(user)


@router.post("/auth/login", response_model=TokenPair)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], db: DB):
    user = db.scalar(select(User).where(User.email == form.username.lower()))
    if user is None or not verify_password(form.password, user.hashed_password):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Incorrect email or password")
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Account is disabled")
    return _tokens(user)


@router.post("/auth/refresh", response_model=TokenPair)
def refresh(body: RefreshRequest, db: DB):
    try:
        user = db.get(User, int(decode_token(body.refresh_token, "refresh")["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        user = None
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token")
    return _tokens(user)


@router.get("/auth/me", response_model=UserOut)
def me(user: CurrentUser):
    return user


@router.get("/users", response_model=list[UserOut])
def list_users(_: CurrentUser, db: DB):
    return db.scalars(select(User).order_by(User.id)).all()


@router.patch("/users/{user_id}/role", response_model=UserOut)
def change_role(user_id: int, body: UserRoleUpdate, admin: AdminUser, db: DB):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "You cannot change your own role")
    db.add(AuditLog(user_id=admin.id, action="user.role_changed", entity_type="user", entity_id=user.id,
                    details={"from": user.role.value, "to": body.role.value}))
    user.role = body.role
    db.commit()
    return user
