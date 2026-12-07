from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.database import get_db
from app.middleware.auth_middleware import get_current_user
from app.models import Wishlist, Product

router = APIRouter()


class WishlistAdd(BaseModel):
    product_id: str


@router.get("/")
async def get_my_wishlist(
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    rows = (
        db.query(Wishlist, Product)
        .join(Product, Wishlist.product_id == Product.id)
        .filter(Wishlist.customer_id == current_user["id"])
        .order_by(Wishlist.created_at.desc())
        .all()
    )

    results = []
    for wishlist_entry, product in rows:
        item = {
            "wishlist_id":              wishlist_entry.id,
            "added_at":                 wishlist_entry.created_at,
            "id":                       product.id,
            "seller_id":                product.seller_id,
            "title":                    product.title,
            "brand":                    product.brand,
            "description":              product.description,
            "category_id":              product.category_id,
            "rental_price_per_day":     product.rental_price_per_day,
            "security_deposit":         product.security_deposit,
            "condition":                product.condition,
            "status":                   product.status,
            "average_rating":           product.average_rating,
            "review_count":             product.review_count,
            "images":                   product.images,
            "technical_specifications": product.technical_specifications,
            "created_at":               product.created_at,
        }
        results.append(item)

    return {"data": results}


@router.post("/")
async def add_to_wishlist(
    payload:      WishlistAdd,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    product = db.get(Product, payload.product_id)
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    existing = (
        db.query(Wishlist.id)
        .filter(Wishlist.customer_id == current_user["id"], Wishlist.product_id == payload.product_id)
        .first()
    )
    if existing:
        return {"message": "Already in wishlist", "already_added": True}

    db.add(Wishlist(customer_id=current_user["id"], product_id=payload.product_id))
    db.commit()

    return {"message": "Added to wishlist", "already_added": False}


@router.delete("/{product_id}")
async def remove_from_wishlist(
    product_id:   str,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    entry = (
        db.query(Wishlist)
        .filter(Wishlist.customer_id == current_user["id"], Wishlist.product_id == product_id)
        .first()
    )

    if not entry:
        raise HTTPException(status_code=404, detail="Not in wishlist")

    db.delete(entry)
    db.commit()

    return {"message": "Removed from wishlist"}
