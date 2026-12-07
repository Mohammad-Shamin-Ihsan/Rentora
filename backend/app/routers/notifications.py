from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.middleware.auth_middleware import get_current_user
from app.models import Notification

router = APIRouter()


@router.get("/")
async def get_my_notifications(
    current_user: dict = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    notifications = (
        db.query(Notification)
        .filter(Notification.user_id == current_user["id"])
        .order_by(Notification.created_at.desc())
        .limit(50)
        .all()
    )

    unread_count = (
        db.query(Notification)
        .filter(Notification.user_id == current_user["id"], Notification.is_read == False)  # noqa: E712
        .count()
    )

    return {
        "data": [
            {
                "id":         n.id,
                "user_id":    n.user_id,
                "title":      n.title,
                "message":    n.message,
                "is_read":    n.is_read,
                "created_at": n.created_at,
            }
            for n in notifications
        ],
        "unread_count": unread_count
    }


@router.patch("/{notification_id}/read")
async def mark_notification_read(
    notification_id: str,
    current_user:     dict = Depends(get_current_user),
    db:                Session = Depends(get_db)
):
    notification = (
        db.query(Notification)
        .filter(Notification.id == notification_id, Notification.user_id == current_user["id"])
        .first()
    )

    if not notification:
        raise HTTPException(status_code=404, detail="Notification not found")

    notification.is_read = True
    db.commit()

    return {"message": "Marked as read"}


@router.patch("/read-all")
async def mark_all_read(
    current_user: dict = Depends(get_current_user),
    db:           Session = Depends(get_db)
):
    (
        db.query(Notification)
        .filter(Notification.user_id == current_user["id"], Notification.is_read == False)  # noqa: E712
        .update({"is_read": True})
    )
    db.commit()
    return {"message": "All notifications marked as read"}
