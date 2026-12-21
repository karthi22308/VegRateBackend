from datetime import datetime, timezone
from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_session_token
from app.models import Role, User, UserRole, UserSession


SESSION_COOKIE = "ifresh_session"


def require_trusted_origin(request: Request) -> None:
    origin = request.headers.get("origin")
    if not origin or origin not in get_settings().allowed_origins:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Request origin is not allowed")


def get_current_user(
    ifresh_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not ifresh_session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    token_hash = hash_session_token(ifresh_session)
    session = db.scalar(
        select(UserSession).where(
            UserSession.TokenHash == token_hash,
            UserSession.ExpiresAt > datetime.now(timezone.utc),
            UserSession.RevokedAt.is_(None),
        )
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    user = db.get(User, session.UserId)
    if not user or not user.IsActive:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive")
    return user


def get_optional_user(
    ifresh_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> User | None:
    if not ifresh_session:
        return None
    token_hash = hash_session_token(ifresh_session)
    session = db.scalar(
        select(UserSession).where(
            UserSession.TokenHash == token_hash,
            UserSession.ExpiresAt > datetime.now(timezone.utc),
            UserSession.RevokedAt.is_(None),
        )
    )
    if not session:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Session expired")
    user = db.get(User, session.UserId)
    if not user or not user.IsActive:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User is inactive")
    return user


def require_roles(*role_names: str):
    def dependency(
        user: User = Depends(get_current_user),
        db: Session = Depends(get_db),
    ) -> User:
        owned = set(
            db.scalars(
                select(Role.RoleName)
                .join(UserRole, UserRole.RoleId == Role.RoleId)
                .where(UserRole.UserId == user.UserId)
            )
        )
        if not owned.intersection(role_names):
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
        return user
    return dependency
