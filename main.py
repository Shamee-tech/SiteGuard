
import os
import secrets
from urllib.parse import urlsplit

from fastapi import (
    FastAPI,
    Request,
    Depends,
    Form,
    HTTPException
)
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from starlette.middleware.sessions import SessionMiddleware

from sqlalchemy.orm import Session
from sqlalchemy import desc
from sqlalchemy.exc import IntegrityError

from pwdlib import PasswordHash
from apscheduler.schedulers.background import BackgroundScheduler
from threading import Event, Thread

from queue_worker import (
    enqueue_monitoring_job,
    consume_monitoring_queue
)

from azure_storage import get_azure_storage_clients

from database.connection import engine, SessionLocal, Base
from database.models import (
    User,
    Website,
    Incident,
    MonitoringLog,
    Notification
)

from monitoring import check_registered_websites
from security.url_validation import validate_url, UnsafeURL
from security.settings import IS_PRODUCTION
from microsoft.opentelemetry import use_microsoft_opentelemetry


# --------------------------------------------------
# APPLICATION SETUP
# --------------------------------------------------

Base.metadata.create_all(bind=engine)

app = FastAPI(title="SiteGuard")
# --------------------------------------------------
# APPLICATION INSIGHTS / AZURE MONITOR
# --------------------------------------------------


connection_string = os.getenv(
    "APPLICATIONINSIGHTS_CONNECTION_STRING"
)

if connection_string:
    use_microsoft_opentelemetry(
        enable_azure_monitor=True,
        azure_monitor_connection_string=connection_string
    )
    print("Azure Monitor and Application Insights enabled.")
else:
    print("Application Insights connection string not configured.")
app = FastAPI(title="SiteGuard")
secret_key = os.getenv("SITEGUARD_SECRET_KEY")

if not secret_key:
    if IS_PRODUCTION:
        raise RuntimeError(
            "SITEGUARD_SECRET_KEY must be configured in production."
        )

    secret_key = secrets.token_urlsafe(32)

    print(
        "WARNING: Using a temporary session key. "
        "Set SITEGUARD_SECRET_KEY for a stable local session key."
    )

app.add_middleware(
    SessionMiddleware,
    secret_key=secret_key,
    session_cookie="siteguard_session",
    max_age=3600,
    same_site="lax",
    https_only=IS_PRODUCTION
)

password_hasher = PasswordHash.recommended()

app.mount(
    "/static",
    StaticFiles(directory="static"),
    name="static"
)

templates = Jinja2Templates(directory="templates")


# --------------------------------------------------
# DATABASE
# --------------------------------------------------

def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()


# --------------------------------------------------
# AUTHENTICATION AND PERMISSIONS
# --------------------------------------------------

def get_logged_in_user(request: Request, db: Session):
    user_id = request.session.get("user_id")

    if not user_id:
        return None

    user = db.query(User).filter(
        User.id == user_id,
        User.is_active == True
    ).first()

    if not user:
        request.session.clear()
        return None

    return user


def require_user(
    request: Request,
    db: Session = Depends(get_db)
):
    user = get_logged_in_user(request, db)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Please log in first."
        )

    return user


def require_admin(
    current_user: User = Depends(require_user)
):
    if current_user.role != "ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Admin permission required."
        )

    return current_user


def get_user_websites(db: Session, current_user: User):
    query = db.query(Website).filter(
        Website.is_active == True
    )

    if current_user.role != "ADMIN":
        query = query.filter(
            Website.owner_id == current_user.id
        )

    return query.order_by(Website.id.desc()).all()


def can_access_website(
    website: Website,
    current_user: User
):
    if current_user.role == "ADMIN":
        return True

    return website.owner_id == current_user.id



# --------------------------------------------------
# AUTOMATIC MONITORING SCHEDULER AND QUEUE WORKER
# --------------------------------------------------

scheduler = BackgroundScheduler(
    job_defaults={
        "max_instances": 1,
        "coalesce": True
    }
)

queue_client = None
table_client = None
worker_stop_event = Event()
worker_thread = None


def scheduled_monitoring():
    """Send automatic monitoring jobs to Azure Storage Queue."""

    if queue_client is None:
        print("Azure Queue unavailable. Scheduled job skipped.")
        return

    try:
        job = enqueue_monitoring_job(queue_client)

        print(
            f"Monitoring job queued: {job['job_id']}"
        )

    except Exception as error:
        print(
            f"Scheduled monitoring enqueue error: {error}"
        )


scheduler.add_job(
    scheduled_monitoring,
    "interval",
    seconds=60,
    id="siteguard_monitoring",
    replace_existing=True
)



@app.on_event("startup")
def start_scheduler():
    global queue_client, table_client, worker_thread

    if IS_PRODUCTION:
        try:
            queue_client, table_client = get_azure_storage_clients()

            worker_stop_event.clear()

            worker_thread = Thread(
                target=consume_monitoring_queue,
                args=(queue_client, table_client, worker_stop_event),
                daemon=True
            )

            worker_thread.start()

            print("SiteGuard Azure Queue worker started.")

        except Exception as error:
            queue_client = None
            print(f"Azure Queue worker unavailable: {error}")

    else:
        print("Development mode: Azure Queue worker disabled.")

    if IS_PRODUCTION and not scheduler.running:
        scheduler.start()
        print("SiteGuard monitoring scheduler started.")
    else:
        print("Development mode: monitoring scheduler disabled.")




@app.on_event("shutdown")
def stop_scheduler():
    global worker_thread

    if scheduler.running:
        scheduler.shutdown(wait=False)

    worker_stop_event.set()

    if worker_thread and worker_thread.is_alive():
        worker_thread.join(timeout=10)

    print("SiteGuard background services stopped.")



# --------------------------------------------------
# OWNER SELF-REGISTRATION
# --------------------------------------------------

@app.get("/register")
def register_page(
    request: Request,
    db: Session = Depends(get_db)
):
    current_user = get_logged_in_user(request, db)

    if current_user:
        return RedirectResponse("/", status_code=303)

    return templates.TemplateResponse(
        request,
        "register.html",
        {"error": None}
    )


@app.post("/register")
def register_owner(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    username = username.strip()
    email = email.strip().lower()

    def registration_error(message: str):
        return templates.TemplateResponse(
            request=request,
            name="register.html",
            context={"error": message},
            status_code=400
        )

    if (
        len(username) < 3
        or len(username) > 100
        or not username.replace("_", "").replace("-", "").isalnum()
    ):
        return registration_error(
            "Username must be 3–100 characters and contain only "
            "letters, numbers, underscores or hyphens."
        )

    if (
        len(email) > 200
        or "@" not in email
        or email.startswith("@")
        or email.endswith("@")
        or any(char.isspace() for char in email)
    ):
        return registration_error(
            "Please enter a valid email address."
        )

    if len(password) < 12 or len(password) > 128:
        return registration_error(
            "Password must contain between 12 and 128 characters."
        )

    existing_user = db.query(User).filter(
        (User.username == username)
        | (User.email == email)
    ).first()

    if existing_user:
        return registration_error(
            "That username or email is already registered."
        )

    new_owner = User(
        username=username,
        email=email,
        password_hash=password_hasher.hash(password),
        identity_provider="local",
        role="OWNER",
        is_active=True
    )

    try:
        db.add(new_owner)
        db.commit()

    except IntegrityError:
        db.rollback()

        return registration_error(
            "That username or email is already registered."
        )

    return RedirectResponse(
        "/login?registered=1",
        status_code=303
    )


# --------------------------------------------------
# LOGIN
# --------------------------------------------------

@app.get("/login")
def login_page(
    request: Request,
    db: Session = Depends(get_db)
):
    current_user = get_logged_in_user(request, db)

    if current_user:
        return RedirectResponse("/", status_code=303)

    return templates.TemplateResponse(
        request,
        "login.html",
        {"error": None}
    )


@app.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db)
):
    user = db.query(User).filter(
        User.username == username,
        User.is_active == True
    ).first()

    if (
        not user
        or not user.password_hash
        or not password_hasher.verify(
            password,
            user.password_hash
        )
    ):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "error": "Invalid username or password."
            },
            status_code=401
        )

    request.session.clear()
    request.session["user_id"] = user.id

    return RedirectResponse("/", status_code=303)


# --------------------------------------------------
# LOGOUT
# --------------------------------------------------

@app.post("/logout")
def logout(request: Request):
    request.session.clear()

    return RedirectResponse("/login", status_code=303)


# --------------------------------------------------
# DASHBOARD
# --------------------------------------------------

@app.get("/")
def dashboard(
    request: Request,
    db: Session = Depends(get_db)
):
    current_user = get_logged_in_user(request, db)

    if not current_user:
        return RedirectResponse("/login", status_code=303)

    websites = get_user_websites(db, current_user)

    website_ids = [
        website.id for website in websites
    ]

    if website_ids:

        latest_logs = db.query(MonitoringLog).filter(
            MonitoringLog.website_id.in_(website_ids)
        ).order_by(
            desc(MonitoringLog.id)
        ).limit(20).all()

        open_incidents = db.query(Incident).filter(
            Incident.website_id.in_(website_ids),
            Incident.status == "OPEN"
        ).order_by(
            desc(Incident.detected_at)
        ).all()

        incident_history = db.query(Incident).filter(
            Incident.website_id.in_(website_ids)
        ).order_by(
            desc(Incident.detected_at)
        ).limit(50).all()

        notifications = db.query(Notification).filter(
            Notification.website_id.in_(website_ids)
        ).order_by(
            desc(Notification.created_at)
        ).limit(50).all()

    else:
        latest_logs = []
        open_incidents = []
        incident_history = []
        notifications = []

    unread_count = sum(
        1 for notification in notifications
        if not notification.is_read
    )

    healthy_count = 0
    down_count = 0

    for website in websites:

        latest_status = db.query(MonitoringLog).filter(
            MonitoringLog.website_id == website.id
        ).order_by(
            desc(MonitoringLog.id)
        ).first()

        if latest_status:

            if latest_status.status == "UP":
                healthy_count += 1

            elif latest_status.status == "DOWN":
                down_count += 1

    users = []

    if current_user.role == "ADMIN":
        users = db.query(User).order_by(
            User.username
        ).all()

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "username": current_user.username,
            "role": current_user.role,
            "websites": websites,
            "latest_logs": latest_logs,
            "open_incidents": open_incidents,
            "incident_history": incident_history,
            "notifications": notifications,
            "unread_count": unread_count,
            "total_websites": len(websites),
            "healthy_count": healthy_count,
            "down_count": down_count,
            "open_incidents_count": len(open_incidents),
            "users": users,
            "error": request.query_params.get("error"),
            "success": request.query_params.get("success")
        }
    )


# --------------------------------------------------
# REGISTER WEBSITE
# --------------------------------------------------

@app.post("/websites")
def register_website(
    name: str = Form(...),
    url: str = Form(...),
    health_check_path: str = Form("/health"),
    recovery_enabled: str = Form("false"),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    name = name.strip()
    url = url.strip()
    health_check_path = health_check_path.strip()

    if recovery_enabled not in ("true", "false"):
        return RedirectResponse(
            "/?error=Invalid+recovery+preference.",
            status_code=303
        )

    recovery_enabled_value = recovery_enabled == "true"

    if not name or not url:
        return RedirectResponse(
            "/?error=Website+name+and+URL+are+required.",
            status_code=303
        )

    if not health_check_path:
        health_check_path = "/health"

    if (
        not health_check_path.startswith("/")
        or health_check_path.startswith("//")
        or "://" in health_check_path
        or "\\" in health_check_path
        or "?" in health_check_path
        or "#" in health_check_path
        or any(
            ord(char) < 32 or ord(char) == 127
            for char in health_check_path
        )
    ):
        return RedirectResponse(
            "/?error=Invalid+health+check+path.",
            status_code=303
        )

    try:
        url = validate_url(url)
    except UnsafeURL:
        return RedirectResponse(
            "/?error=This+URL+is+not+allowed+for+security+reasons.",
            status_code=303
        )

    parsed_url = urlsplit(url)

    if (
        parsed_url.scheme.lower() not in ("http", "https")
        or not parsed_url.hostname
        or parsed_url.username is not None
        or parsed_url.password is not None
        or parsed_url.query
        or parsed_url.fragment
    ):
        return RedirectResponse(
            "/?error=Please+enter+a+valid+website+URL.",
            status_code=303
        )

    scheme = parsed_url.scheme.lower()
    hostname = parsed_url.hostname.rstrip(".").lower()
    port = parsed_url.port

    if hostname == "localhost":
        hostname = "127.0.0.1"

    if (
        (scheme == "http" and port == 80)
        or (scheme == "https" and port == 443)
    ):
        port = None

    normalized_url = f"{scheme}://{hostname}"

    if port is not None:
        normalized_url += f":{port}"

    existing_websites = db.query(Website).all()

    for existing in existing_websites:
        existing_parsed = urlsplit(existing.url)

        existing_scheme = existing_parsed.scheme.lower()
        existing_host = (
            existing_parsed.hostname.rstrip(".").lower()
            if existing_parsed.hostname else ""
        )
        existing_port = existing_parsed.port

        if existing_host == "localhost":
            existing_host = "127.0.0.1"

        if (
            (existing_scheme == "http" and existing_port == 80)
            or (existing_scheme == "https" and existing_port == 443)
        ):
            existing_port = None

        existing_normalized = (
            f"{existing_scheme}://{existing_host}"
        )

        if existing_port is not None:
            existing_normalized += f":{existing_port}"

        if normalized_url == existing_normalized:
            if existing.owner_id == current_user.id:
                return RedirectResponse(
                    "/?error=You+have+already+registered+this+website.",
                    status_code=303
                )

            return RedirectResponse(
                "/?error=This+website+is+already+registered.",
                status_code=303
            )

    url = url.rstrip("/")

    website = Website(
        name=name,
        url=url,
        health_check_path=health_check_path,
        owner_id=current_user.id,
        is_active=True,
        recovery_enabled=recovery_enabled_value
    )

    try:
        db.add(website)
        db.commit()

    except IntegrityError:
        db.rollback()
        return RedirectResponse(
            "/?error=This+website+is+already+registered.",
            status_code=303
        )

    return RedirectResponse(
        "/?success=Website+registered+successfully.",
        status_code=303
    )


# --------------------------------------------------
# OWNER: UPDATE WEBSITE RECOVERY PREFERENCE
# --------------------------------------------------

@app.post("/websites/{website_id}/recovery-preference")
def update_recovery_preference(
    website_id: int,
    recovery_enabled: str = Form(...),
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    if current_user.role != "OWNER":
        raise HTTPException(
            status_code=403,
            detail="Only the website Owner can change this preference."
        )

    if recovery_enabled not in ("true", "false"):
        raise HTTPException(
            status_code=400,
            detail="Invalid recovery preference."
        )

    website = db.query(Website).filter(
        Website.id == website_id,
        Website.owner_id == current_user.id,
        Website.is_active== True
    ).first()

    if not website:
        raise HTTPException(
            status_code=404,
            detail="Website not found."
        )

    website.recovery_enabled = (
        recovery_enabled == "true"
    )

    db.commit()

    return RedirectResponse(
        "/?success=Recovery+preference+updated.",
        status_code=303
    )

# --------------------------------------------------
# OWNER / ADMIN: REMOVE WEBSITE FROM ACTIVE MONITORING
# --------------------------------------------------

@app.post("/websites/{website_id}/delete")
def delete_website(
    website_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    website = db.query(Website).filter(
        Website.id == website_id,
        Website.is_active == True
    ).first()

    if not website:
        raise HTTPException(
            status_code=404,
            detail="Active website not found."
        )

    if not can_access_website(website, current_user):
        raise HTTPException(
            status_code=403,
            detail="You cannot remove this website."
        )

    # Soft delete: preserve monitoring logs and incident history.
    website.is_active = False
    db.commit()

    return RedirectResponse(
        "/?success=Website+removed+from+active+monitoring.",
        status_code=303
    )


# --------------------------------------------------
# OWNER / ADMIN: CLOSE AN INCIDENT
# --------------------------------------------------

@app.post("/incidents/{incident_id}/close")
def close_incident(
    incident_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    incident = db.query(Incident).filter(
        Incident.id == incident_id,
        Incident.status == "OPEN"
    ).first()

    if not incident:
        raise HTTPException(
            status_code=404,
            detail="Open incident not found."
        )

    website = db.query(Website).filter(
        Website.id == incident.website_id
    ).first()

    if not website:
        raise HTTPException(
            status_code=404,
            detail="Associated website not found."
        )

    if not can_access_website(website, current_user):
        raise HTTPException(
            status_code=403,
            detail="You cannot close this incident."
        )

    # Manual closure is not the same as successful recovery.
    incident.status = "CLOSED"
    db.commit()

    return RedirectResponse(
        "/?success=Incident+closed+successfully.",
        status_code=303
    )


# --------------------------------------------------
# ADMIN: ASSIGN WEBSITE OWNER
# --------------------------------------------------

@app.post("/admin/websites/{website_id}/assign-owner")
def assign_website_owner(
    website_id: int,
    owner_id: int = Form(...),
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    website = db.query(Website).filter(
        Website.id == website_id,
        Website.is_active == True
    ).first()

    if not website:
        raise HTTPException(
            status_code=404,
            detail="Active website not found."
        )

    new_owner = db.query(User).filter(
        User.id == owner_id,
        User.is_active == True
    ).first()

    if not new_owner:
        raise HTTPException(
            status_code=404,
            detail="Active owner account not found."
        )

    if new_owner.role != "OWNER":
        raise HTTPException(
            status_code=400,
            detail="The selected account must have the OWNER role."
        )

    website.owner_id = new_owner.id
    db.commit()

    return RedirectResponse(
        "/?success=Website+owner+updated+successfully.",
        status_code=303
    )


# --------------------------------------------------
# MANUAL MONITORING - ADMIN ONLY
# --------------------------------------------------

@app.post("/monitor-now")
def monitor_now(
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db)
):
    websites = get_user_websites(db, current_user)

    website_ids = [
        website.id for website in websites
    ]

    if not website_ids:
        return RedirectResponse(
            "/?error=There+are+no+websites+to+monitor.",
            status_code=303
        )

    try:
        check_registered_websites(
            db,
            website_ids=website_ids
        )

    except Exception:
        db.rollback()
        raise

    return RedirectResponse(
        "/?success=Website+monitoring+completed.",
        status_code=303
    )


# --------------------------------------------------
# MANUAL INCIDENT RECOVERY
# --------------------------------------------------

@app.post("/recover/{incident_id}")
def recover_incident(
    incident_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    raise HTTPException(
        status_code=403,
        detail=(
            "Manual recovery is unavailable. "
            "Automatic recovery is controlled by the website Owner's preference."
        )
    )


# --------------------------------------------------
# MARK NOTIFICATION AS READ
# --------------------------------------------------

@app.post("/notifications/{notification_id}/read")
def mark_notification_read(
    notification_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    notification = db.query(Notification).filter(
        Notification.id == notification_id
    ).first()

    if not notification:
        raise HTTPException(
            status_code=404,
            detail="Notification not found."
        )

    website = db.query(Website).filter(
        Website.id == notification.website_id
    ).first()

    if not website or not can_access_website(
        website,
        current_user
    ):
        raise HTTPException(
            status_code=403,
            detail="You cannot access this notification."
        )

    notification.is_read = True
    db.commit()

    return RedirectResponse("/", status_code=303)

@app.post("/notifications/{notification_id}/delete")
def delete_notification(
    notification_id: int,
    current_user: User = Depends(require_user),
    db: Session = Depends(get_db)
):
    notification = db.query(Notification).filter(
        Notification.id == notification_id
    ).first()

    if not notification:
        raise HTTPException(
            status_code=404,
            detail="Notification not found."
        )

    website = db.query(Website).filter(
        Website.id == notification.website_id
    ).first()

    if not website or not can_access_website(
        website,
        current_user
    ):
        raise HTTPException(
            status_code=403,
            detail="You cannot access this notification."
        )

    db.delete(notification)
    db.commit()

    return RedirectResponse("/", status_code=303)



# --------------------------------------------------
# HEALTH CHECK ENDPOINT
# --------------------------------------------------

@app.get("/health")
def application_health():
    return {
        "application": "SiteGuard",
        "status": "UP"
    }
