from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_
from sqlalchemy.exc import DataError
from typing import Optional
import uuid
from app.database import get_db
from app.models import Product, Category, Review, Profile, Booking, ProductAvailability

router = APIRouter()


def _product_row_to_dict(product: Product, category_name: str | None) -> dict:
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
        "category_name":            category_name,
    }


def _review_row_to_dict(review: Review, reviewer_name: str | None) -> dict:
    return {
        "id":           review.id,
        "product_id":   review.product_id,
        "customer_id":  review.customer_id,
        "booking_id":   review.booking_id,
        "rating":       review.rating,
        "review_text":  review.review_text,
        "created_at":   review.created_at,
        "updated_at":   review.updated_at,
        "reviewer_name": reviewer_name,
    }


# ─────────────────────────────────────────
# GET /api/products/categories
# ─────────────────────────────────────────
@router.get("/categories")
async def get_categories(db: Session = Depends(get_db)):
    categories = db.query(Category).order_by(Category.name).all()
    return {"data": [{"id": c.id, "name": c.name, "description": c.description} for c in categories]}


# ─────────────────────────────────────────
# GET /api/products/
# Browse + Search + Filter
# ─────────────────────────────────────────
@router.get("/")
async def get_products(
    category_id:  Optional[str]   = None,
    category:     Optional[str]   = None,
    brand:        Optional[str]   = None,
    min_price:    Optional[float] = None,
    max_price:    Optional[float] = None,
    condition:    Optional[str]   = None,
    status:       Optional[str]   = None,
    search:       Optional[str]   = None,
    sort:         Optional[str]   = "newest",
    page:         int             = 1,
    limit:        int             = 12,
    db:           Session         = Depends(get_db)
):
    return search_products(db, category_id, category, brand, min_price, max_price,
                            condition, status, search, sort, page, limit)


def search_products(
    db:           Session,
    category_id:  Optional[str]   = None,
    category:     Optional[str]   = None,
    brand:        Optional[str]   = None,
    min_price:    Optional[float] = None,
    max_price:    Optional[float] = None,
    condition:    Optional[str]   = None,
    status:       Optional[str]   = None,
    search:       Optional[str]   = None,
    sort:         Optional[str]   = "newest",
    page:         int             = 1,
    limit:        int             = 12,
):
    query = db.query(Product, Category.name).outerjoin(Category, Product.category_id == Category.id)

    # Filter by category id
    if category_id:
        query = query.filter(Product.category_id == category_id)

    # Filter by category name
    if category:
        query = query.filter(Category.name.ilike(f"%{category}%"))

    # Filter by brand
    if brand:
        query = query.filter(Product.brand.ilike(f"%{brand}%"))

    # Filter by price range
    if min_price is not None:
        query = query.filter(Product.rental_price_per_day >= min_price)

    if max_price is not None:
        query = query.filter(Product.rental_price_per_day <= max_price)

    # Filter by condition
    if condition:
        query = query.filter(Product.condition == condition)

    # Filter by status (default: show only available)
    if status:
        query = query.filter(Product.status == status)
    else:
        query = query.filter(Product.status == "available")

    # Search by title or brand
    if search:
        search_filter = or_(Product.title.ilike(f"%{search}%"), Product.brand.ilike(f"%{search}%"))
        query = query.filter(search_filter)

        # Log search to demand analytics
        try:
            matched = (
                db.query(Product)
                .outerjoin(Category, Product.category_id == Category.id)
                .filter(search_filter)
                .count()
            )
            from app.models import DemandAnalytics
            db.add(DemandAnalytics(search_term=search, was_available=matched > 0))
            db.commit()
        except Exception:
            db.rollback()

    # Sort
    sort_map = {
        "newest":     Product.created_at.desc(),
        "oldest":     Product.created_at.asc(),
        "price_asc":  Product.rental_price_per_day.asc(),
        "price_desc": Product.rental_price_per_day.desc(),
        "rating":     Product.average_rating.desc(),
    }
    order_by = sort_map.get(sort, Product.created_at.desc())

    total = query.count()
    rows = query.order_by(order_by).offset((page - 1) * limit).limit(limit).all()

    total_pages = (total + limit - 1) // limit

    return {
        "data":        [_product_row_to_dict(product, category_name) for product, category_name in rows],
        "total":       total,
        "page":        page,
        "limit":       limit,
        "total_pages": total_pages
    }


# ─────────────────────────────────────────
# GET /api/products/{product_id}
# Product detail
# ─────────────────────────────────────────
@router.get("/{product_id}")
async def get_product(product_id: str, db: Session = Depends(get_db)):
    product_dict = get_product_details(db, product_id)
    if product_dict is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return product_dict


def get_product_details(db: Session, product_id: str) -> dict | None:
    try:
        row = (
            db.query(Product, Category.name)
            .outerjoin(Category, Product.category_id == Category.id)
            .filter(Product.id == product_id)
            .first()
        )

        if row is None:
            return None
        product, category_name = row

        product_dict = _product_row_to_dict(product, category_name)

        reviews = (
            db.query(Review, Profile.full_name)
            .outerjoin(Profile, Review.customer_id == Profile.id)
            .filter(Review.product_id == product_id)
            .order_by(Review.created_at.desc())
            .all()
        )
    except DataError:
        db.rollback()
        return None

    product_dict["reviews"] = [_review_row_to_dict(review, reviewer_name) for review, reviewer_name in reviews]
    return product_dict


def product_exists(db: Session, product_id: str) -> bool:
    """A cheaper existence-only check for callers that don't need the full
    product + reviews payload (e.g. an availability check)."""
    try:
        exists = db.query(Product.id).filter(Product.id == product_id).first()
    except DataError:
        db.rollback()
        return False
    return exists is not None


def get_products_by_ids(db: Session, product_ids: list[str]) -> list[dict]:
    """Batched version of get_product_details for comparing several items at
    once. Filters out anything that isn't even a syntactically valid UUID in
    Python first, so one bad id can't turn the whole batch into a DataError."""
    valid_ids = []
    for pid in product_ids:
        try:
            uuid.UUID(pid)
            valid_ids.append(pid)
        except (ValueError, AttributeError, TypeError):
            pass

    if not valid_ids:
        return []

    rows = (
        db.query(Product, Category.name)
        .outerjoin(Category, Product.category_id == Category.id)
        .filter(Product.id.in_(valid_ids))
        .all()
    )

    product_dicts = {str(product.id): _product_row_to_dict(product, category_name) for product, category_name in rows}
    for product_dict in product_dicts.values():
        product_dict["reviews"] = []

    if product_dicts:
        review_rows = (
            db.query(Review, Profile.full_name)
            .outerjoin(Profile, Review.customer_id == Profile.id)
            .filter(Review.product_id.in_(list(product_dicts.keys())))
            .order_by(Review.created_at.desc())
            .all()
        )
        for review, reviewer_name in review_rows:
            key = str(review.product_id)
            if key in product_dicts:
                product_dicts[key]["reviews"].append(_review_row_to_dict(review, reviewer_name))

    return list(product_dicts.values())


# ─────────────────────────────────────────
# GET /api/products/{product_id}/availability
# Availability calendar data
# ─────────────────────────────────────────
@router.get("/{product_id}/availability")
async def get_product_availability(
    product_id: str,
    db: Session = Depends(get_db)
):
    data = get_product_availability_data(db, product_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Product not found")
    return data


def get_product_availability_data(db: Session, product_id: str) -> dict | None:
    try:
        # Get blocked dates from bookings
        bookings = (
            db.query(Booking)
            .filter(Booking.product_id == product_id, Booking.status.in_(["confirmed", "active", "pending"]))
            .all()
        )

        # Get maintenance dates
        maintenance = (
            db.query(ProductAvailability)
            .filter(ProductAvailability.product_id == product_id, ProductAvailability.status.in_(["maintenance", "unavailable"]))
            .all()
        )
    except DataError:
        db.rollback()
        return None

    booked_ranges = [
        {
            "start":  str(row.start_date),
            "end":    str(row.end_date),
            "reason": "booked"
        }
        for row in bookings
    ]

    maintenance_ranges = [
        {
            "start":  str(row.start_date),
            "end":    str(row.end_date),
            "reason": "maintenance"
        }
        for row in maintenance
    ]

    return {
        "product_id":   product_id,
        "blocked_dates": booked_ranges + maintenance_ranges
    }


# ─────────────────────────────────────────
# GET /api/products/{product_id}/brands
# Get unique brands for filter
# ─────────────────────────────────────────
@router.get("/meta/brands")
async def get_brands(db: Session = Depends(get_db)):
    rows = (
        db.query(Product.brand)
        .filter(Product.brand.isnot(None), Product.status == "available")
        .distinct()
        .order_by(Product.brand)
        .all()
    )
    return {"data": [row.brand for row in rows]}
