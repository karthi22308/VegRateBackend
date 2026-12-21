from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import secrets
from typing import Literal
from zoneinfo import ZoneInfo
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.config import get_settings
from app.core.dependencies import get_current_user, require_roles, require_trusted_origin
from app.models import Category, Order, OrderItem, OrderStatusHistory, Payment, Product, StoreSetting, User
from pydantic import BaseModel, Field

router = APIRouter(tags=["orders"])


class Customer(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    business_name: str = Field(min_length=2, max_length=150)
    phone: str
    email: EmailStr
    address: str = Field(min_length=5, max_length=300)
    city: str
    district: str
    pincode: str
    gst_number: str | None = None
    preferred_delivery_date: str | None = None
    additional_instructions: str | None = None


class OrderLine(BaseModel):
    product_id: str
    quantity: Decimal = Field(gt=0)


class CreateOrder(BaseModel):
    idempotency_key: str = Field(min_length=8, max_length=128)
    payment_method: Literal["COD", "RAZORPAY"]
    customer: Customer
    items: list[OrderLine]


def _delivery_status(status: str) -> str:
    return {
        "Pending Confirmation": "Order Received",
        "Confirmed": "Order Confirmed",
        "Preparing": "Preparing Order",
        "In Transit": "Dispatched",
    }.get(status, status)


def _product_category_name(db: Session, product_id: str | None) -> str:
    if not product_id:
        return ""
    product = db.get(Product, product_id)
    if not product:
        return ""
    category = db.get(Category, product.CategoryId)
    return category.CategoryName if category else ""


def _serialize_order(db: Session, order: Order) -> dict:
    items = list(db.scalars(select(OrderItem).where(OrderItem.OrderId == order.OrderId)))
    history = list(db.scalars(
        select(OrderStatusHistory)
        .where(OrderStatusHistory.OrderId == order.OrderId)
        .order_by(OrderStatusHistory.ChangedAt)
    ))
    payment = db.scalar(select(Payment).where(Payment.OrderId == order.OrderId))
    delivery_status = _delivery_status(order.OrderStatus)
    other_units = sum(
        (item.Quantity for item in items if item.Unit.lower() != "kg"),
        Decimal("0"),
    )
    store_settings = db.scalar(
        select(StoreSetting).where(StoreSetting.IsActive == True)
    )
    return {
        "schemaVersion": 2,
        "invoice_number": order.InvoiceNumber,
        "order_id": str(order.OrderId),
        "idempotency_key": order.IdempotencyKey or order.InvoiceNumber,
        "created_at": order.CreatedAt.isoformat(),
        "updated_at": order.UpdatedAt.isoformat(),
        "status": delivery_status,
        "delivery_status": delivery_status,
        "status_history": [
            {
                "status": _delivery_status(event.NewStatus),
                "timestamp": event.ChangedAt.isoformat(),
                "updated_by": str(event.ChangedBy or "system"),
                "note": event.Notes,
            }
            for event in history
        ],
        "estimated_delivery_date": None,
        "payment": {
            "method": order.PaymentMethod,
            "status": order.PaymentStatus,
            "amount": float(order.OrderTotal),
            "amountPaid": float(order.AmountPaid),
            "remainingBalance": float(order.RemainingBalance),
            "advancePercentage": float(order.AdvancePercentageSnapshot),
            "minimumAdvanceAmount": float(order.MinimumAdvanceAmount),
            "currency": "INR",
            "razorpay_order_id": payment.RazorpayOrderId if payment else None,
            "razorpay_payment_id": None,
            "razorpay_signature_verified": False,
            "paid_at": None,
            "failure_reason": None,
            "events": [],
        },
        "customer": {
            "name": order.CustomerNameSnapshot,
            "business_name": order.BusinessNameSnapshot,
            "phone": order.PhoneSnapshot,
            "email": order.EmailSnapshot,
            "address": order.DeliveryAddress,
            "city": order.City,
            "district": order.District,
            "pincode": order.Pincode,
            "gst_number": None,
            "preferred_delivery_date": None,
            "additional_instructions": order.CustomerNotes,
        },
        "items": [
            {
                "product_id": item.ProductId or "",
                "product_name": item.ProductNameSnapshot,
                "category": _product_category_name(db, item.ProductId),
                "quantity": float(item.Quantity),
                "unit": item.Unit,
                "unit_price": float(item.UnitPriceSnapshot),
                "line_total": float(item.LineTotal),
            }
            for item in items
        ],
        "total_quantity_kg": float(order.TotalQuantityKg),
        "total_other_units": float(other_units),
        "estimated_total": float(order.OrderTotal),
        "currency": "INR",
        "minimum_order_kg": float(store_settings.MinimumOrderQuantityKg)
        if store_settings
        else 0,
    }


def generate_invoice(db: Session) -> str:
    date_part = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y%m%d")
    for _ in range(20):
        candidate = f"VR-{date_part}-{secrets.token_hex(2).upper()}"
        if db.scalar(select(Order.OrderId).where(Order.InvoiceNumber == candidate)) is None:
            return candidate
    raise RuntimeError("Could not generate unique invoice number")


@router.post("/orders", status_code=201)
def create_order(
    payload: CreateOrder,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("user")),
    _: None = Depends(require_trusted_origin),
):
    settings = db.scalar(select(StoreSetting).where(StoreSetting.IsActive == True))
    if not settings or not settings.StoreOpen:
        raise HTTPException(status_code=409, detail="Wholesale ordering is currently paused")
    if payload.payment_method == "COD" and not settings.AllowCashOnDelivery:
        raise HTTPException(status_code=400, detail="Cash on Delivery is disabled")
    if payload.payment_method == "RAZORPAY" and not settings.AllowRazorpay:
        raise HTTPException(status_code=400, detail="Razorpay is disabled")
    payment_config = get_settings()
    if payload.payment_method == "RAZORPAY" and not (
        payment_config.razorpay_key_id and payment_config.razorpay_key_secret
    ):
        raise HTTPException(status_code=503, detail="Razorpay is not configured")

    existing = db.scalar(select(Order).where(Order.IdempotencyKey == payload.idempotency_key))
    if existing:
        if existing.UserId != user.UserId:
            raise HTTPException(status_code=409, detail="Idempotency key is already associated with another order")
        result = _serialize_order(db, existing)
        result["deduplicated"] = True
        return result

    if not payload.items:
        raise HTTPException(status_code=400, detail="At least one order item is required")
    total_quantity = Decimal("0")
    total_other_units = Decimal("0")
    subtotal = Decimal("0")
    snapshot_items = []
    for line in payload.items:
        product = db.get(Product, line.product_id)
        if not product or product.IsDeleted or not product.IsVisible or not product.IsAvailable:
            raise HTTPException(status_code=400, detail=f"Product {line.product_id} is unavailable")
        quantity = line.quantity.quantize(Decimal("1"), rounding=ROUND_HALF_UP)
        if quantity != line.quantity:
            raise HTTPException(status_code=400, detail="Whole-number quantities are required")
        if quantity > Decimal("10000"):
            raise HTTPException(status_code=400, detail="Quantity exceeds maximum")
        line_total = (quantity * product.Price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if product.Unit.lower() == "kg":
            total_quantity += quantity
        else:
            total_other_units += quantity
        subtotal += line_total
        snapshot_items.append((product, quantity, line_total))

    if total_quantity < settings.MinimumOrderQuantityKg:
        raise HTTPException(status_code=400, detail=f"Minimum total order weight is {settings.MinimumOrderQuantityKg} KG")

    advance_pct = settings.MinimumAdvancePercentage if payload.payment_method == "RAZORPAY" else Decimal("0")
    minimum_advance = (subtotal * advance_pct / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    now = datetime.now(timezone.utc)
    order = Order(
        InvoiceNumber=generate_invoice(db),
        IdempotencyKey=payload.idempotency_key,
        UserId=user.UserId if user else None,
        CustomerNameSnapshot=payload.customer.name,
        BusinessNameSnapshot=payload.customer.business_name,
        EmailSnapshot=payload.customer.email,
        PhoneSnapshot=payload.customer.phone,
        DeliveryAddress=payload.customer.address,
        City=payload.customer.city,
        District=payload.customer.district,
        Pincode=payload.customer.pincode,
        OrderStatus="Order Received",
        PaymentStatus="COD Due" if payload.payment_method == "COD" else "Pending",
        PaymentMethod=payload.payment_method,
        TotalQuantityKg=total_quantity,
        Subtotal=subtotal,
        OrderTotal=subtotal,
        AdvancePercentageSnapshot=advance_pct,
        MinimumAdvanceAmount=minimum_advance,
        AmountPaid=Decimal("0"),
        RemainingBalance=subtotal,
        CustomerNotes=payload.customer.additional_instructions,
        CreatedAt=now,
        UpdatedAt=now,
    )
    db.add(order)
    db.flush()
    for product, quantity, line_total in snapshot_items:
        db.add(OrderItem(
            OrderId=order.OrderId,
            ProductId=product.ProductId,
            ProductNameSnapshot=product.ProductName,
            TamilProductNameSnapshot=product.TamilProductName,
            Quantity=quantity,
            Unit=product.Unit,
            UnitPriceSnapshot=product.Price,
            LineTotal=line_total,
            CreatedAt=now,
        ))
    db.add(OrderStatusHistory(
        OrderId=order.OrderId,
        PreviousStatus=None,
        NewStatus="Order Received",
        Notes="Order created",
        ChangedAt=now,
    ))
    db.add(Payment(
        OrderId=order.OrderId,
        PaymentProvider="RAZORPAY" if payload.payment_method == "RAZORPAY" else "COD",
        PaymentMethod=payload.payment_method,
        Amount=subtotal,
        PaymentStatus=order.PaymentStatus,
        CreatedAt=now,
        UpdatedAt=now,
    ))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.scalar(select(Order).where(Order.IdempotencyKey == payload.idempotency_key))
        if not existing:
            raise
        result = _serialize_order(db, existing)
        result["deduplicated"] = True
        return result
    db.refresh(order)
    return {
        "order_id": str(order.OrderId),
        "invoice_number": order.InvoiceNumber,
        "created_at": order.CreatedAt.isoformat(),
        "status": order.OrderStatus,
        "delivery_status": "Order Received",
        "payment_status": order.PaymentStatus,
        "payment": {
            "method": order.PaymentMethod,
            "status": order.PaymentStatus,
            "amount": float(order.OrderTotal),
            "currency": settings.Currency,
        },
        "customer": payload.customer.model_dump(),
        "items": [
            {
                "product_id": product.ProductId,
                "product_name": product.ProductName,
                "category": db.get(Category, product.CategoryId).CategoryName,
                "quantity": float(quantity),
                "unit": product.Unit,
                "unit_price": float(product.Price),
                "line_total": float(line_total),
            }
            for product, quantity, line_total in snapshot_items
        ],
        "total_quantity_kg": float(order.TotalQuantityKg),
        "total_other_units": float(total_other_units),
        "estimated_total": float(order.OrderTotal),
        "currency": settings.Currency,
        "minimum_order_kg": float(settings.MinimumOrderQuantityKg),
        "message": "Your order has been received.",
        "deduplicated": False,
    }


@router.get("/orders/my-orders")
def my_orders(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    rows = db.scalars(
        select(Order).where(Order.UserId == user.UserId)
        .order_by(Order.CreatedAt.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return [{"order_id": r.OrderId, "invoice_number": r.InvoiceNumber, "status": r.OrderStatus, "payment_status": r.PaymentStatus} for r in rows]


@router.get("/tracking/{invoice_number}")
def tracking(invoice_number: str, phone: str = Query(...), db: Session = Depends(get_db)):
    order = db.scalar(select(Order).where(Order.InvoiceNumber == invoice_number.upper(), Order.PhoneSnapshot == phone))
    if not order:
        raise HTTPException(status_code=404, detail="No matching order found")
    history = db.scalars(select(OrderStatusHistory).where(OrderStatusHistory.OrderId == order.OrderId).order_by(OrderStatusHistory.ChangedAt))
    return {
        "invoice_number": order.InvoiceNumber,
        "status": order.OrderStatus,
        "payment_status": order.PaymentStatus,
        "order_total": order.OrderTotal,
        "amount_paid": order.AmountPaid,
        "remaining_balance": order.RemainingBalance,
        "history": [{"status": h.NewStatus, "notes": h.Notes, "changed_at": h.ChangedAt} for h in history],
    }


@router.post("/tracking")
def track_order(payload: dict, db: Session = Depends(get_db)):
    invoice_number = payload.get("invoice_number")
    phone = payload.get("phone")
    if not isinstance(invoice_number, str) or not invoice_number.strip() or not isinstance(phone, str) or not phone.strip():
        raise HTTPException(status_code=400, detail="Invoice number and registered mobile number are required")
    order = db.scalar(
        select(Order).where(
            Order.InvoiceNumber == invoice_number.strip().upper(),
            Order.PhoneSnapshot == phone.strip(),
        )
    )
    if not order:
        raise HTTPException(status_code=404, detail="No matching order found for that invoice number and mobile number")
    history = list(db.scalars(
        select(OrderStatusHistory)
        .where(OrderStatusHistory.OrderId == order.OrderId)
        .order_by(OrderStatusHistory.ChangedAt)
    ))
    status_map = {
        "Pending Confirmation": "Order Received",
        "Confirmed": "Order Confirmed",
        "Preparing": "Preparing Order",
        "In Transit": "Dispatched",
    }
    items = list(db.scalars(select(OrderItem).where(OrderItem.OrderId == order.OrderId)))
    total_other_units = sum(
        (item.Quantity for item in items if item.Unit.lower() != "kg"),
        Decimal("0"),
    )
    return {
        "invoice_number": order.InvoiceNumber,
        "created_at": order.CreatedAt.isoformat(),
        "total_quantity_kg": float(order.TotalQuantityKg),
        "total_other_units": float(total_other_units),
        "delivery_status": status_map.get(order.OrderStatus, order.OrderStatus),
        "payment_status": order.PaymentStatus,
        "payment_method": order.PaymentMethod,
        "estimated_delivery_date": None,
        "status_history": [
            {
                "status": status_map.get(event.NewStatus, event.NewStatus),
                "timestamp": event.ChangedAt.isoformat(),
            }
            for event in history
        ],
    }


@router.get("/admin/orders")
def admin_orders(db: Session = Depends(get_db), _: User = Depends(require_roles("admin"))):
    return [
        _serialize_order(db, order)
        for order in db.scalars(select(Order).order_by(Order.CreatedAt.desc()).limit(500))
    ]


@router.get("/admin/orders/{invoice_number}")
def admin_order(
    invoice_number: str,
    db: Session = Depends(get_db),
    _: User = Depends(require_roles("admin")),
):
    order = db.scalar(select(Order).where(Order.InvoiceNumber == invoice_number.upper()))
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    return _serialize_order(db, order)


@router.patch("/admin/orders/{invoice_number}")
def update_admin_order(
    invoice_number: str,
    payload: dict,
    db: Session = Depends(get_db),
    admin: User = Depends(require_roles("admin")),
):
    order = db.scalar(select(Order).where(Order.InvoiceNumber == invoice_number.upper()))
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    delivery_status = payload.get("deliveryStatus")
    payment_status = payload.get("paymentStatus")
    valid_delivery_statuses = {
        "Order Received",
        "Order Confirmed",
        "Preparing Order",
        "Dispatched",
        "Out for Delivery",
        "Delivered",
        "Cancelled",
    }
    valid_payment_statuses = {
        "Pending",
        "Paid",
        "Partially Paid – Advance Received",
        "Paid – Full Amount",
        "Failed",
        "Refunded",
        "COD Due",
    }
    if delivery_status not in valid_delivery_statuses:
        raise HTTPException(status_code=400, detail="A valid deliveryStatus is required")
    if payment_status is not None and payment_status not in valid_payment_statuses:
        raise HTTPException(status_code=400, detail="Invalid paymentStatus")
    old_status = _delivery_status(order.OrderStatus)
    now = datetime.now(timezone.utc)
    order.OrderStatus = delivery_status
    order.UpdatedAt = now
    db.add(OrderStatusHistory(
        OrderId=order.OrderId,
        PreviousStatus=old_status,
        NewStatus=delivery_status,
        Notes=payload.get("note"),
        ChangedBy=admin.UserId,
        ChangedAt=now,
    ))
    if payment_status is not None:
        order.PaymentStatus = payment_status
        if payment_status in {"Paid", "Paid – Full Amount"}:
            order.AmountPaid = order.OrderTotal
            order.RemainingBalance = Decimal("0")
        payment = db.scalar(select(Payment).where(Payment.OrderId == order.OrderId))
        if payment:
            payment.PaymentStatus = payment_status
            payment.UpdatedAt = now
    db.commit()
    db.refresh(order)
    return _serialize_order(db, order)
