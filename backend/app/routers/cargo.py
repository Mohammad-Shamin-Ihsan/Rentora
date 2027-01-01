import json
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from app.database import get_db
from app.middleware.auth_middleware import require_role
from app.models import CargoShipment, ImportRequest, Profile, Product
from app.utils.notifications import notify

router = APIRouter()

VALID_CARGO_STATUSES = ["purchased", "in_transit", "customs_cleared", "arrived"]


class ShipmentStatusUpdate(BaseModel):
    status:          str
    tracking_notes:  Optional[str] = None


def _shipment_to_dict(shipment: CargoShipment, req: ImportRequest, customer_name=None, customer_email=None) -> dict:
    return {
        "id":                             shipment.id,
        "import_request_id":              shipment.import_request_id,
        "status":                         shipment.status,
        "tracking_notes":                 shipment.tracking_notes,
        "cargo_manager_id":               shipment.cargo_manager_id,
        "created_at":                     shipment.created_at,
        "updated_at":                     shipment.updated_at,
        "product_name":                   req.product_name,
        "product_description":            req.product_description,
        "estimated_budget":               req.estimated_budget,
        "preferred_rental_duration_days": req.preferred_rental_duration_days,
        "customer_name":                  customer_name,
        "customer_email":                 customer_email,
    }


@router.get("/shipments")
async def get_shipments(
    current_user: dict = Depends(require_role("cargo_manager", "admin")),
    db:           Session = Depends(get_db)
):
    rows = (
        db.query(CargoShipment, ImportRequest, Profile.full_name, Profile.email)
        .join(ImportRequest, CargoShipment.import_request_id == ImportRequest.id)
        .join(Profile, ImportRequest.customer_id == Profile.id)
        .order_by(CargoShipment.created_at.desc())
        .all()
    )

    return {"data": [_shipment_to_dict(s, r, name, email) for s, r, name, email in rows]}


@router.patch("/shipments/{shipment_id}")
async def update_shipment_status(
    shipment_id:  str,
    payload:      ShipmentStatusUpdate,
    current_user: dict = Depends(require_role("cargo_manager", "admin")),
    db:           Session = Depends(get_db)
):
    if payload.status not in VALID_CARGO_STATUSES:
        raise HTTPException(status_code=400, detail=f"Status must be one of {VALID_CARGO_STATUSES}")

    row = (
        db.query(CargoShipment, ImportRequest)
        .join(ImportRequest, CargoShipment.import_request_id == ImportRequest.id)
        .filter(CargoShipment.id == shipment_id)
        .with_for_update()  # two simultaneous "arrived" updates must not each add a product
        .first()
    )

    if not row:
        raise HTTPException(status_code=404, detail="Shipment not found")

    shipment, req = row

    if shipment.status == "arrived":
        raise HTTPException(status_code=400, detail="This shipment has already arrived")

    shipment.status = payload.status
    shipment.tracking_notes = payload.tracking_notes
    shipment.cargo_manager_id = current_user["id"]

    status_labels = {
        "purchased":       "Purchased from supplier",
        "in_transit":      "In transit",
        "customs_cleared": "Cleared customs",
        "arrived":         "Arrived at our warehouse",
    }
    notify(
        db, str(req.customer_id), "Shipment update",
        f'"{req.product_name}" — {status_labels[payload.status]}.'
    )

    new_product = None
    if payload.status == "arrived":
        # Item has physically arrived — add it to the bookable rental inventory
        # and close out the import request. Pricing is a simple heuristic off
        # the customer's estimated budget since there's no supplier invoice step.
        rental_price_per_day = round(float(req.estimated_budget) * 0.015, 2)
        security_deposit      = round(float(req.estimated_budget) * 0.5, 2)

        specs = {}
        if req.additional_requirements:
            specs["notes"] = req.additional_requirements

        new_row = Product(
            title=req.product_name,
            description=req.product_description or f"Freshly imported: {req.product_name}.",
            technical_specifications=specs,
            rental_price_per_day=rental_price_per_day,
            security_deposit=security_deposit,
            condition="new",
            status="available",
            images=[],
        )
        db.add(new_row)
        db.flush()
        new_product = {"id": new_row.id, "title": new_row.title}

        req.status = "completed"

        notify(
            db, str(req.customer_id), "Ready to book",
            f'"{req.product_name}" has arrived and is now available to book!'
        )

    db.commit()

    return {
        "message":     f"Shipment status updated to '{payload.status}'",
        "shipment":    _shipment_to_dict(shipment, req),
        "new_product": new_product
    }
