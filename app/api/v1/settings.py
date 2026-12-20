from datetime import datetime, timezone
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import require_roles
from app.models import StoreSetting, User

router = APIRouter(tags=["settings"])


class UpdateSettings(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    business_name: str | None = Field(default=None, alias="businessName", min_length=2, max_length=150)
    business_email: EmailStr | None = Field(default=None, alias="businessEmail")
    business_phone: str | None = Field(default=None, alias="businessPhone", min_length=10, max_length=20)
    business_address: str | None = Field(default=None, alias="businessAddress", max_length=500)
    minimum_order_quantity_kg: Decimal | None = Field(
        default=None, alias="minimumOrderQuantityKg", gt=0, le=10000
    )
    minimum_advance_percentage: Decimal | None = Field(default=None, alias="minimumAdvancePercentage", ge=0, le=100)
    allow_cash_on_delivery: bool | None = Field(default=None, alias="allowCashOnDelivery")
    allow_razorpay: bool | None = Field(default=None, alias="allowRazorpay")
    currency: str | None = None
    store_open: bool | None = Field(default=None, alias="storeOpen")

    @field_validator("business_phone")
    @classmethod
    def normalize_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        digits = "".join(character for character in value if character.isdigit())
        if len(digits) > 10:
            digits = digits[-10:]
        if len(digits) != 10 or digits[0] not in "6789":
            raise ValueError("Business phone must be a valid 10-digit Indian mobile number")
        return digits


def _settings_response(row: StoreSetting) -> dict:
    razorpay_configured = bool(
        get_settings().razorpay_key_id and get_settings().razorpay_key_secret
    )
    allow_razorpay = row.AllowRazorpay and razorpay_configured
    return {
        "schemaVersion": 1,
        "minimumOrderQuantityKg": float(row.MinimumOrderQuantityKg),
        "currency": row.Currency,
        "allowCashOnDelivery": row.AllowCashOnDelivery,
        "allowRazorpay": allow_razorpay,
        "businessProfile": {
            "businessName": row.BusinessName,
            "email": row.BusinessEmail,
            "phone": row.BusinessPhone,
        },
        "paymentSettings": {
            "minimumAdvancePercentage": float(row.MinimumAdvancePercentage),
            "allowCashOnDelivery": row.AllowCashOnDelivery,
            "allowRazorpay": allow_razorpay,
        },
        "storeOpen": row.StoreOpen,
        "updatedAt": row.UpdatedAt.isoformat() if row.UpdatedAt else "",
    }


def _active_settings(db: Session) -> StoreSetting:
    row = db.scalar(select(StoreSetting).where(StoreSetting.IsActive == True))
    if not row:
        raise HTTPException(status_code=503, detail="Store settings have not been configured")
    return row


@router.get("/settings/public")
def public_settings(db: Session = Depends(get_db)):
    return _settings_response(_active_settings(db))


@router.get("/admin/settings")
def admin_settings(
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    return _settings_response(_active_settings(db))


@router.put("/admin/settings")
def update_settings(
    payload: UpdateSettings,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    row = _active_settings(db)
    values = payload.model_dump(exclude_unset=True)
    attributes = {
        "business_name": "BusinessName",
        "business_email": "BusinessEmail",
        "business_phone": "BusinessPhone",
        "business_address": "BusinessAddress",
        "minimum_order_quantity_kg": "MinimumOrderQuantityKg",
        "minimum_advance_percentage": "MinimumAdvancePercentage",
        "allow_cash_on_delivery": "AllowCashOnDelivery",
        "allow_razorpay": "AllowRazorpay",
        "currency": "Currency",
        "store_open": "StoreOpen",
    }
    for source, target in attributes.items():
        if source in values:
            setattr(row, target, values[source])
    if row.AllowCashOnDelivery is False and row.AllowRazorpay is False and row.StoreOpen:
        raise HTTPException(status_code=400, detail="At least one payment method must remain enabled")
    row.UpdatedAt = datetime.now(timezone.utc)
    row.UpdatedBy = admin.UserId
    db.commit()
    db.refresh(row)
    return {"updated": True, "settings": _settings_response(row)}
