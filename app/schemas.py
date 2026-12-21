from decimal import Decimal
import re
from typing import Literal
from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    phone_number: str = Field(max_length=20)
    terms_accepted: Literal[True]

    @field_validator("full_name", mode="before")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        return value.strip() if isinstance(value, str) else value

    @field_validator("email", mode="before")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("phone_number")
    @classmethod
    def normalize_phone_number(cls, value: str) -> str:
        normalized = re.sub(r"[\s\-()]", "", value)
        if normalized.startswith("+91"):
            normalized = normalized[3:]
        elif normalized.startswith("91") and len(normalized) == 12:
            normalized = normalized[2:]
        elif normalized.startswith("0") and len(normalized) == 11:
            normalized = normalized[1:]
        if not re.fullmatch(r"[6-9]\d{9}", normalized):
            raise ValueError("Enter a valid 10-digit Indian mobile number")
        return normalized


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class GoogleLoginRequest(BaseModel):
    id_token: str


class UserResponse(BaseModel):
    user_id: int
    full_name: str
    email: str | None
    phone_number: str | None
    profile_image_url: str | None = None
    roles: list[str]


class CategoryResponse(BaseModel):
    category_id: int
    category_name: str
    tamil_category_name: str | None


class ProductResponse(BaseModel):
    id: str
    name: str
    tamil_name: str | None
    category: str
    price: Decimal
    unit: str
    availability: str
    is_visible: bool
    display_order: int
    image_url: str | None


class PublicSettingsResponse(BaseModel):
    business_name: str
    business_email: str
    business_phone: str
    minimum_order_quantity_kg: Decimal
    minimum_advance_percentage: Decimal
    allow_cash_on_delivery: bool
    allow_razorpay: bool
    currency: str
    store_open: bool
