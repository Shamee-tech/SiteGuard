
import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from sqlalchemy.orm import Session
from sqlalchemy import update

from database.models import Website, MonitoringLog, Incident
from notifications import create_notification
from security.safe_http import safe_get
from security.url_validation import UnsafeURL


# --------------------------------------------------
# FIXED LOCAL RECOVERY ALLOWLIST
# --------------------------------------------------
# Only these exact local test services can be restored.
# Website A is intentionally excluded because it has
# no restore endpoint.
#
# The Owner's registered URL is NEVER used to construct
# a recovery POST destination.

RECOVERY_ALLOWLIST = {
    ("127.0.0.1", 8002): {
        "name": "Website B",
        "restore_url": "http://127.0.0.1:8002/restore",
        "health_url": "http://127.0.0.1:8002/health",
    },
    ("localhost", 8002): {
        "name": "Website B",
        "restore_url": "http://127.0.0.1:8002/restore",
        "health_url": "http://127.0.0.1:8002/health",
    },
    ("127.0.0.1", 8003): {
        "name": "Website C",
        "restore_url": "http://127.0.0.1:8003/restore",
        "health_url": "http://127.0.0.1:8003/health",
    },
    ("localhost", 8003): {
        "name": "Website C",
        "restore_url": "http://127.0.0.1:8003/restore",
        "health_url": "http://127.0.0.1:8003/health",
    },
}


def get_allowlisted_service(website_url: str):
    """
    Match a registered website against an exact,
    predefined local test-service origin.

    No arbitrary host, port, path, or URL is accepted.
    """

    try:
        parsed = urlsplit(website_url)

        if parsed.scheme != "http":
            return None

        if parsed.username or parsed.password:
            return None

        if parsed.path not in ("", "/"):
            return None

        if parsed.query or parsed.fragment:
            return None

        hostname = (parsed.hostname or "").lower()
        port = parsed.port

        return RECOVERY_ALLOWLIST.get((hostname, port))

    except (ValueError, TypeError):
        return None


def get_health_url(website: Website):
    """
    Construct the monitoring health URL.
    The safe_get function validates the destination.
    """

    health_path = website.health_check_path or "/health"

    if not health_path.startswith("/") or health_path.startswith("//"):
        health_path = "/health"

    return website.url.rstrip("/") + health_path


# --------------------------------------------------
# SAFE RECOVERY EXECUTION
# --------------------------------------------------

def recover_website(db: Session, incident_id: int):
    """
    Attempt recovery only when:
    1. The incident is still open.
    2. The latest saved Owner preference enables recovery.
    3. The website matches the fixed local allowlist.
    4. No recovery attempt has already been made.

    Recovery is attempted once per incident.
    """

    incident = db.query(Incident).filter(
        Incident.id == incident_id,
        Incident.status == "OPEN"
    ).first()

    if not incident:
        return {
            "status": "SKIPPED",
            "message": "Incident is no longer open."
        }

    website = db.query(Website).filter(
        Website.id == incident.website_id,
        Website.is_active == True
    ).first()

    if not website:
        return {
            "status": "SKIPPED",
            "message": "Website is unavailable or inactive."
        }

    # Always read the latest saved Owner preference.
    db.refresh(website)

    if not website.recovery_enabled:
        return {
            "status": "SKIPPED",
            "message": "Automatic recovery is disabled by the Owner."
        }

    # Never derive a restore target from an arbitrary URL.
    service = get_allowlisted_service(website.url)

    if not service:
        incident.recovery_status = "UNSUPPORTED_TARGET"
        create_notification(
            db=db,
            website_id=website.id,
            incident_id=incident.id,
            event_type="RECOVERY_UNAVAILABLE",
            title="Automatic recovery unavailable",
            message=(
                "Recovery was not attempted because this website "
                "is not an approved local test service with a "
                "predefined recovery endpoint."
            )
        )
        db.commit()

        return {
            "status": "UNSUPPORTED_TARGET",
            "message": "Website is not in the recovery allowlist."
        }

    # Atomically claim the one permitted attempt.
    claim = db.execute(
        update(Incident)
        .where(
            Incident.id == incident_id,
            Incident.status == "OPEN",
            Incident.recovery_attempted == False
        )
        .values(
            recovery_attempted=True,
            recovery_status="IN_PROGRESS"
        )
    )

    if claim.rowcount != 1:
        db.rollback()
        return {
            "status": "SKIPPED",
            "message": "Recovery was already attempted or claimed."
        }

    # Save the attempt before making the network request.
    db.commit()

    try:
        # Recheck the Owner preference immediately before execution.
        current_website = db.query(Website).filter(
            Website.id == website.id
        ).first()

        if not current_website or not current_website.recovery_enabled:
            incident = db.query(Incident).filter(
                Incident.id == incident_id
            ).first()

            if incident:
                incident.recovery_status = "CANCELLED_OWNER_DISABLED"
                db.commit()

            return {
                "status": "SKIPPED",
                "message": "Owner disabled recovery before execution."
            }

        # Only the fixed allowlisted endpoint is called.
        # Redirects are not followed.
        with httpx.Client(
            timeout=5.0,
            follow_redirects=False,
            trust_env=False
        ) as client:

            restore_response = client.post(
                service["restore_url"]
            )

        if not restore_response.is_success:
            raise RuntimeError(
                f"Restore endpoint returned HTTP "
                f"{restore_response.status_code}"
            )

        # Verify using the fixed allowlisted health endpoint.
        health_response = safe_get(service["health_url"])

        if not health_response.is_success:
            raise RuntimeError(
                f"Health verification returned HTTP "
                f"{health_response.status_code}"
            )

        # Recovery verified successfully.
        incident = db.query(Incident).filter(
            Incident.id == incident_id
        ).first()

        if incident:
            incident.status = "RESOLVED"
            incident.resolved_at = datetime.now(timezone.utc)
            incident.recovery_status = "SUCCESS"

            recovery_log = MonitoringLog(
                website_id=website.id,
                status="UP",
                http_status_code=health_response.status_code,
                response_time=None,
                error_message=(
                    "Automatic recovery succeeded and "
                    "health verification passed."
                )
            )

            db.add(recovery_log)

            create_notification(
                db=db,
                website_id=website.id,
                incident_id=incident.id,
                event_type="WEBSITE_RECOVERED",
                title="Website recovered automatically",
                message=(
                    f"{service['name']} was restored successfully. "
                    "Health verification passed."
                )
            )

        db.commit()

        return {
            "status": "SUCCESS",
            "message": "Recovery succeeded and health verification passed."
        }

    except Exception as error:
        db.rollback()

        incident = db.query(Incident).filter(
            Incident.id == incident_id
        ).first()

        if incident:
            incident.recovery_status = "FAILED"

            create_notification(
                db=db,
                website_id=website.id,
                incident_id=incident.id,
                event_type="RECOVERY_FAILED",
                title="Automatic recovery failed",
                message=(
                    "The automatic recovery attempt failed. "
                    f"Reason: {str(error)[:300]}"
                )
            )

        db.commit()

        return {
            "status": "FAILED",
            "message": str(error)
        }


# --------------------------------------------------
# MAIN WEBSITE MONITORING FUNCTION
# --------------------------------------------------

def check_registered_websites(db: Session, website_ids=None):

    query = db.query(Website).filter(
        Website.is_active == True
    )

    if website_ids is not None:
        if not website_ids:
            return []

        query = query.filter(
            Website.id.in_(website_ids)
        )

    websites = query.all()

    results = []

    for website in websites:

        health_url = get_health_url(website)

        response_time = None
        http_status_code = None
        error_message = None

        # ------------------------------------------
        # CHECK WEBSITE HEALTH
        # ------------------------------------------

        try:
            start_time = time.perf_counter()

            response = safe_get(health_url)

            end_time = time.perf_counter()

            response_time = (end_time - start_time) * 1000
            http_status_code = response.status_code

            if response.is_success:
                status = "UP"
            else:
                status = "DOWN"
                error_message = f"HTTP {response.status_code}"

        except (httpx.RequestError, UnsafeURL, ValueError) as error:
            status = "DOWN"
            error_message = str(error)

        # ------------------------------------------
        # SAVE MONITORING LOG
        # ------------------------------------------

        log = MonitoringLog(
            website_id=website.id,
            status=status,
            http_status_code=http_status_code,
            response_time=response_time,
            error_message=error_message
        )

        db.add(log)
        db.flush()

        # ------------------------------------------
        # FIND EXISTING OPEN INCIDENT
        # ------------------------------------------

        existing_incident = db.query(Incident).filter(
            Incident.website_id == website.id,
            Incident.status == "OPEN"
        ).first()

        # ------------------------------------------
        # WEBSITE IS HEALTHY
        # ------------------------------------------

        if status == "UP":

            if existing_incident:

                existing_incident.status = "RESOLVED"
                existing_incident.resolved_at = datetime.now(
                    timezone.utc
                )

                if existing_incident.recovery_status == "SUCCESS":
                    recovery_message = (
                        "Website health is confirmed after "
                        "successful automatic recovery."
                    )

                elif existing_incident.recovery_attempted:
                    recovery_message = (
                        "Website is healthy again after a "
                        "recovery attempt."
                    )

                else:
                    recovery_message = (
                        "Website returned to a healthy state "
                        "without automatic recovery."
                    )

                create_notification(
                    db=db,
                    website_id=website.id,
                    incident_id=existing_incident.id,
                    event_type="WEBSITE_RECOVERED",
                    title="Website is healthy",
                    message=recovery_message
                )

        # ------------------------------------------
        # WEBSITE IS DOWN
        # ------------------------------------------

        else:

            latest_logs = db.query(MonitoringLog).filter(
                MonitoringLog.website_id == website.id
            ).order_by(
                MonitoringLog.id.desc()
            ).limit(3).all()

            consecutive_failures = (
                len(latest_logs) == 3
                and all(item.status == "DOWN" for item in latest_logs)
            )

            if consecutive_failures and not existing_incident:

                new_incident = Incident(
                    website_id=website.id,
                    title=f"{website.name} is DOWN",
                    description=(
                        "Website failed three consecutive "
                        "health checks."
                    ),
                    status="OPEN",
                    recovery_attempted=False,
                    recovery_status="PENDING"
                )

                db.add(new_incident)
                db.flush()

                existing_incident = new_incident

                create_notification(
                    db=db,
                    website_id=website.id,
                    incident_id=new_incident.id,
                    event_type="WEBSITE_DOWN",
                    title="Website is down",
                    message=(
                        f"{website.name} failed three consecutive "
                        "health checks. Last error: "
                        f"{error_message or 'Unknown error'}"
                    )
                )

            # --------------------------------------
            # OWNER-CONTROLLED AUTOMATIC RECOVERY
            # --------------------------------------

            if existing_incident:

                # Read the latest saved preference.
                db.refresh(website)

                if website.recovery_enabled:
                    if not existing_incident.recovery_attempted:
                        recovery_result = recover_website(
                            db,
                            existing_incident.id
                        )

                        print(
                            f"Recovery result for {website.name}: "
                            f"{recovery_result}"
                        )

                # If disabled, monitoring and notifications
                # continue, but no recovery request is made.

        results.append({
            "website_id": website.id,
            "website_name": website.name,
            "status": status,
            "http_status_code": http_status_code,
            "response_time": response_time,
            "error_message": error_message,
            "recovery_enabled": bool(website.recovery_enabled)
        })

    db.commit()

    return results
