from decimal import Decimal
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)
    phone_number: str | None = Field(default=None, max_length=20)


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
