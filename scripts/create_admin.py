from datetime import datetime, timezone
from getpass import getpass

from pydantic import EmailStr, TypeAdapter, ValidationError
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models import Role, User, UserRole


def main() -> None:
    if get_settings().app_env != "development":
        raise RuntimeError("The interactive admin bootstrap is restricted to development")

    email = input("Admin email: ").strip().lower()
    full_name = input("Admin full name: ").strip()
    if len(full_name) < 2 or len(full_name) > 150:
        raise ValueError("Admin full name must be between 2 and 150 characters")
    try:
        email = str(TypeAdapter(EmailStr).validate_python(email))
    except (ValidationError, ValueError) as exc:
        raise ValueError("Enter a valid admin email address") from exc
    password = getpass("Admin password (minimum 12 characters): ")
    if len(password) < 12:
        raise ValueError("Admin password must be at least 12 characters")

    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        role = db.scalar(select(Role).where(Role.RoleName == "admin"))
        if not role:
            raise RuntimeError("Admin role is missing; apply the database seed migrations first")
        user = db.scalar(select(User).where(User.Email == email))
        if user:
            raise ValueError("An account with that email already exists; bootstrap will not replace credentials")
        user = User(
            FullName=full_name,
            Email=email,
            PasswordHash=hash_password(password),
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
            RoleId=role.RoleId,
            AssignedAt=now,
        ))
        db.commit()
        print(f"Admin account created for {email}")


if __name__ == "__main__":
    main()
