import secrets
from typing import Annotated

import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import decode_token
from app.models import User, UserRole

oauth2_scheme = OAuth2PasswordBearer(tokenUrl=f"{settings.API_V1_PREFIX}/auth/login", auto_error=False)
DB = Annotated[Session, Depends(get_db)]


def user_from_token(db: Session, token: str | None) -> User | None:
    if not token:
        return None
    try:
        payload = decode_token(token, "access")
        user = db.get(User, int(payload["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None
    return user if user and user.is_active else None


def get_current_user(db: DB, token: Annotated[str | None, Depends(oauth2_scheme)]) -> User:
    user = user_from_token(db, token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Could not validate credentials",
                            headers={"WWW-Authenticate": "Bearer"})
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*roles: UserRole):
    def checker(user: CurrentUser) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action")
        return user

    return checker


AnalystUser = Annotated[User, Depends(require_roles(UserRole.ADMIN, UserRole.ANALYST))]
AdminUser = Annotated[User, Depends(require_roles(UserRole.ADMIN))]


def ingest_principal(
    db: DB,
    token: Annotated[str | None, Depends(oauth2_scheme)],
    x_api_key: Annotated[str | None, Header()] = None,
) -> User | None:
    """Transactions can be pushed by upstream systems (X-API-Key) or by signed-in analysts/admins (JWT)."""
    if x_api_key is not None:
        if secrets.compare_digest(x_api_key, settings.INGEST_API_KEY):
            return None  # system principal
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
    user = user_from_token(db, token)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Provide a bearer token or X-API-Key")
    if user.role == UserRole.VIEWER:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Viewers cannot submit transactions")
    return user


IngestPrincipal = Annotated[User | None, Depends(ingest_principal)]
