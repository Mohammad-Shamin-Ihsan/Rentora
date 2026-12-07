from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func
from pydantic import BaseModel
from typing import Optional
from app.database import get_db
from app.middleware.auth_middleware import get_current_user
from app.models import Review, Booking, Product, Profile

router = APIRouter()


class ReviewCreate(BaseModel):
    product_id: str
    booking_id: str
    rating:     int
    review_text: Optional[str] = None


def _review_to_dict(review: Review) -> dict:
    return {
        "id":           review.id,
        "product_id":   review.product_id,
        "customer_id":  review.customer_id,
        "booking_id":   review.booking_id,
        "rating":       review.rating,
        "review_text":  review.review_text,
        "created_at":   review.created_at,
        "updated_at":   review.updated_at,
    }


@router.post("/")
async def create_review(
    payload:      ReviewCreate,
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    # Validate rating
    if payload.rating < 1 or payload.rating > 5:
        raise HTTPException(
            status_code=400,
            detail="Rating must be between 1 and 5"
        )

    # Get booking and confirm it belongs to the caller
    booking = db.get(Booking, payload.booking_id)

    if not booking:
        raise HTTPException(
            status_code=404,
            detail="Booking not found"
        )

    if str(booking.customer_id) != str(current_user["id"]):
        raise HTTPException(
            status_code=403,
            detail="You can only review your own rentals"
        )

    if booking.status != "completed":
        raise HTTPException(
            status_code=400,
            detail="You can only review completed rentals"
        )

    # Check if review already exists
    existing = db.query(Review.id).filter(Review.booking_id == payload.booking_id).first()

    if existing:
        raise HTTPException(
            status_code=400,
            detail="You have already reviewed this rental"
        )

    # Insert review
    review = Review(
        product_id=payload.product_id,
        customer_id=booking.customer_id,
        booking_id=payload.booking_id,
        rating=payload.rating,
        review_text=payload.review_text,
    )
    db.add(review)
    db.commit()

    # Update average rating on product
    avg_rating = (
        db.query(func.round(func.avg(Review.rating), 2))
        .filter(Review.product_id == payload.product_id)
        .scalar()
    )
    product = db.get(Product, payload.product_id)
    if product:
        product.average_rating = avg_rating
    db.commit()

    return {
        "message": "Review submitted successfully",
        "review":  _review_to_dict(review)
    }


@router.get("/{product_id}")
async def get_product_reviews(
    product_id: str,
    db: Session = Depends(get_db)
):
    rows = (
        db.query(Review, Profile.full_name)
        .outerjoin(Profile, Review.customer_id == Profile.id)
        .filter(Review.product_id == product_id)
        .order_by(Review.created_at.desc())
        .all()
    )

    results = []
    for review, reviewer_name in rows:
        review_dict = _review_to_dict(review)
        review_dict["reviewer_name"] = reviewer_name
        results.append(review_dict)

    return {"data": results}
