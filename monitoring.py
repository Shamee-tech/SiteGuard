import time
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx
from azure.identity import DefaultAzureCredential
from sqlalchemy.orm import Session
from sqlalchemy import update

from database.models import Website, MonitoringLog, Incident
from notifications import create_notification
from security.safe_http import safe_get
from security.url_validation import UnsafeURL


# --------------------------------------------------
# FIXED LOCAL RECOVERY ALLOWLIST
# --------------------------------------------------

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


# --------------------------------------------------
# FIXED AZURE RECOVERY ALLOWLIST
# --------------------------------------------------

AZURE_RECOVERY_ALLOWLIST = {
    "siteguard-test-c-2026-cnhrfebkefchfffd.southindia-01.azurewebsites.net": {
        "name": "Website C",
        "resource_id": (
            "/subscriptions/69bf449a-bd10-415d-9b24-97630cd89a3d"
            "/resourceGroups/SiteGuard-RG"
            "/providers/Microsoft.Web/sites/siteguard-test-c-2026"
        ),
        "health_url": (
            "https://siteguard-test-c-2026-cnhrfebkefchfffd"
            ".southindia-01.azurewebsites.net/health"
        ),
    }
}


# --------------------------------------------------
# LOCAL RECOVERY TARGET VALIDATION
# --------------------------------------------------

def get_allowlisted_service(website_url: str):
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


# --------------------------------------------------
# AZURE RECOVERY TARGET VALIDATION
# --------------------------------------------------

def get_azure_allowlisted_service(website_url: str):
    try:
        parsed = urlsplit(website_url)

        if (
            parsed.scheme != "https"
            or parsed.username
            or parsed.password
            or parsed.port not in (None, 443)
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            return None

        hostname = (parsed.hostname or "").lower()

        return AZURE_RECOVERY_ALLOWLIST.get(hostname)

    except (ValueError, TypeError):
        return None


# --------------------------------------------------
# AZURE APP SERVICE RESTART
# --------------------------------------------------

def restart_azure_app_service(service: dict):
    if service.get("resource_id") not in {
        item["resource_id"]
        for item in AZURE_RECOVERY_ALLOWLIST.values()
    }:
        raise ValueError("Azure recovery target is not allowlisted.")

    credential = DefaultAzureCredential()

    try:
        token = credential.get_token(
            "https://management.azure.com/.default"
        )

        restart_url = (
            "https://management.azure.com"
            f"{service['resource_id']}/restart"
            "?api-version=2024-04-01"
        )

        with httpx.Client(
            timeout=20.0,
            follow_redirects=False,
            trust_env=False
        ) as client:

            response = client.post(
                restart_url,
                headers={
                    "Authorization": f"Bearer {token.token}",
                    "Content-Type": "application/json",
                },
                json={},
            )

        if response.status_code not in (200, 202):
            raise RuntimeError(
                "Azure App Service restart failed with HTTP "
                f"{response.status_code}: {response.text[:300]}"
            )

        return response.status_code

    finally:
        credential.close()


# --------------------------------------------------
# WEBSITE HEALTH URL
# --------------------------------------------------

def get_health_url(website: Website):

    health_path = website.health_check_path or "/health"

    if not health_path.startswith("/") or health_path.startswith("//"):
        health_path = "/health"

    return website.url.rstrip("/") + health_path


# --------------------------------------------------
# SAFE RECOVERY EXECUTION
# --------------------------------------------------

def recover_website(db: Session, incident_id: int):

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

    db.refresh(website)

    if not website.recovery_enabled:
        return {
            "status": "SKIPPED",
            "message": "Automatic recovery is disabled by the Owner."
        }

    # Match only predefined recovery targets.
    local_service = get_allowlisted_service(website.url)
    azure_service = get_azure_allowlisted_service(website.url)

    if not local_service and not azure_service:

        incident.recovery_status = "UNSUPPORTED_TARGET"
        incident.recovery_attempted = True

        create_notification(
            db=db,
            website_id=website.id,
            incident_id=incident.id,
            event_type="RECOVERY_UNAVAILABLE",
            title="Automatic recovery unavailable",
            message=(
                "Recovery was not attempted because this website "
                "does not match an approved local or Azure recovery target."
            )
        )

        db.commit()

        return {
            "status": "UNSUPPORTED_TARGET",
            "message": "Website is not in the recovery allowlist."
        }

    service = local_service or azure_service
    is_azure_service = azure_service is not None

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
        # ------------------------------------------
        # AZURE APP SERVICE RECOVERY
        # ------------------------------------------

        if is_azure_service:

            restart_status = restart_azure_app_service(service)

            print(
                f"Azure restart request accepted for {service['name']}: "
                f"HTTP {restart_status}"
            )

            health_response = None
            last_health_error = "Health endpoint did not respond."

            # Retry health verification for up to 180 seconds.
            for attempt in range(36):

                if attempt > 0:
                    time.sleep(5)

                try:
                    candidate = safe_get(service["health_url"])

                    if candidate.is_success:
                        health_response = candidate
                        break

                    last_health_error = (
                        f"Health endpoint returned HTTP "
                        f"{candidate.status_code}"
                    )

                except (
                    httpx.RequestError,
                    UnsafeURL,
                    ValueError
                ) as error:

                    last_health_error = str(error)

            if health_response is None:
                raise RuntimeError(
                    "Azure restart was accepted, but health verification "
                    "did not succeed within 180 seconds. "
                    f"{last_health_error}"
                )
        # ------------------------------------------
        # LOCAL TEST SERVICE RECOVERY
        # ------------------------------------------

        else:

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

            health_response = safe_get(service["health_url"])

            if not health_response.is_success:
                raise RuntimeError(
                    f"Health verification returned HTTP "
                    f"{health_response.status_code}"
                )

        # ------------------------------------------
        # RECOVERY SUCCESS
        # ------------------------------------------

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
            "message": (
                "Recovery succeeded and health verification passed."
            )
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

def check_registered_websites(db: Session, website_ids=None, job_id=None):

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

        except (
            httpx.RequestError,
            UnsafeURL,
            ValueError
        ) as error:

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
            error_message=error_message,
            job_id=job_id,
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
                and all(
                    item.status == "DOWN"
                    for item in latest_logs
                )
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
