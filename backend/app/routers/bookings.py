import io
from datetime import date
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.database import get_db
from app.middleware.auth_middleware import get_current_user
from app.models import Booking, Product, Payment, Profile, ProductAvailability
from app.utils.invoice import build_invoice_pdf
from app.utils.notifications import notify

router = APIRouter()

TAX_RATE = 0.05  # 5%, matches the frontend cost summary


class BookingCreate(BaseModel):
    product_id: str
    start_date: date
    end_date:   date


def _booking_to_dict(booking: Booking, product_title: str | None = None, images: list[str] | None = None) -> dict:
    return {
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
        "product_title":     product_title,
        "images":            images,
    }


@router.get("/")
async def get_my_bookings(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    rows = (
        db.query(Booking, Product.title, Product.images)
        .outerjoin(Product, Booking.product_id == Product.id)
        .filter(Booking.customer_id == current_user["id"])
        .order_by(Booking.created_at.desc())
        .all()
    )
    return {"data": [_booking_to_dict(b, title, images) for b, title, images in rows]}


# ─────────────────────────────────────────
# POST /api/bookings/
# Book a product for a date range.
# Prevents overlapping bookings and computes
# the rental fee / tax / deposit / total server-side.
# ─────────────────────────────────────────
@router.post("/")
async def create_booking(
    payload:      BookingCreate,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    if payload.start_date > payload.end_date:
        raise HTTPException(
            status_code=400,
            detail="Start date must be before or equal to the end date"
        )

    if payload.start_date < date.today():
        raise HTTPException(
            status_code=400,
            detail="Start date cannot be in the past"
        )

    # Fetch product (server is the source of truth for pricing)
    product = db.get(Product, payload.product_id)

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    if product.status != "available":
        raise HTTPException(
            status_code=400,
            detail="This product is not available for booking"
        )

    # Prevent double-booking: reject if any active booking overlaps the range
    overlapping_booking = (
        db.query(Booking.id)
        .filter(
            Booking.product_id == payload.product_id,
            Booking.status.in_(["confirmed", "active", "pending"]),
            Booking.start_date <= payload.end_date,
            Booking.end_date >= payload.start_date,
        )
        .first()
    )

    if overlapping_booking:
        raise HTTPException(
            status_code=409,
            detail="Selected dates are no longer available for this product"
        )

    # Reject if the range overlaps a maintenance/unavailable window
    overlapping_maintenance = (
        db.query(ProductAvailability.id)
        .filter(
            ProductAvailability.product_id == payload.product_id,
            ProductAvailability.status.in_(["maintenance", "unavailable"]),
            ProductAvailability.start_date <= payload.end_date,
            ProductAvailability.end_date >= payload.start_date,
        )
        .first()
    )

    if overlapping_maintenance:
        raise HTTPException(
            status_code=409,
            detail="This product is unavailable for part of the selected dates"
        )

    # Rental cost calculation (inclusive of both start and end day)
    rental_days      = (payload.end_date - payload.start_date).days + 1
    rental_fee       = round(float(product.rental_price_per_day) * rental_days, 2)
    tax_amount       = round(rental_fee * TAX_RATE, 2)
    security_deposit = float(product.security_deposit)
    total_amount     = round(rental_fee + tax_amount + security_deposit, 2)

    booking = Booking(
        product_id=payload.product_id,
        customer_id=current_user["id"],
        start_date=payload.start_date,
        end_date=payload.end_date,
        total_rental_fee=rental_fee,
        tax=tax_amount,
        security_deposit=security_deposit,
        total_amount=total_amount,
        status="confirmed",
    )
    db.add(booking)
    db.flush()  # assigns booking.id without ending the transaction

    # Mock payment: rental fee + tax settle immediately, deposit sits in escrow
    # until the product is returned and inspected (see warehouse.py for the refund).
    db.add(Payment(
        booking_id=booking.id,
        amount=rental_fee + tax_amount,
        type="rental_fee",
        status="completed",
        transaction_reference=f"MOCK-RENT-{booking.id}",
    ))
    db.add(Payment(
        booking_id=booking.id,
        amount=security_deposit,
        type="security_deposit",
        status="escrow",
        transaction_reference=f"MOCK-DEPOSIT-{booking.id}",
    ))

    notify(
        db, str(current_user["id"]), "Booking confirmed",
        f'"{product.title}" is booked for {payload.start_date} to {payload.end_date}. '
        f'Total charged: ৳{total_amount:.2f} (includes a ৳{security_deposit:.2f} refundable deposit).'
    )

    db.commit()

    return {
        "message": "Booking confirmed successfully",
        "booking": _booking_to_dict(booking)
    }


# ─────────────────────────────────────────
# GET /api/bookings/{booking_id}/invoice
# Downloadable PDF invoice (owner only)
# ─────────────────────────────────────────
@router.get("/{booking_id}/invoice")
async def get_invoice(
    booking_id:   str,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    row = (
        db.query(Booking, Product.title, Product.brand, Profile.full_name, Profile.email)
        .join(Product, Booking.product_id == Product.id)
        .join(Profile, Booking.customer_id == Profile.id)
        .filter(Booking.id == booking_id)
        .first()
    )

    if not row:
        raise HTTPException(status_code=404, detail="Booking not found")

    booking, product_title, brand, customer_name, customer_email = row

    if str(booking.customer_id) != str(current_user["id"]):
        raise HTTPException(status_code=403, detail="Access denied")

    booking_dict = _booking_to_dict(booking)
    booking_dict["product_title"]  = product_title
    booking_dict["brand"]          = brand
    booking_dict["customer_name"]  = customer_name
    booking_dict["customer_email"] = customer_email

    pdf_bytes = build_invoice_pdf(booking_dict)

    return StreamingResponse(
        io.BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=rentora-invoice-{booking_id[:8]}.pdf"
        }
    )
