
from sqlalchemy.orm import Session

import os
from datetime import datetime, timezone

import httpx

from database.models import Notification, Website, User

def send_logic_app_email(
    db: Session,
    website_id: int,
    incident_id: int,
    event_type: str,
    message: str
):
    """Send an owner notification through Azure Logic Apps."""

    if event_type not in {
        "WEBSITE_DOWN",
        "WEBSITE_RECOVERED",
        "RECOVERY_FAILED"
    }:
        return

    logic_app_url = os.getenv("SITEGUARD_LOGIC_APP_URL")

    if not logic_app_url:
        print("Logic App URL is not configured.")
        return

    try:
        website = db.query(Website).filter(
            Website.id == website_id
        ).first()

        if not website or not website.owner_id:
            print("Logic App email skipped: website has no owner.")
            return

        owner = db.query(User).filter(
            User.id == website.owner_id
        ).first()

        if not owner or not owner.email:
            print("Logic App email skipped: owner email is missing.")
            return

        status = (
            "UP" if event_type == "WEBSITE_RECOVERED" else "DOWN"
        )

        payload = {
            "event_type": event_type,
            "owner_email": owner.email,
            "website_name": website.name,
            "website_url": website.url,
            "status": status,
            "message": message,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "incident_id": str(incident_id) if incident_id else None
        }

        with httpx.Client(
            timeout=10.0,
            follow_redirects=False,
            trust_env=False
        ) as client:
            response = client.post(
                logic_app_url,
                json=payload
            )
            response.raise_for_status()

        print(
            f"Logic App email event sent: {event_type} "
            f"for website {website_id}"
        )

    except Exception as error:
        print(
            f"Logic App email delivery failed: {type(error).__name__}"
        )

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

    send_logic_app_email(
        db=db,
        website_id=website_id,
        incident_id=incident_id,
        event_type=event_type,
        message=message
    )

    print(f"Notification created: {title}")

    return notification
