"""Operator-only platform records: school details, databases and monitoring.

These tables are additive: nothing here holds a connection string, a password,
a student name, a mark or a phone number belonging to a parent.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


def _now() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


class DatabaseRegistry(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)
    region: str = ""
    purpose: str = "primary"  # primary | parent_reads
    status: str = "active"  # active | standby | retired
    # The NAME of the environment variable that holds the connection string.
    secret_name: str
    created_at: str = Field(default_factory=_now)


class SchoolProfile(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True, unique=True)
    registration_number: str = ""
    ownership: str = ""  # government | private | ""
    district: str = ""
    address: str = ""
    phone: str = ""
    email: str = ""
    head_teacher: str = ""
    billing_contact: str = ""
    billing_phone: str = ""
    notes: str = ""
    onboarded_by: str = ""
    onboarded_at: str = Field(default_factory=_now)
    database_id: Optional[int] = Field(default=None, foreign_key="databaseregistry.id")


class SchoolActivity(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True, unique=True)
    admin_first_seen_at: Optional[str] = None
    staff_last_seen_at: Optional[str] = None


class DeviceSyncStatus(SQLModel, table=True):
    """Offline writes a teacher's device last said it had not yet sent."""
    __table_args__ = (UniqueConstraint("school_id", "teacher_id", name="uq_device_sync_teacher"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    teacher_id: int
    pending: int = 0
    updated_at: str = Field(default_factory=_now)


class SystemEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    at: str = Field(default_factory=_now, index=True)
    level: str = "error"  # error | alert
    source: str = "api"
    school_id: Optional[int] = Field(default=None, index=True)
    path: str = ""
    status_code: Optional[int] = None
    reference: str = Field(default="", index=True)
    message: str = ""


class RequestStat(SQLModel, table=True):
    """Hourly totals per route."""
    __table_args__ = (UniqueConstraint("hour", "route", name="uq_requeststat_hour_route"),)
    id: Optional[int] = Field(default=None, primary_key=True)
    hour: str = Field(index=True)  # YYYY-MM-DDTHH (UTC)
    route: str
    count: int = 0
    errors: int = 0
    total_ms: float = 0
    max_ms: float = 0
    queries: int = 0


class Heartbeat(SQLModel, table=True):
    name: str = Field(primary_key=True)
    last_run_at: str = Field(default_factory=_now)
    ok: bool = True
    detail: str = ""


class SchoolDatabase(SQLModel, table=True):
    """The database holding one school's records. The string is encrypted."""
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True, unique=True)
    name: str = Field(index=True, unique=True)
    encrypted_url: str
    identity: str = ""  # host:port/database, without credentials
    created_at: str = Field(default_factory=_now)
