from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import text, func
from pydantic import BaseModel
from app.database import get_db
from app.middleware.auth_middleware import require_role
from app.models import Booking, ImportRequest, Profile, CargoShipment, DemandAnalytics, Product, ReturnInspection
from app.utils.notifications import notify_waitlist, notify

router = APIRouter()

VALID_PRODUCT_STATUSES = {"available", "booked", "maintenance", "unavailable"}
VALID_IMPORT_DECISIONS = {"approved", "rejected", "more_info_needed"}


class ProductStatusUpdate(BaseModel):
    status: str


class ImportDecision(BaseModel):
    status:      str
    admin_notes: str | None = None

@router.get("/dashboard")
async def get_dashboard(
    current_user: dict = Depends(require_role("admin")),
    db: Session = Depends(get_db)
):
    active_rentals = db.query(Booking).filter(Booking.status == "active").count()
    pending_imports = db.query(ImportRequest).filter(ImportRequest.status == "pending").count()

    return {
        "total_active_rentals": active_rentals,
        "pending_imports": pending_imports
    }

@router.get("/import-requests")
async def get_all_import_requests(
    current_user: dict = Depends(require_role("admin")),
    db: Session = Depends(get_db)
):
    rows = (
        db.query(ImportRequest, Profile.full_name, Profile.email)
        .outerjoin(Profile, ImportRequest.customer_id == Profile.id)
        .order_by(ImportRequest.created_at.desc())
        .all()
    )
    results = []
    for req, customer_name, customer_email in rows:
        results.append({
            "id":                             req.id,
            "customer_id":                    req.customer_id,
            "product_name":                   req.product_name,
            "product_description":            req.product_description,
            "preferred_rental_duration_days": req.preferred_rental_duration_days,
            "estimated_budget":               req.estimated_budget,
            "additional_requirements":        req.additional_requirements,
            "status":                         req.status,
            "admin_notes":                    req.admin_notes,
            "created_at":                     req.created_at,
            "customer_name":                  customer_name,
            "customer_email":                 customer_email,
        })
    return {"data": results}


@router.patch("/import-requests/{request_id}")
async def decide_import_request(
    request_id:   str,
    payload:      ImportDecision,
    current_user: dict = Depends(require_role("admin")),
    db:           Session = Depends(get_db)
):
    if payload.status not in VALID_IMPORT_DECISIONS:
        raise HTTPException(status_code=400, detail=f"Status must be one of {sorted(VALID_IMPORT_DECISIONS)}")

    # Row lock: two simultaneous approvals must not each create a shipment.
    req = db.get(ImportRequest, request_id, with_for_update=True)

    if not req:
        raise HTTPException(status_code=404, detail="Import request not found")

    if req.status not in ("pending", "more_info_needed"):
        raise HTTPException(status_code=400, detail=f"This request has already been decided. It is '{req.status}'.")

    product_name = req.product_name
    customer_id  = req.customer_id

    req.status = payload.status
    req.admin_notes = payload.admin_notes

    # Approval kicks off cargo tracking for this request
    if payload.status == "approved":
        db.add(CargoShipment(import_request_id=request_id, status="purchased"))

    status_messages = {
        "approved":         f'Your import request for "{product_name}" was approved! We\'re now sourcing it.',
        "rejected":         f'Your import request for "{product_name}" was declined.',
        "more_info_needed": f'We need more information about your import request for "{product_name}".',
    }
    notify(db, str(customer_id), "Import request update", status_messages[payload.status])

    db.commit()

    return {
        "message": f"Import request {payload.status}",
        "request": {
            "id":                             req.id,
            "customer_id":                    req.customer_id,
            "product_name":                   req.product_name,
            "product_description":            req.product_description,
            "preferred_rental_duration_days": req.preferred_rental_duration_days,
            "estimated_budget":               req.estimated_budget,
            "additional_requirements":        req.additional_requirements,
            "status":                         req.status,
            "admin_notes":                    req.admin_notes,
            "created_at":                     req.created_at,
        }
    }


@router.get("/demand-analytics")
async def get_demand_analytics(
    current_user: dict = Depends(require_role("admin")),
    db:           Session = Depends(get_db)
):
    # Frequently searched-for terms, prioritizing ones that came up
    # empty (unavailable locally) - the strongest signal for what to import next.
    rows = (
        db.query(
            DemandAnalytics.search_term,
            func.count().label("search_count"),
            func.count().filter(DemandAnalytics.was_available == False).label("unavailable_count"),  # noqa: E712
            func.max(DemandAnalytics.searched_at).label("last_searched_at"),
        )
        .group_by(DemandAnalytics.search_term)
        .order_by(text("unavailable_count DESC"), text("search_count DESC"))
        .limit(25)
        .all()
    )

    return {"data": [
        {
            "search_term":       r.search_term,
            "search_count":      r.search_count,
            "unavailable_count": r.unavailable_count,
            "last_searched_at":  r.last_searched_at,
        }
        for r in rows
    ]}


@router.get("/bookings")
async def list_all_bookings(
    current_user: dict = Depends(require_role("admin")),
    db:           Session = Depends(get_db)
):
    # Full rental history for the admin dashboard: every booking, who it's
    # for, what was rented, and (via the LEFT JOIN) whether/how it was
    # returned. ri is None means "not returned yet".
    rows = (
        db.query(Booking, Product, Profile, ReturnInspection)
        .join(Product, Booking.product_id == Product.id)
        .join(Profile, Booking.customer_id == Profile.id)
        .outerjoin(ReturnInspection, ReturnInspection.booking_id == Booking.id)
        .order_by(Booking.created_at.desc())
        .all()
    )

    results = []
    for booking, product, customer, ri in rows:
        results.append({
            "id":                    booking.id,
            "start_date":            booking.start_date,
            "end_date":              booking.end_date,
            "total_rental_fee":      booking.total_rental_fee,
            "tax":                   booking.tax,
            "security_deposit":      booking.security_deposit,
            "total_amount":          booking.total_amount,
            "status":                booking.status,
            "created_at":            booking.created_at,
            "product_id":            product.id,
            "product_title":         product.title,
            "product_images":        product.images,
            "customer_id":           customer.id,
            "customer_name":         customer.full_name,
            "customer_email":        customer.email,
            "return_id":             ri.id if ri else None,
            "return_date":           ri.return_date if ri else None,
            "condition_on_return":    ri.condition_on_return if ri else None,
            "needs_maintenance":      ri.needs_maintenance if ri else None,
            "damage_description":     ri.damage_description if ri else None,
            "damage_penalty_amount":  ri.damage_penalty_amount if ri else None,
            "late_fee_amount":        ri.late_fee_amount if ri else None,
        })

    return {"data": results}


@router.patch("/bookings/{booking_id}/status")
async def confirm_booking(
    booking_id:   str,
    current_user: dict = Depends(require_role("admin")),
    db:           Session = Depends(get_db)
):
    # The only transition exposed here is "Confirm Booking": moving a
    # newly-placed booking from 'confirmed' to 'active', i.e. the admin
    # is acknowledging the rental has started / item has gone out.
    booking = db.get(Booking, booking_id)

    if not booking:
        raise HTTPException(status_code=404, detail="Booking not found")

    if booking.status != "confirmed":
        raise HTTPException(
            status_code=400,
            detail=f"Only bookings with status 'confirmed' can be started. This booking is '{booking.status}'."
        )

    booking.status = "active"
    db.commit()

    return {
        "message": "Booking confirmed and marked active",
        "booking": {"id": booking.id, "status": booking.status}
    }


##Task 2
# NOTE: left as raw SQL, unconverted, on purpose -- this references a
# `product_inventory` table that does not exist anywhere in the schema
# (see sql/schema.sql / db_init.py / app/models.py). It was already
# broken pre-existing code before this ORM migration; converting it
# would mean inventing a new table/model that was never part of this
# task's scope, so its (non-)behavior is left exactly as it was.

    @router.patch("/products/update-product-inventory-status/{product_id}")
    async def update_product_inventory_status(
        product_id:   str,
        payload:      ProductStatusUpdate,
        current_user: dict = Depends(require_role("admin")),
        db:           Session = Depends(get_db)
    ):
        if payload.status not in VALID_PRODUCT_STATUSES:
            raise HTTPException(status_code=400, detail=f"Status must be one of {sorted(VALID_PRODUCT_STATUSES)}")

        result = db.execute(
            text("""
                UPDATE public.product_inventory SET status = :status WHERE id = :id
                RETURNING id, product_id, status
            """),
            {"status": payload.status, "id": product_id}
        ).fetchone()

        if not result:
            raise HTTPException(status_code=404, detail="Product inventory item not found")

        notified_count = 0
        if payload.status == "available":
            notified_count = notify_waitlist(db, product_id)

        db.commit()

        return {
            "message":  f"Product inventory status updated to '{payload.status}'",
            "product":  dict(result._mapping),
            "notified": notified_count
        }
