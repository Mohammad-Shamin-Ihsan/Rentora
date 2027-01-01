from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import Optional
from app.database import get_db
from app.middleware.auth_middleware import get_current_user, require_role, profile_to_dict
from app.models import Booking, Product, Category, Profile
from app.utils.notifications import notify_waitlist

router = APIRouter()

VALID_CONDITIONS      = {"new", "excellent", "good", "fair", "damaged"}
VALID_SELLER_STATUSES = {"available", "maintenance"}


class ProductCreate(BaseModel):
    title:                    str
    brand:                    Optional[str] = None
    description:              Optional[str] = None
    category_id:              str
    rental_price_per_day:     float
    security_deposit:         float
    condition:                str = "good"
    images:                   list[str] = []
    technical_specifications: dict = {}


class ProductStatusUpdate(BaseModel):
    status: str


def _product_to_dict(product: Product) -> dict:
    return {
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


@router.post("/become")
async def become_seller(
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    if current_user["role"] == "seller":
        current_user.pop("password_hash", None)
        return {"message": "You're already a seller.", "user": current_user}

    if current_user["role"] != "customer":
        raise HTTPException(
            status_code=400,
            detail="Only customer accounts can become a seller."
        )

    profile = db.get(Profile, current_user["id"])
    profile.role = "seller"
    db.commit()

    user = profile_to_dict(profile)
    user.pop("password_hash", None)

    return {
        "message": "You're now a seller! You can start listing products.",
        "user":    user
    }


@router.get("/products")
async def list_my_products(
    current_user: dict = Depends(require_role("seller")),
    db:           Session = Depends(get_db)
):
    rows = (
        db.query(Product, Category.name)
        .outerjoin(Category, Product.category_id == Category.id)
        .filter(Product.seller_id == current_user["id"])
        .order_by(Product.created_at.desc())
        .all()
    )
    results = []
    for product, category_name in rows:
        d = _product_to_dict(product)
        d["category_name"] = category_name
        results.append(d)
    return {"data": results}


@router.post("/products")
async def create_product(
    payload:      ProductCreate,
    current_user: dict = Depends(require_role("seller")),
    db:           Session = Depends(get_db)
):
    if payload.condition not in VALID_CONDITIONS:
        raise HTTPException(status_code=400, detail=f"Condition must be one of {sorted(VALID_CONDITIONS)}")

    if payload.rental_price_per_day <= 0 or payload.security_deposit < 0:
        raise HTTPException(status_code=400, detail="Price must be positive and deposit cannot be negative")

    category = db.get(Category, payload.category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    product = Product(
        seller_id=current_user["id"],
        title=payload.title,
        brand=payload.brand,
        description=payload.description or "",
        category_id=payload.category_id,
        rental_price_per_day=payload.rental_price_per_day,
        security_deposit=payload.security_deposit,
        condition=payload.condition,
        status="available",
        images=payload.images,
        technical_specifications=payload.technical_specifications,
    )
    db.add(product)
    db.commit()

    return {
        "message": "Product listed successfully",
        "product": _product_to_dict(product)
    }


@router.patch("/products/{product_id}")
async def update_product(
    product_id:   str,
    payload:      ProductCreate,
    current_user: dict = Depends(require_role("seller")),
    db:           Session = Depends(get_db)
):
    if payload.condition not in VALID_CONDITIONS:
        raise HTTPException(status_code=400, detail=f"Condition must be one of {sorted(VALID_CONDITIONS)}")

    if payload.rental_price_per_day <= 0 or payload.security_deposit < 0:
        raise HTTPException(status_code=400, detail="Price must be positive and deposit cannot be negative")

    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.seller_id == current_user["id"])
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    category = db.get(Category, payload.category_id)
    if not category:
        raise HTTPException(status_code=404, detail="Category not found")

    product.title = payload.title
    product.brand = payload.brand
    product.description = payload.description or ""
    product.category_id = payload.category_id
    product.rental_price_per_day = payload.rental_price_per_day
    product.security_deposit = payload.security_deposit
    product.condition = payload.condition
    product.images = payload.images
    product.technical_specifications = payload.technical_specifications
    db.commit()

    return {
        "message": "Product updated successfully",
        "product": _product_to_dict(product)
    }


@router.delete("/products/{product_id}")
async def delete_product(
    product_id:   str,
    current_user: dict = Depends(require_role("seller")),
    db:           Session = Depends(get_db)
):
    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.seller_id == current_user["id"])
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # The bookings FK is ON DELETE CASCADE, so the database won't stop this for us.
    if db.query(Booking.id).filter(Booking.product_id == product_id).first():
        raise HTTPException(
            status_code=400,
            detail="This product can't be deleted because it has booking history. Set it to maintenance instead."
        )

    db.delete(product)
    db.commit()

    return {"message": "Product deleted successfully"}


@router.patch("/products/{product_id}/status")
async def update_my_product_status(
    product_id:   str,
    payload:      ProductStatusUpdate,
    current_user: dict = Depends(require_role("seller")),
    db:           Session = Depends(get_db)
):
    if payload.status not in VALID_SELLER_STATUSES:
        raise HTTPException(status_code=400, detail=f"Status must be one of {sorted(VALID_SELLER_STATUSES)}")

    product = (
        db.query(Product)
        .filter(Product.id == product_id, Product.seller_id == current_user["id"])
        .first()
    )
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    if product.status == "booked":
        raise HTTPException(
            status_code=400,
            detail="This product is currently rented out and its status can't be changed until it's returned."
        )

    product.status = payload.status
    db.flush()

    notified_count = 0
    if payload.status == "available":
        notified_count = notify_waitlist(db, product_id)

    db.commit()

    return {
        "message":  f"Product status updated to '{payload.status}'",
        "product":  {"id": product.id, "title": product.title, "status": product.status},
        "notified": notified_count
    }
