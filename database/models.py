
from sqlalchemy import (
    Column,
    Integer,
    String,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Text
)

from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from database.connection import Base


# ==========================================
# TABLE 1: REGISTERED WEBSITES
# ==========================================

class Website(Base):

    __tablename__ = "websites"

    id = Column(Integer, primary_key=True, index=True)

    owner_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True
    )

    name = Column(String(100), nullable=False)

    url = Column(String(500), nullable=False, unique=True)

    health_check_path = Column(String(200), default="/health")

    is_active = Column(Boolean, default=True)

    # Owner-controlled automatic recovery preference.
    # False = monitoring and notifications only.
    # True = monitoring and automatic recovery.
    recovery_enabled = Column(
        Boolean,
        default=False,
        nullable=False,
        server_default="0"
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    owner = relationship(
        "User",
        back_populates="websites"
    )

    monitoring_logs = relationship(
        "MonitoringLog",
        back_populates="website",
        cascade="all, delete-orphan"
    )

    incidents = relationship(
        "Incident",
        back_populates="website",
        cascade="all, delete-orphan"
    )


# ==========================================
# TABLE 2: MONITORING HISTORY
# ==========================================

class MonitoringLog(Base):

    __tablename__ = "monitoring_logs"

    id = Column(Integer, primary_key=True, index=True)

    website_id = Column(
        Integer,
        ForeignKey("websites.id"),
        nullable=False
    )

    status = Column(String(20), nullable=False)

    http_status_code = Column(Integer, nullable=True)

    response_time = Column(Float, nullable=True)

    checked_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    error_message = Column(Text, nullable=True)
    job_id = Column(
        String(36),
        nullable=True,
        index=True
    )

    website = relationship(
        "Website",
        back_populates="monitoring_logs"
    )


# ==========================================
# TABLE 3: WEBSITE INCIDENTS
# ==========================================

class Incident(Base):

    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, index=True)

    website_id = Column(
        Integer,
        ForeignKey("websites.id"),
        nullable=False
    )

    title = Column(String(200), nullable=False)

    description = Column(Text, nullable=True)

    status = Column(String(30), default="OPEN")

    detected_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    resolved_at = Column(DateTime(timezone=True), nullable=True)

    recovery_attempted = Column(Boolean, default=False)

    recovery_status = Column(String(50), nullable=True)

    website = relationship(
        "Website",
        back_populates="incidents"
    )


# ==========================================
# TABLE 4: NOTIFICATIONS
# ==========================================

class Notification(Base):

    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)

    website_id = Column(
        Integer,
        ForeignKey("websites.id"),
        nullable=False
    )

    incident_id = Column(
        Integer,
        ForeignKey("incidents.id"),
        nullable=True
    )

    event_type = Column(String(50), nullable=False)

    title = Column(String(200), nullable=False)

    message = Column(Text, nullable=False)

    is_read = Column(Boolean, default=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# ==========================================
# TABLE 5: USERS
# ==========================================

class User(Base):

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)

    username = Column(String(100), unique=True, nullable=False)

    email = Column(String(200), unique=True, nullable=False)

    password_hash = Column(String(255), nullable=True)

    identity_provider = Column(
        String(50),
        default="local",
        nullable=False
    )

    external_id = Column(
        String(200),
        unique=True,
        nullable=True
    )

    # ADMIN or OWNER
    role = Column(String(20), nullable=False, default="OWNER")

    is_active = Column(Boolean, default=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    websites = relationship(
        "Website",
        back_populates="owner"
    )


# ==========================================
# TABLE 6: REMEDIATION POLICIES
# Existing structure preserved for compatibility.
# No Admin approval workflow is being introduced.
# ==========================================

class RemediationPolicy(Base):

    __tablename__ = "remediation_policies"

    id = Column(Integer, primary_key=True, index=True)

    website_id = Column(
        Integer,
        ForeignKey("websites.id"),
        nullable=False
    )

    created_by_admin_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=False
    )

    action_type = Column(String(50), nullable=False)

    is_enabled = Column(Boolean, default=False, nullable=False)

    failure_threshold = Column(Integer, default=3, nullable=False)

    max_attempts = Column(Integer, default=2, nullable=False)

    cooldown_seconds = Column(Integer, default=600, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )


# ==========================================
# TABLE 7: REMEDIATION EXECUTIONS
# ==========================================

class RemediationExecution(Base):

    __tablename__ = "remediation_executions"

    id = Column(Integer, primary_key=True, index=True)

    policy_id = Column(
        Integer,
        ForeignKey("remediation_policies.id"),
        nullable=False
    )

    incident_id = Column(
        Integer,
        ForeignKey("incidents.id"),
        nullable=False
    )

    attempt_number = Column(Integer, nullable=False)

    status = Column(String(30), default="PENDING", nullable=False)

    started_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    completed_at = Column(DateTime(timezone=True), nullable=True)

    result_message = Column(Text, nullable=True)


# ==========================================
# TABLE 8: REMEDIATION AUDIT LOGS
# Existing structure preserved for compatibility.
# ==========================================

class RemediationAuditLog(Base):

    __tablename__ = "remediation_audit_logs"

    id = Column(Integer, primary_key=True, index=True)

    policy_id = Column(
        Integer,
        ForeignKey("remediation_policies.id"),
        nullable=True
    )

    admin_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True
    )

    action = Column(String(100), nullable=False)

    details = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )
