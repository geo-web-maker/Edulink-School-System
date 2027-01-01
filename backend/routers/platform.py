"""Operator-only school details, database registry and diagnostics."""
import re
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlmodel import Session, select

from ..auth import require_role, require_superadmin, scoped_school_id
from ..database import get_session
from ..models import DatabaseRegistry, DeviceSyncStatus, School, SchoolProfile, SystemEvent
from ..services import metrics, monitoring

router = APIRouter(prefix="/api/superadmin", tags=["platform"])
teacher_router = APIRouter(prefix="/api/teacher", tags=["device status"])

SECRET_NAME = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")


def primary_database(db: Session) -> DatabaseRegistry:
    row = db.exec(select(DatabaseRegistry).where(DatabaseRegistry.purpose == "primary",
                                                 DatabaseRegistry.status == "active")
                  .order_by(DatabaseRegistry.id)).first()
    if not row:  # development databases are created without the migration's row
        row = DatabaseRegistry(name="Main database", purpose="primary", secret_name="DATABASE_URL")
        db.add(row)
        db.flush()
    return row


class SchoolDetails(BaseModel):
    registration_number: str = Field(default="", max_length=60)
    ownership: str = Field(default="", pattern="^(|government|private)$")
    district: str = Field(min_length=1, max_length=80)
    address: str = Field(default="", max_length=200)
    phone: str = Field(default="", max_length=30)
    email: str = Field(default="", max_length=120)
    head_teacher: str = Field(default="", max_length=120)
    billing_contact: str = Field(default="", max_length=120)
    billing_phone: str = Field(default="", max_length=30)
    notes: str = Field(default="", max_length=2000)
    database_id: int | None = None

    @field_validator("district")
    @classmethod
    def district_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("District is required")
        return value.strip()


@router.get("/schools/{school_id}/details")
def get_details(school_id: int, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    if not db.get(School, school_id):
        raise HTTPException(status_code=404, detail="School not found")
    profile = db.exec(select(SchoolProfile).where(SchoolProfile.school_id == school_id)).first()
    return {"details": profile.model_dump() if profile else None}


@router.put("/schools/{school_id}/details")
def put_details(school_id: int, data: SchoolDetails, payload=Depends(require_superadmin),
                db: Session = Depends(get_session)):
    if not db.get(School, school_id):
        raise HTTPException(status_code=404, detail="School not found")
    profile = db.exec(select(SchoolProfile).where(SchoolProfile.school_id == school_id)).first()
    profile = profile or SchoolProfile(school_id=school_id)
    values = data.model_dump()
    database_id = values.pop("database_id")
    if database_id is None:
        database_id = profile.database_id or primary_database(db).id
    target = db.get(DatabaseRegistry, database_id)
    if not target or target.purpose != "primary" or target.status == "retired":
        raise HTTPException(status_code=400, detail="Choose an active main database")
    for key, value in values.items():
        setattr(profile, key, value.strip())
    profile.database_id = database_id
    db.add(profile)
    db.commit()
    db.refresh(profile)
    return {"details": profile.model_dump()}


class DatabaseIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    region: str = Field(default="", max_length=60)
    purpose: str = Field(default="primary", pattern="^(primary|parent_reads)$")
    status: str = Field(default="standby", pattern="^(active|standby|retired)$")
    secret_name: str

    @field_validator("secret_name")
    @classmethod
    def only_a_name(cls, value: str) -> str:
        if not SECRET_NAME.match(value):
            raise ValueError("Enter the name of an environment variable such as DATABASE_URL, "
                             "never the connection string")
        return value


@router.get("/databases")
def list_databases(payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    primary = primary_database(db)
    db.commit()
    profiles = db.exec(select(SchoolProfile)).all()
    unassigned = len(db.exec(select(School.id)).all()) - len(profiles)
    rows = db.exec(select(DatabaseRegistry).order_by(DatabaseRegistry.id)).all()
    return {"databases": [{**row.model_dump(), "school_count":
                           sum(1 for p in profiles if p.database_id == row.id)
                           + (unassigned if row.id == primary.id else 0)} for row in rows]}


@router.post("/databases")
def add_database(data: DatabaseIn, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    if db.exec(select(DatabaseRegistry).where(DatabaseRegistry.name == data.name)).first():
        raise HTTPException(status_code=409, detail="A database with that name is already recorded")
    row = DatabaseRegistry(**data.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"database": row.model_dump()}


@router.get("/diagnostics/system")
def diagnostics_system(payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    metrics.flush(db.get_bind())
    return {"checks": monitoring.system_health(db), "performance": monitoring.performance(db),
            "checked_at": monitoring.iso(datetime.utcnow())}


@router.get("/diagnostics/schools")
def diagnostics_schools(payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    metrics.flush(db.get_bind())
    return {"schools": monitoring.school_health(db)}


@router.get("/diagnostics/events")
def diagnostics_events(level: str = "error", reference: str = "", limit: int = 100,
                       payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    query = select(SystemEvent).where(SystemEvent.level == level)
    if reference.strip():
        query = query.where(SystemEvent.reference == reference.strip().upper())
    rows = db.exec(query.order_by(SystemEvent.id.desc()).limit(max(1, min(limit, 200)))).all()
    names = dict(db.exec(select(School.id, School.name)).all())
    return {"events": [{**row.model_dump(), "school_name": names.get(row.school_id)} for row in rows]}


class SyncReport(BaseModel):
    pending: int = Field(ge=0, le=100000)


@teacher_router.post("/sync-status")
def report_sync_status(data: SyncReport, payload=Depends(require_role("teacher")),
                       db: Session = Depends(get_session)):
    school_id, teacher_id = scoped_school_id(payload), int(payload["sub"])
    row = db.exec(select(DeviceSyncStatus).where(DeviceSyncStatus.school_id == school_id,
                                                 DeviceSyncStatus.teacher_id == teacher_id)).first()
    row = row or DeviceSyncStatus(school_id=school_id, teacher_id=teacher_id)
    row.pending, row.updated_at = data.pending, monitoring.iso(datetime.utcnow())
    db.add(row)
    db.commit()
    return {"saved": True}
