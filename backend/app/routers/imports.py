from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from app.database import get_db
from app.middleware.auth_middleware import get_current_user
from app.models import ImportRequest, CargoShipment

router = APIRouter()


class ImportRequestCreate(BaseModel):
    product_name:                    str
    product_description:             Optional[str] = None
    preferred_rental_duration_days:  int
    estimated_budget:                float
    additional_requirements:         Optional[str] = None


def _request_to_dict(req: ImportRequest, shipment: CargoShipment | None = None) -> dict:
    return {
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
        "shipment_status":                shipment.status if shipment else None,
        "shipment_notes":                 shipment.tracking_notes if shipment else None,
        "shipment_updated_at":            shipment.updated_at if shipment else None,
    }


# ─────────────────────────────────────────
# POST /api/imports/
# Submit an "Import on Demand" request
# ─────────────────────────────────────────
@router.post("/")
async def create_import_request(
    payload:      ImportRequestCreate,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    req = ImportRequest(
        customer_id=current_user["id"],
        product_name=payload.product_name,
        product_description=payload.product_description,
        preferred_rental_duration_days=payload.preferred_rental_duration_days,
        estimated_budget=payload.estimated_budget,
        additional_requirements=payload.additional_requirements,
        status="pending",
    )
    db.add(req)
    db.commit()

    return {
        "message": "Import request submitted successfully",
        "data":    _request_to_dict(req)
    }


# ─────────────────────────────────────────
# GET /api/imports/
# List the current user's own import requests
# ─────────────────────────────────────────
@router.get("/")
async def get_my_import_requests(
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    return {"data": get_import_requests_for_customer(db, current_user["id"])}


def get_import_requests_for_customer(db: Session, customer_id: str) -> list[dict]:
    rows = (
        db.query(ImportRequest, CargoShipment)
        .outerjoin(CargoShipment, CargoShipment.import_request_id == ImportRequest.id)
        .filter(ImportRequest.customer_id == customer_id)
        .order_by(ImportRequest.created_at.desc())
        .all()
    )
    return [_request_to_dict(req, shipment) for req, shipment in rows]


# ─────────────────────────────────────────
# GET /api/imports/{import_id}
# Get a single import request (owner only)
# ─────────────────────────────────────────
@router.get("/{import_id}")
async def get_import_request(
    import_id:    str,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    req = db.get(ImportRequest, import_id)

    if not req:
        raise HTTPException(status_code=404, detail="Import request not found")

    if str(req.customer_id) != str(current_user["id"]):
        raise HTTPException(status_code=403, detail="Access denied")

    return _request_to_dict(req)


@router.post("/{import_id}/cancel")
async def cancel_import_request(
    import_id:    str,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    req = (
        db.query(ImportRequest)
        .filter(ImportRequest.id == import_id, ImportRequest.customer_id == current_user["id"])
        .first()
    )

    if not req:
        raise HTTPException(status_code=404, detail="Import request not found")

    data = _request_to_dict(req)
    db.delete(req)
    db.commit()

    return {
        "message": "Import request cancelled successfully",
        "data":    data
    }


@router.post("/{import_id}/update")
async def update_import_request(
    import_id:    str,
    payload:      ImportRequestCreate,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    req = (
        db.query(ImportRequest)
        .filter(ImportRequest.id == import_id, ImportRequest.customer_id == current_user["id"])
        .first()
    )

    if not req:
        raise HTTPException(status_code=404, detail="Import request not found")

    req.product_name = payload.product_name
    req.product_description = payload.product_description
    req.preferred_rental_duration_days = payload.preferred_rental_duration_days
    req.estimated_budget = payload.estimated_budget
    req.additional_requirements = payload.additional_requirements
    db.commit()

    return {
        "message": "Import request updated successfully",
        "data":    _request_to_dict(req)
    }
