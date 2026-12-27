from sqlalchemy.orm import Session

from app.models.entities import Booking, Notification, NotificationType, User


def create_booking_notification(
    db: Session,
    *,
    user: User,
    booking: Booking,
    event_type: NotificationType,
    title: str,
    message: str,
    class_name: str,
) -> Notification:
    """Persists an in-app notification inside the current DB transaction.

    Note: Email dispatch is intentionally triggered AFTER db.commit() in the
    calling route so emails are never sent for rolled-back database operations.
    """
    notification = Notification(
        user_id=user.id,
        booking_id=booking.id,
        event_type=event_type,
        title=title,
        message=message,
        is_read=False,
    )
    db.add(notification)
    return notification
