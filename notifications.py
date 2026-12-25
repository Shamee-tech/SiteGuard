
from sqlalchemy.orm import Session

from database.models import Notification


def create_notification(
    db: Session,
    website_id: int,
    incident_id: int,
    event_type: str,
    title: str,
    message: str
):
    """
    Create one notification per incident and event type.

    Prevents duplicate notifications when the same event
    is triggered repeatedly for the same incident.
    """

    # Check whether this incident already has this event.
    existing_notification = db.query(Notification).filter(
        Notification.incident_id == incident_id,
        Notification.event_type == event_type
    ).first()

    if existing_notification:
        print(
            f"Duplicate notification prevented: "
            f"{event_type} for incident {incident_id}"
        )
        return existing_notification

    notification = Notification(
        website_id=website_id,
        incident_id=incident_id,
        event_type=event_type,
        title=title,
        message=message,
        is_read=False
    )

    db.add(notification)
    db.flush()

    print(f"Notification created: {title}")

    return notification
