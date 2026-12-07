from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.database import get_db
from app.middleware.auth_middleware import get_current_user
from app.models import WaitingListEntry, Product

router = APIRouter()


class WaitlistJoin(BaseModel):
    product_id: str


def _entry_to_dict(entry: WaitingListEntry, product_title=None, images=None, product_status=None) -> dict:
    return {
        "id":             entry.id,
        "product_id":     entry.product_id,
        "customer_id":    entry.customer_id,
        "status":         entry.status,
        "joined_at":      entry.joined_at,
        "product_title":  product_title,
        "images":         images,
        "product_status": product_status,
    }


@router.post("/")
async def join_waitlist(
    payload:      WaitlistJoin,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    product = db.get(Product, payload.product_id)

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    if product.status == "available":
        raise HTTPException(
            status_code=400,
            detail="This product is already available — no need to join the waitlist"
        )

    existing = (
        db.query(WaitingListEntry.id)
        .filter(
            WaitingListEntry.product_id == payload.product_id,
            WaitingListEntry.customer_id == current_user["id"],
            WaitingListEntry.status == "waiting",
        )
        .first()
    )

    if existing:
        raise HTTPException(status_code=400, detail="You're already on the waitlist for this product")

    entry = WaitingListEntry(product_id=payload.product_id, customer_id=current_user["id"], status="waiting")
    db.add(entry)
    db.commit()

    return {
        "message": f'Added to the waitlist for "{product.title}"',
        "entry":   _entry_to_dict(entry)
    }


@router.get("/")
async def get_my_waitlist(
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    rows = (
        db.query(WaitingListEntry, Product.title, Product.images, Product.status)
        .join(Product, WaitingListEntry.product_id == Product.id)
        .filter(WaitingListEntry.customer_id == current_user["id"])
        .order_by(WaitingListEntry.joined_at.desc())
        .all()
    )

    return {"data": [_entry_to_dict(entry, title, images, status) for entry, title, images, status in rows]}


@router.delete("/{entry_id}")
async def leave_waitlist(
    entry_id:     str,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    entry = (
        db.query(WaitingListEntry)
        .filter(WaitingListEntry.id == entry_id, WaitingListEntry.customer_id == current_user["id"])
        .first()
    )

    if not entry:
        raise HTTPException(status_code=404, detail="Waitlist entry not found")

    db.delete(entry)
    db.commit()

    return {"message": "Removed from waitlist"}
