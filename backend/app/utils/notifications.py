from sqlalchemy.orm import Session
from app.models import Notification, Product, WaitingListEntry


def notify(db: Session, user_id: str, title: str, message: str) -> None:
    """
    Create an in-app notification. This is the "mock" stand-in for the
    real Gmail/SMS integration mentioned in the spec: no email/SMS is
    actually sent, but the event is recorded so it can be shown in the
    notifications inbox.
    """
    db.add(Notification(user_id=user_id, title=title, message=message))


def notify_waitlist(db: Session, product_id: str) -> int:
    """
    Notify everyone still 'waiting' on this product, in the order they
    joined, and mark them 'notified'. Returns how many were notified.
    Caller is responsible for db.commit().
    """
    product = db.get(Product, product_id)

    if not product:
        return 0

    waiters = (
        db.query(WaitingListEntry)
        .filter(WaitingListEntry.product_id == product_id, WaitingListEntry.status == "waiting")
        .order_by(WaitingListEntry.joined_at.asc())
        .all()
    )

    for waiter in waiters:
        notify(
            db,
            str(waiter.customer_id),
            "Item now available",
            f'"{product.title}" is available again — book it before someone else does!'
        )
        waiter.status = "notified"

    return len(waiters)
