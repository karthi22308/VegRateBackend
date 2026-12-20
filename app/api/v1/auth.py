from datetime import datetime, timedelta, timezone
import uuid
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from google.oauth2 import id_token
from google.auth.transport import requests
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import SESSION_COOKIE, get_current_user
from app.core.security import create_session_token, hash_password, hash_session_token, verify_password
from app.models import ExternalLogin, Role, User, UserRole, UserSession
from app.schemas import GoogleLoginRequest, LoginRequest, RegisterRequest, UserResponse

router = APIRouter(prefix="/auth", tags=["authentication"])


def create_app_session(db: Session, response: Response, user: User) -> None:
    token = create_session_token()
    now = datetime.now(timezone.utc)
    session = UserSession(
        SessionId=str(uuid.uuid4()),
        UserId=user.UserId,
        TokenHash=hash_session_token(token),
        ExpiresAt=now + timedelta(hours=12),
        CreatedAt=now,
        RevokedAt=None,
        LastUsedAt=now,
    )
    user.LastLoginAt = now
    db.add(session)
    db.commit()
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        secure=settings.app_env == "production",
        samesite="lax",
        path="/",
        max_age=12 * 60 * 60,
    )


def user_response(db: Session, user: User) -> UserResponse:
    roles = list(db.scalars(
        select(Role.RoleName)
        .join(UserRole, UserRole.RoleId == Role.RoleId)
        .where(UserRole.UserId == user.UserId)
    ))
    return UserResponse(
        user_id=user.UserId,
        full_name=user.FullName,
        email=user.Email,
        phone_number=user.PhoneNumber,
        roles=roles,
    )


@router.post("/register", status_code=201)
def register(payload: RegisterRequest, response: Response, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.Email == str(payload.email).lower()))
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user_role = db.scalar(select(Role).where(Role.RoleName == "user"))
    if not user_role:
        raise HTTPException(status_code=500, detail="Default user role is not seeded")
    user = User(
        FullName=payload.full_name.strip(),
        Email=str(payload.email).lower(),
        PhoneNumber=payload.phone_number,
        PasswordHash=hash_password(payload.password),
        IsEmailVerified=False,
        IsPhoneVerified=False,
        IsActive=True,
        CreatedAt=datetime.now(timezone.utc),
        UpdatedAt=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()
    db.add(UserRole(
        UserId=user.UserId,
        RoleId=user_role.RoleId,
        AssignedAt=datetime.now(timezone.utc),
        AssignedBy=None,
    ))
    db.commit()
    create_app_session(db, response, user)
    return user_response(db, user)


@router.post("/login")
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.Email == str(payload.email).lower()))
    if not user or not user.PasswordHash or not verify_password(user.PasswordHash, payload.password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.IsActive:
        raise HTTPException(status_code=403, detail="Account is inactive")
    create_app_session(db, response, user)
    return user_response(db, user)


@router.post("/logout")
def logout(response: Response, ifresh_session: str | None = Cookie(default=None), db: Session = Depends(get_db)):
    if ifresh_session:
        token_hash = hash_session_token(ifresh_session)
        session = db.scalar(select(UserSession).where(UserSession.TokenHash == token_hash))
        if session:
            session.RevokedAt = datetime.now(timezone.utc)
            db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"logged_out": True}


@router.get("/me")
def me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return user_response(db, user)


@router.post("/google")
def google_login(payload: GoogleLoginRequest, response: Response, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.google_client_id:
        raise HTTPException(status_code=503, detail="Google authentication is not configured")
    try:
        claim = id_token.verify_oauth2_token(
            payload.id_token,
            requests.Request(),
            settings.google_client_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid Google ID token") from exc
    subject = claim.get("sub")
    email = claim.get("email")
    email_verified = claim.get("email_verified") is True
    if not subject:
        raise HTTPException(status_code=401, detail="Google subject identifier is missing")
    external = db.scalar(
        select(ExternalLogin).where(
            ExternalLogin.Provider == "google",
            ExternalLogin.ProviderSubject == subject,
        )
    )
    if external:
        user = db.get(User, external.UserId)
        external.LastLoginAt = datetime.now(timezone.utc)
    else:
        if not email or not email_verified:
            raise HTTPException(status_code=401, detail="Google email is missing or unverified")
        user = db.scalar(select(User).where(User.Email == email.lower()))
        if not user:
            user_role = db.scalar(select(Role).where(Role.RoleName == "user"))
            if not user_role:
                raise HTTPException(status_code=500, detail="Default user role is not seeded")
            user = User(
                FullName=claim.get("name") or email.lower(),
                Email=email.lower(),
                PasswordHash=None,
                IsEmailVerified=True,
                IsPhoneVerified=False,
                IsActive=True,
                CreatedAt=datetime.now(timezone.utc),
                UpdatedAt=datetime.now(timezone.utc),
            )
            db.add(user)
            db.flush()
            db.add(UserRole(
                UserId=user.UserId,
                RoleId=user_role.RoleId,
                AssignedAt=datetime.now(timezone.utc),
            ))
        db.add(ExternalLogin(
            UserId=user.UserId,
            Provider="google",
            ProviderSubject=subject,
            ProviderEmail=email.lower(),
            CreatedAt=datetime.now(timezone.utc),
            LastLoginAt=datetime.now(timezone.utc),
        ))
    if not user or not user.IsActive:
        raise HTTPException(status_code=403, detail="Account is inactive")
    db.commit()
    create_app_session(db, response, user)
    return user_response(db, user)
