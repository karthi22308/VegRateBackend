import hmac
import hashlib
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session
import razorpay
from app.core.config import get_settings
from app.core.database import get_db
from app.models import Order, Payment, PaymentTransaction, PaymentWebhookEvent
from app.api.v1.orders import _serialize_order

router = APIRouter(tags=["payments"])


@router.post("/payments/razorpay/create-order")
def create_razorpay_order(payload: dict, db: Session = Depends(get_db)):
    settings = get_settings()
    invoice = payload.get("invoice_number")
    order = db.scalar(select(Order).where(Order.InvoiceNumber == invoice))
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if not settings.razorpay_key_id or not settings.razorpay_key_secret:
        raise HTTPException(status_code=503, detail="Razorpay is not configured")
    payment = db.scalar(select(Payment).where(Payment.OrderId == order.OrderId))
    if not payment:
        raise HTTPException(status_code=404, detail="Payment record not found")
    amount = (
        order.MinimumAdvanceAmount
        if order.AdvancePercentageSnapshot > 0
        else order.OrderTotal
    )
    if payment.RazorpayOrderId:
        return {
            "invoice_number": order.InvoiceNumber,
            "razorpay_order_id": payment.RazorpayOrderId,
            "amount_paise": int(amount * 100),
            "currency": "INR",
            "key_id": settings.razorpay_key_id,
            "prefill": {
                "name": order.CustomerNameSnapshot,
                "email": order.EmailSnapshot,
                "contact": order.PhoneSnapshot,
            },
        }
    client = razorpay.Client(auth=(settings.razorpay_key_id, settings.razorpay_key_secret))
    remote = client.order.create({
        "amount": int(amount * 100),
        "currency": "INR",
        "receipt": order.InvoiceNumber,
        "payment_capture": 1,
    })
    payment.RazorpayOrderId = remote["id"]
    payment.Amount = amount
    payment.UpdatedAt = datetime.now(timezone.utc)
    db.commit()
    return {
        "invoice_number": order.InvoiceNumber,
        "razorpay_order_id": remote["id"],
        "amount_paise": int(amount * 100),
        "currency": "INR",
        "key_id": settings.razorpay_key_id,
        "prefill": {
            "name": order.CustomerNameSnapshot,
            "email": order.EmailSnapshot,
            "contact": order.PhoneSnapshot,
        },
    }


@router.post("/payments/razorpay/verify")
def verify_razorpay(payload: dict, db: Session = Depends(get_db)):
    settings = get_settings()
    if not settings.razorpay_key_secret:
        raise HTTPException(status_code=503, detail="Razorpay is not configured")
    text = f"{payload.get('razorpay_order_id')}|{payload.get('razorpay_payment_id')}"
    expected = hmac.new(
        settings.razorpay_key_secret.encode(),
        text.encode(),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, payload.get("razorpay_signature", "")):
        raise HTTPException(status_code=400, detail="Invalid Razorpay signature")
    order = db.scalar(select(Order).where(Order.InvoiceNumber == payload.get("invoice_number")))
    payment = db.scalar(select(Payment).where(Payment.OrderId == order.OrderId)) if order else None
    if not order or not payment or payment.RazorpayOrderId != payload.get("razorpay_order_id"):
        raise HTTPException(status_code=404, detail="Payment or order not found")
    existing = db.scalar(select(PaymentTransaction).where(PaymentTransaction.ProviderPaymentId == payload.get("razorpay_payment_id")))
    if existing:
        result = _serialize_order(db, order)
        result["verified"] = True
        result["deduplicated"] = True
        return result
    amount = payment.Amount
    order.AmountPaid = amount
    order.RemainingBalance = max(order.OrderTotal - amount, 0)
    order.PaymentStatus = (
        "Paid – Full Amount"
        if order.RemainingBalance == 0
        else "Partially Paid – Advance Received"
    )
    payment.PaymentStatus = order.PaymentStatus
    payment.UpdatedAt = datetime.now(timezone.utc)
    db.add(PaymentTransaction(
        PaymentId=payment.PaymentId,
        ProviderPaymentId=payload["razorpay_payment_id"],
        TransactionType="advance" if order.AdvancePercentageSnapshot > 0 and order.RemainingBalance > 0 else "full",
        Amount=amount,
        Status="captured",
        TransactionReference=payload["razorpay_order_id"],
        CreatedAt=datetime.now(timezone.utc),
    ))
    db.commit()
    db.refresh(order)
    result = _serialize_order(db, order)
    result["verified"] = True
    result["deduplicated"] = False
    return result


@router.post("/payments/razorpay/webhook")
async def razorpay_webhook(
    request: Request,
    x_razorpay_signature: str = Header(default=""),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    body = await request.body()
    expected = hmac.new(
        settings.razorpay_webhook_secret.encode(),
        body,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, x_razorpay_signature):
        raise HTTPException(status_code=400, detail="Invalid webhook signature")
    payload = await request.json()
    event_id = payload.get("event") or payload.get("payload", {}).get("payment", {}).get("entity", {}).get("id")
    event_type = payload.get("event", "unknown")
    if not event_id:
        raise HTTPException(status_code=400, detail="Missing webhook event identifier")
    existing = db.scalar(
        select(PaymentWebhookEvent).where(
            PaymentWebhookEvent.Provider == "razorpay",
            PaymentWebhookEvent.EventId == str(event_id),
        )
    )
    if existing:
        return {"received": True, "deduplicated": True}
    event = PaymentWebhookEvent(
        Provider="razorpay",
        EventId=str(event_id),
        EventType=event_type,
        ProcessingStatus="processed",
        ReceivedAt=datetime.now(timezone.utc),
        ProcessedAt=datetime.now(timezone.utc),
    )
    db.add(event)
    db.commit()
    return {"received": True}
