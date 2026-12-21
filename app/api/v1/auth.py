from datetime import datetime, timedelta, timezone
import uuid
from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status
from google.oauth2 import id_token
from google.auth.transport import requests
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import SESSION_COOKIE, get_current_user, require_trusted_origin
from app.core.rate_limit import auth_rate_limit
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
        samesite="none" if settings.app_env == "production" else "lax",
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
        profile_image_url=user.ProfileImageUrl,
        roles=roles,
    )


@router.post("/register", status_code=201)
def register(
    payload: RegisterRequest,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(require_trusted_origin),
    __: None = Depends(auth_rate_limit("register", limit=5)),
):
    email = str(payload.email).strip().lower()
    existing = db.scalar(select(User).where(func.lower(User.Email) == email))
    if existing:
        raise HTTPException(status_code=409, detail="An account with this email already exists")
    user_role = db.scalar(select(Role).where(Role.RoleName == "user"))
    if not user_role:
        raise HTTPException(status_code=500, detail="Default user role is not seeded")
    user = User(
        FullName=payload.full_name.strip(),
        Email=email,
        PhoneNumber=payload.phone_number,
        PasswordHash=hash_password(payload.password),
        IsEmailVerified=False,
        IsPhoneVerified=False,
        IsActive=True,
        CreatedAt=datetime.now(timezone.utc),
        UpdatedAt=datetime.now(timezone.utc),
    )
    try:
        db.add(user)
        db.flush()
        db.add(UserRole(
            UserId=user.UserId,
            RoleId=user_role.RoleId,
            AssignedAt=datetime.now(timezone.utc),
            AssignedBy=None,
        ))
        create_app_session(db, response, user)
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An account with this email or mobile number already exists",
        ) from exc
    return user_response(db, user)


@router.post("/login")
def login(
    payload: LoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(require_trusted_origin),
    __: None = Depends(auth_rate_limit("login", limit=10)),
):
    email = str(payload.email).strip().lower()
    user = db.scalar(select(User).where(func.lower(User.Email) == email))
    if not user or not user.PasswordHash or not verify_password(user.PasswordHash, payload.password):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    if not user.IsActive:
        raise HTTPException(status_code=403, detail="Account is inactive")
    create_app_session(db, response, user)
    return user_response(db, user)


@router.post("/logout")
def logout(
    response: Response,
    ifresh_session: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    _: None = Depends(require_trusted_origin),
):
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
def google_login(
    payload: GoogleLoginRequest,
    response: Response,
    db: Session = Depends(get_db),
    _: None = Depends(require_trusted_origin),
    __: None = Depends(auth_rate_limit("google", limit=10)),
):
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
    issuer = claim.get("iss")
    expiration = claim.get("exp")
    if (
        not isinstance(subject, str)
        or not subject.strip()
        or len(subject) > 255
        or issuer not in {"accounts.google.com", "https://accounts.google.com"}
        or claim.get("aud") != settings.google_client_id
        or not isinstance(expiration, (int, float))
        or expiration <= datetime.now(timezone.utc).timestamp()
    ):
        raise HTTPException(status_code=401, detail="Invalid Google ID token")
    if not isinstance(email, str) or not email.strip() or len(email) > 320 or not email_verified:
        raise HTTPException(status_code=401, detail="Google email is missing or unverified")
    email = email.strip().lower()
    picture = claim.get("picture")
    if isinstance(picture, str):
        picture = picture.strip()[:2048] or None
    else:
        picture = None
    full_name = claim.get("name")
    if not isinstance(full_name, str) or not full_name.strip():
        full_name = email
    full_name = full_name.strip()[:150]
    now = datetime.now(timezone.utc)

    external = db.scalar(
        select(ExternalLogin).where(
            ExternalLogin.Provider == "google",
            ExternalLogin.ProviderSubject == subject,
        )
    )
    if external:
        user = db.get(User, external.UserId)
        if not user:
            raise HTTPException(status_code=401, detail="Google account is not linked to an active user")
        external.LastLoginAt = now
        if picture:
            user.ProfileImageUrl = picture
    else:
        user = db.scalar(select(User).where(func.lower(User.Email) == email))
        if user:
            if not user.IsEmailVerified:
                raise HTTPException(
                    status_code=409,
                    detail="An account with this email already exists. Sign in with that account before linking Google.",
                )
            existing_roles = set(
                db.scalars(
                    select(Role.RoleName)
                    .join(UserRole, UserRole.RoleId == Role.RoleId)
                    .where(UserRole.UserId == user.UserId)
                )
            )
            if "user" not in existing_roles or existing_roles.intersection({"admin", "farmer"}):
                raise HTTPException(
                    status_code=409,
                    detail="Google sign-in cannot be linked to this account. Sign in with its existing credentials.",
                )
            other_google_login = db.scalar(
                select(ExternalLogin).where(
                    ExternalLogin.UserId == user.UserId,
                    ExternalLogin.Provider == "google",
                )
            )
            if other_google_login:
                raise HTTPException(
                    status_code=409,
                    detail="A different Google account is already linked to this email.",
                )
            if picture:
                user.ProfileImageUrl = picture
        else:
            user_role = db.scalar(select(Role).where(Role.RoleName == "user"))
            if not user_role:
                raise HTTPException(status_code=500, detail="Default user role is not seeded")
            user = User(
                FullName=full_name,
                Email=email,
                PhoneNumber=None,
                ProfileImageUrl=picture,
                PasswordHash=None,
                IsEmailVerified=True,
                IsPhoneVerified=False,
                IsActive=True,
                CreatedAt=now,
                UpdatedAt=now,
            )
            db.add(user)
            db.flush()
            db.add(UserRole(
                UserId=user.UserId,
                RoleId=user_role.RoleId,
                AssignedAt=now,
            ))
        db.add(ExternalLogin(
            UserId=user.UserId,
            Provider="google",
            ProviderSubject=subject,
            ProviderEmail=email,
            CreatedAt=now,
            LastLoginAt=now,
        ))

    if not user.IsActive:
        raise HTTPException(status_code=403, detail="Account is inactive")
    try:
        create_app_session(db, response, user)
    except IntegrityError as exc:
        db.rollback()
        external = db.scalar(
            select(ExternalLogin).where(
                ExternalLogin.Provider == "google",
                ExternalLogin.ProviderSubject == subject,
            )
        )
        if not external:
            raise HTTPException(
                status_code=409,
                detail="This Google account conflicts with an existing account. Sign in to the existing account first.",
            ) from exc
        user = db.get(User, external.UserId)
        if not user or not user.IsActive:
            raise HTTPException(status_code=403, detail="Account is inactive") from exc
        create_app_session(db, response, user)
    return user_response(db, user)
