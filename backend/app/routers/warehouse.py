from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from app.database import get_db
from app.middleware.auth_middleware import require_role
from app.models import Booking, Product, Profile, ReturnInspection, Payment
from app.utils.notifications import notify, notify_waitlist

router = APIRouter()

VALID_CONDITIONS = {"new", "excellent", "good", "fair", "damaged"}


class ReturnInspectionCreate(BaseModel):
    booking_id:            str
    condition_on_return:   str
    needs_maintenance:     bool = False
    damage_description:    Optional[str] = None
    damage_penalty_amount: float = 0.0


@router.get("/returns")
async def get_pending_returns(
    current_user: dict = Depends(require_role("warehouse_staff", "admin")),
    db:           Session = Depends(get_db)
):
    rows = (
        db.query(Booking, Product.title, Product.images, Profile.full_name, Profile.email)
        .join(Product, Booking.product_id == Product.id)
        .join(Profile, Booking.customer_id == Profile.id)
        .filter(
            Booking.status.in_(["confirmed", "active", "late"]),
            ~Booking.id.in_(db.query(ReturnInspection.booking_id)),
        )
        .order_by(Booking.end_date.asc())
        .all()
    )

    results = []
    for booking, title, images, customer_name, customer_email in rows:
        results.append({
            "id":                booking.id,
            "product_id":        booking.product_id,
            "customer_id":       booking.customer_id,
            "start_date":        booking.start_date,
            "end_date":          booking.end_date,
            "total_rental_fee":  booking.total_rental_fee,
            "tax":               booking.tax,
            "security_deposit":  booking.security_deposit,
            "total_amount":      booking.total_amount,
            "status":            booking.status,
            "created_at":        booking.created_at,
            "product_title":     title,
            "images":            images,
            "customer_name":     customer_name,
            "customer_email":    customer_email,
        })
    return {"data": results}


@router.get("/history")
async def get_inspection_history(
    current_user: dict = Depends(require_role("warehouse_staff", "admin")),
    db:           Session = Depends(get_db)
):
    rows = (
        db.query(ReturnInspection, Booking.product_id, Product.title, Profile.full_name)
        .join(Booking, ReturnInspection.booking_id == Booking.id)
        .join(Product, Booking.product_id == Product.id)
        .join(Profile, Booking.customer_id == Profile.id)
        .order_by(ReturnInspection.created_at.desc())
        .limit(50)
        .all()
    )

    results = []
    for ri, product_id, product_title, customer_name in rows:
        results.append({
            "id":                     ri.id,
            "booking_id":             ri.booking_id,
            "warehouse_staff_id":     ri.warehouse_staff_id,
            "return_date":            ri.return_date,
            "condition_on_return":    ri.condition_on_return,
            "needs_maintenance":      ri.needs_maintenance,
            "damage_description":     ri.damage_description,
            "damage_penalty_amount":  ri.damage_penalty_amount,
            "late_fee_amount":        ri.late_fee_amount,
            "created_at":             ri.created_at,
            "product_id":             product_id,
            "product_title":          product_title,
            "customer_name":          customer_name,
        })
    return {"data": results}


@router.post("/returns")
async def log_return_inspection(
    payload:      ReturnInspectionCreate,
    current_user: dict = Depends(require_role("warehouse_staff", "admin")),
    db:           Session = Depends(get_db)
):
    if payload.condition_on_return not in VALID_CONDITIONS:
        raise HTTPException(status_code=400, detail=f"Condition must be one of {sorted(VALID_CONDITIONS)}")

    if payload.damage_penalty_amount < 0:
        raise HTTPException(status_code=400, detail="Damage penalty cannot be negative")

    row = (
        db.query(Booking, Product.rental_price_per_day, Product.title)
        .join(Product, Booking.product_id == Product.id)
        .filter(Booking.id == payload.booking_id)
        .first()
    )

    if not row:
        raise HTTPException(status_code=404, detail="Booking not found")

    booking, rental_price_per_day, product_title = row

    if booking.status not in ("confirmed", "active", "late"):
        raise HTTPException(status_code=400, detail="This booking has already been returned or was cancelled")

    already_inspected = db.query(ReturnInspection.id).filter(ReturnInspection.booking_id == payload.booking_id).first()
    if already_inspected:
        raise HTTPException(status_code=400, detail="This booking has already been inspected")

    # Late fee: a predefined daily rate (the product's own daily rental
    # price) charged for every day past the agreed return date.
    today = date.today()
    late_days = max(0, (today - booking.end_date).days)
    late_fee_amount = round(float(rental_price_per_day) * late_days, 2)

    if payload.damage_penalty_amount > float(booking.security_deposit):
        raise HTTPException(status_code=400, detail="Damage penalty cannot exceed the security deposit")

    db.add(ReturnInspection(
        booking_id=payload.booking_id,
        warehouse_staff_id=current_user["id"],
        return_date=today,
        condition_on_return=payload.condition_on_return,
        needs_maintenance=payload.needs_maintenance,
        damage_description=payload.damage_description,
        damage_penalty_amount=payload.damage_penalty_amount,
        late_fee_amount=late_fee_amount,
    ))

    booking.status = "completed"

    # Security deposit settlement: refund what's left after penalties/late fees
    total_deductions = payload.damage_penalty_amount + late_fee_amount
    refund_amount     = max(0.0, float(booking.security_deposit) - total_deductions)

    (
        db.query(Payment)
        .filter(Payment.booking_id == payload.booking_id, Payment.type == "security_deposit")
        .update({"status": "refunded"})
    )
    if refund_amount > 0:
        db.add(Payment(
            booking_id=payload.booking_id, amount=refund_amount, type="refund",
            status="completed", transaction_reference=f"MOCK-REFUND-{payload.booking_id}",
        ))
    if late_fee_amount > 0:
        db.add(Payment(
            booking_id=payload.booking_id, amount=late_fee_amount, type="late_fee",
            status="completed", transaction_reference=f"MOCK-LATEFEE-{payload.booking_id}",
        ))
    if payload.damage_penalty_amount > 0:
        db.add(Payment(
            booking_id=payload.booking_id, amount=payload.damage_penalty_amount, type="damage_penalty",
            status="completed", transaction_reference=f"MOCK-PENALTY-{payload.booking_id}",
        ))

    # Inventory status update: back to available (and notify anyone waiting),
    # or into maintenance if it needs repairs.
    new_status = "maintenance" if payload.needs_maintenance else "available"
    product = db.get(Product, booking.product_id)
    product.status = new_status

    notified_count = 0
    if new_status == "available":
        notified_count = notify_waitlist(db, str(booking.product_id))

    message_parts = [f'"{product_title}" return processed.']
    if late_fee_amount > 0:
        message_parts.append(f"Late fee charged: ৳{late_fee_amount:.2f} ({late_days} day(s) late).")
    if payload.damage_penalty_amount > 0:
        message_parts.append(f"Damage penalty charged: ৳{payload.damage_penalty_amount:.2f}.")
    message_parts.append(f"Deposit refunded: ৳{refund_amount:.2f}.")
    notify(db, str(booking.customer_id), "Return processed", " ".join(message_parts))

    db.commit()

    return {
        "message":         "Return inspection recorded",
        "late_fee_amount": late_fee_amount,
        "refund_amount":   refund_amount,
        "product_status":  new_status,
        "waitlist_notified": notified_count
    }
