import os
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

os.environ["DATABASE_URL"] = "mssql+pyodbc://sa:test@localhost/test"
os.environ["APP_ENV"] = "development"
os.environ["FRONTEND_URL"] = "http://localhost:3000"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine, func, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.v1 import auth as auth_api
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models import (
    Category,
    ExternalLogin,
    Order,
    Product,
    Role,
    StoreSetting,
    User,
    UserRole,
    UserSession,
)


@compiles(BigInteger, "sqlite")
def compile_big_integer_for_sqlite(_type, _compiler, **_kwargs):
    return "INTEGER"


@pytest.fixture
def auth_client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

    def override_get_db():
        db = factory()
        try:
            yield db
        finally:
            db.close()

    def fake_settings():
        return SimpleNamespace(
            app_env="test",
            google_client_id="test-google-client",
            allowed_origins=["http://localhost:3000"],
        )

    monkeypatch.setattr(auth_api, "get_settings", fake_settings)
    from app.core import config
    from app.core import rate_limit

    monkeypatch.setattr(config, "get_settings", fake_settings)
    with rate_limit._lock:
        rate_limit._requests.clear()
    app.dependency_overrides[get_db] = override_get_db

    now = datetime.now(timezone.utc)
    with factory() as db:
        db.add(Role(RoleName="user", Description="Customer", CreatedAt=now))
        db.add(Role(RoleName="admin", Description="Administrator", CreatedAt=now))
        db.commit()

    try:
        with TestClient(app) as client:
            yield client, factory
    finally:
        app.dependency_overrides.pop(get_db, None)
        Base.metadata.drop_all(engine)
        engine.dispose()


def origin_headers():
    return {"Origin": "http://localhost:3000"}


def registration_payload(**overrides):
    return {
        "full_name": "  Asha Customer  ",
        "email": "Asha.Customer@example.com",
        "phone_number": "+91 9876543210",
        "password": "SecurePassword123",
        "terms_accepted": True,
        **overrides,
    }


def create_local_user(factory, email="customer@example.com", verified=False, role_name="user"):
    now = datetime.now(timezone.utc)
    with factory() as db:
        role = db.scalar(select(Role).where(Role.RoleName == role_name))
        user = User(
            FullName="Local Customer",
            Email=email,
            PhoneNumber="9876543210",
            PasswordHash=hash_password("SecurePassword123"),
            IsEmailVerified=verified,
            IsPhoneVerified=False,
            IsActive=True,
            CreatedAt=now,
            UpdatedAt=now,
        )
        db.add(user)
        db.flush()
        db.add(UserRole(UserId=user.UserId, RoleId=role.RoleId, AssignedAt=now))
        db.commit()
        return user.UserId


def google_claims(**overrides):
    return {
        "sub": "google-subject-1",
        "iss": "https://accounts.google.com",
        "aud": "test-google-client",
        "exp": (datetime.now(timezone.utc) + timedelta(minutes=5)).timestamp(),
        "email": "google.customer@example.com",
        "email_verified": True,
        "name": "Google Customer",
        "picture": "https://example.com/avatar.png",
        **overrides,
    }


def test_registration_creates_customer_role_hash_and_session(auth_client):
    client, factory = auth_client

    response = client.post(
        "/api/v1/auth/register",
        json=registration_payload(),
        headers=origin_headers(),
    )

    assert response.status_code == 201
    body = response.json()
    assert body["full_name"] == "Asha Customer"
    assert body["email"] == "asha.customer@example.com"
    assert body["phone_number"] == "9876543210"
    assert body["roles"] == ["user"]
    assert body["profile_image_url"] is None
    assert "password" not in body
    assert "HttpOnly" in response.headers["set-cookie"]
    with factory() as db:
        user = db.scalar(select(User).where(User.Email == "asha.customer@example.com"))
        assert user is not None
        assert user.PasswordHash != "SecurePassword123"
        assert user.PasswordHash.startswith("$argon2")
        assert db.scalar(select(func.count(UserSession.SessionId))) == 1
        assert list(db.scalars(select(UserRole.RoleId).where(UserRole.UserId == user.UserId))) == [
            db.scalar(select(Role.RoleId).where(Role.RoleName == "user"))
        ]


def test_production_session_cookie_allows_credentialed_cross_site_requests(
    auth_client, monkeypatch
):
    client, _ = auth_client
    monkeypatch.setattr(
        auth_api,
        "get_settings",
        lambda: SimpleNamespace(
            app_env="production",
            google_client_id="test-google-client",
            allowed_origins=["https://www.ifresh.food"],
        ),
    )

    response = client.post(
        "/api/v1/auth/register",
        json=registration_payload(),
        headers=origin_headers(),
    )

    cookie = response.headers["set-cookie"].lower()
    assert response.status_code == 201
    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=none" in cookie


def test_registration_rejects_duplicate_email_case_insensitively(auth_client):
    client, _ = auth_client
    first = client.post(
        "/api/v1/auth/register",
        json=registration_payload(),
        headers=origin_headers(),
    )
    duplicate = client.post(
        "/api/v1/auth/register",
        json=registration_payload(email="ASHA.CUSTOMER@example.com", phone_number="9123456789"),
        headers=origin_headers(),
    )

    assert first.status_code == 201
    assert duplicate.status_code == 409


@pytest.mark.parametrize(
    "overrides",
    [
        {"phone_number": "12345"},
        {"password": "short"},
        {"terms_accepted": False},
    ],
)
def test_registration_rejects_invalid_input(auth_client, overrides):
    client, factory = auth_client

    response = client.post(
        "/api/v1/auth/register",
        json=registration_payload(**overrides),
        headers=origin_headers(),
    )

    assert response.status_code == 422
    with factory() as db:
        assert db.scalar(select(func.count(User.UserId))) == 0


def test_login_sets_session_and_rejects_invalid_password(auth_client):
    client, factory = auth_client
    create_local_user(factory)

    success = client.post(
        "/api/v1/auth/login",
        json={"email": "CUSTOMER@example.com", "password": "SecurePassword123"},
        headers=origin_headers(),
    )
    invalid = client.post(
        "/api/v1/auth/login",
        json={"email": "customer@example.com", "password": "incorrect password"},
        headers=origin_headers(),
    )

    assert success.status_code == 200
    assert success.json()["roles"] == ["user"]
    assert "HttpOnly" in success.headers["set-cookie"]
    assert invalid.status_code == 401
    with factory() as db:
        assert db.scalar(select(func.count(UserSession.SessionId))) == 1


def test_authentication_mutations_reject_untrusted_origins(auth_client):
    client, _ = auth_client

    response = client.post(
        "/api/v1/auth/login",
        json={"email": "customer@example.com", "password": "SecurePassword123"},
    )

    assert response.status_code == 403


def test_login_is_rate_limited(auth_client):
    client, _ = auth_client

    responses = [
        client.post(
            "/api/v1/auth/login",
            json={"email": "missing@example.com", "password": "wrong"},
            headers=origin_headers(),
        )
        for _ in range(11)
    ]

    assert all(response.status_code == 401 for response in responses[:10])
    assert responses[10].status_code == 429
    assert int(responses[10].headers["retry-after"]) > 0


@pytest.mark.parametrize("token", ["invalid", "expired"])
def test_google_rejects_invalid_and_expired_tokens(auth_client, monkeypatch, token):
    client, _ = auth_client

    def verify(_token, _request, _audience):
        if token == "invalid":
            raise ValueError("invalid signature")
        return google_claims(exp=(datetime.now(timezone.utc) - timedelta(minutes=1)).timestamp())

    monkeypatch.setattr(auth_api.id_token, "verify_oauth2_token", verify)
    response = client.post(
        "/api/v1/auth/google",
        json={"id_token": token},
        headers=origin_headers(),
    )

    assert response.status_code == 401


def test_google_rejects_unverified_email(auth_client, monkeypatch):
    client, _ = auth_client
    monkeypatch.setattr(
        auth_api.id_token,
        "verify_oauth2_token",
        lambda *_args: google_claims(email_verified=False),
    )

    response = client.post(
        "/api/v1/auth/google",
        json={"id_token": "token"},
        headers=origin_headers(),
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "unexpected-client"},
        {"iss": "https://unexpected.example"},
        {"sub": ""},
    ],
)
def test_google_rejects_invalid_verified_claims(auth_client, monkeypatch, overrides):
    client, _ = auth_client
    monkeypatch.setattr(
        auth_api.id_token,
        "verify_oauth2_token",
        lambda *_args: google_claims(**overrides),
    )

    response = client.post(
        "/api/v1/auth/google",
        json={"id_token": "token"},
        headers=origin_headers(),
    )

    assert response.status_code == 401


def test_google_registration_and_existing_external_login(auth_client, monkeypatch):
    client, factory = auth_client
    monkeypatch.setattr(
        auth_api.id_token,
        "verify_oauth2_token",
        lambda *_args: google_claims(),
    )

    first = client.post(
        "/api/v1/auth/google",
        json={"id_token": "token"},
        headers=origin_headers(),
    )
    second = client.post(
        "/api/v1/auth/google",
        json={"id_token": "token"},
        headers=origin_headers(),
    )

    assert first.status_code == 200
    assert second.status_code == 200
    assert first.json()["user_id"] == second.json()["user_id"]
    assert first.json()["roles"] == ["user"]
    assert first.json()["profile_image_url"] == "https://example.com/avatar.png"
    assert "HttpOnly" in first.headers["set-cookie"]
    with factory() as db:
        assert db.scalar(select(func.count(User.UserId))) == 1
        assert db.scalar(select(func.count(ExternalLogin.ExternalLoginId))) == 1
        assert db.scalar(select(func.count(UserSession.SessionId))) == 2


def test_google_does_not_link_an_unverified_local_account(auth_client, monkeypatch):
    client, factory = auth_client
    create_local_user(factory, email="google.customer@example.com", verified=False)
    monkeypatch.setattr(
        auth_api.id_token,
        "verify_oauth2_token",
        lambda *_args: google_claims(),
    )

    response = client.post(
        "/api/v1/auth/google",
        json={"id_token": "token"},
        headers=origin_headers(),
    )

    assert response.status_code == 409
    with factory() as db:
        assert db.scalar(select(func.count(ExternalLogin.ExternalLoginId))) == 0


def test_google_links_an_existing_verified_local_account(auth_client, monkeypatch):
    client, factory = auth_client
    user_id = create_local_user(factory, email="google.customer@example.com", verified=True)
    monkeypatch.setattr(
        auth_api.id_token,
        "verify_oauth2_token",
        lambda *_args: google_claims(),
    )

    response = client.post(
        "/api/v1/auth/google",
        json={"id_token": "token"},
        headers=origin_headers(),
    )

    assert response.status_code == 200
    assert response.json()["user_id"] == user_id
    with factory() as db:
        assert db.scalar(select(func.count(ExternalLogin.ExternalLoginId))) == 1


def test_google_does_not_link_a_privileged_account(auth_client, monkeypatch):
    client, factory = auth_client
    create_local_user(
        factory,
        email="google.customer@example.com",
        verified=True,
        role_name="admin",
    )
    monkeypatch.setattr(
        auth_api.id_token,
        "verify_oauth2_token",
        lambda *_args: google_claims(),
    )

    response = client.post(
        "/api/v1/auth/google",
        json={"id_token": "token"},
        headers=origin_headers(),
    )

    assert response.status_code == 409
    with factory() as db:
        assert db.scalar(select(func.count(ExternalLogin.ExternalLoginId))) == 0


def test_logout_revokes_session_and_me_returns_profile(auth_client):
    client, factory = auth_client
    created = client.post(
        "/api/v1/auth/register",
        json=registration_payload(),
        headers=origin_headers(),
    )
    assert created.status_code == 201

    profile = client.get("/api/v1/auth/me")
    logout = client.post("/api/v1/auth/logout", headers=origin_headers())
    after_logout = client.get("/api/v1/auth/me")

    assert profile.status_code == 200
    assert profile.json()["email"] == "asha.customer@example.com"
    assert after_logout.status_code == 401
    assert "Max-Age=0" in logout.headers["set-cookie"]
    with factory() as db:
        session = db.scalar(select(UserSession))
        assert session.RevokedAt is not None


def test_checkout_requires_authentication_and_accepts_customer_session(auth_client):
    client, factory = auth_client
    order_payload = {
        "idempotency_key": "test-order-key-0001",
        "payment_method": "COD",
        "customer": {
            "name": "Asha Customer",
            "business_name": "Asha Foods",
            "phone": "9876543210",
            "email": "asha.customer@example.com",
            "address": "12 Market Road",
            "city": "Coimbatore",
            "district": "Coimbatore",
            "pincode": "641001",
        },
        "items": [{"product_id": "test-potato", "quantity": 100}],
    }
    unauthenticated = client.post(
        "/api/v1/orders",
        json=order_payload,
        headers=origin_headers(),
    )
    assert unauthenticated.status_code == 401

    now = datetime.now(timezone.utc)
    with factory() as db:
        category = Category(
            CategoryName="Vegetables",
            IsActive=True,
            DisplayOrder=0,
            CreatedAt=now,
            UpdatedAt=now,
        )
        db.add(category)
        db.flush()
        db.add(Product(
            ProductId="test-potato",
            ProductName="Potato",
            CategoryId=category.CategoryId,
            Unit="kg",
            Price=Decimal("10.00"),
            IsAvailable=True,
            IsVisible=True,
            IsDeleted=False,
            DisplayOrder=0,
            CreatedAt=now,
            UpdatedAt=now,
        ))
        db.add(StoreSetting(
            BusinessName="iFresh",
            BusinessEmail="hello@example.com",
            BusinessPhone="9876543210",
            MinimumOrderQuantityKg=Decimal("100"),
            MinimumAdvancePercentage=Decimal("0"),
            AllowCashOnDelivery=True,
            AllowRazorpay=False,
            Currency="INR",
            StoreOpen=True,
            IsActive=True,
            UpdatedAt=now,
        ))
        db.commit()

    registered = client.post(
        "/api/v1/auth/register",
        json=registration_payload(),
        headers=origin_headers(),
    )
    assert registered.status_code == 201
    ordered = client.post(
        "/api/v1/orders",
        json=order_payload,
        headers=origin_headers(),
    )

    assert ordered.status_code == 201
    assert ordered.json()["invoice_number"]
    with factory() as db:
        order = db.scalar(select(Order))
        assert order.UserId == registered.json()["user_id"]
