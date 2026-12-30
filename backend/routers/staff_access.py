"""M12 staff access administration and append-only audit log."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..auth import require_page, require_role, scoped_school_id, school_module_enabled
from ..database import get_session
from ..models import Teacher, StaffPageAccess, AuditLog
from ..services.audit import audit
from ..services.passwords import generate_temp_password, hash_password
from ..services.sms import send_sms

router = APIRouter(prefix="/api/admin", tags=["staff access"])
PAGES = ["dashboard", "analytics", "students", "teachers", "attendance", "timetable", "bursar", "discipline", "communications", "submissions", "settings", "staff"]
FEATURE_BY_PAGE = {"analytics": "analytics", "attendance": "attendance", "timetable": "timetable", "bursar": "bursar", "discipline": "discipline", "communications": "communications", "submissions": "uneb"}


class StaffCreate(BaseModel):
    name: str
    phone: str
    access: dict[str, str] = Field(default_factory=dict)


class AccessUpdate(BaseModel):
    access: dict[str, str]


def _normal_phone(value: str) -> bool:
    return value.startswith("+2567") and len(value) in (13, 14) and value[1:].isdigit()


def _enabled(db, school_id: int, feature: str) -> bool:
    # The staff-access editor must show the same effective entitlements that
    # the route guard enforces (plan defaults plus explicit overrides).
    return school_module_enabled(db, school_id, feature)


def _access_map(db, school_id: int, teacher_id: int):
    rows = db.exec(select(StaffPageAccess).where(StaffPageAccess.school_id == school_id, StaffPageAccess.teacher_id == teacher_id)).all()
    mapping = {row.page: row.level for row in rows}
    return {page: mapping.get(page, "off") for page in PAGES}


@router.get("/me/access")
def my_access(payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    teacher_id = int(payload["sub"])
    teacher = db.get(Teacher, teacher_id)
    access = {page: "edit" for page in PAGES} if teacher and teacher.is_owner else _access_map(db, school_id, teacher_id)
    features = {feature: _enabled(db, school_id, feature) for feature in set(FEATURE_BY_PAGE.values())}
    return {"access": access, "features": features, "is_owner": bool(teacher and teacher.is_owner)}


@router.get("/staff")
def list_staff(payload=Depends(require_page("staff", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    rows = db.exec(select(Teacher).where(Teacher.school_id == school_id, Teacher.is_staff == True).order_by(Teacher.name)).all()  # noqa: E712
    result = []
    for teacher in rows:
        access = _access_map(db, school_id, teacher.id)
        levels = list(access.values())
        if teacher.is_owner:
            summary = "All pages"
        else:
            summary = f"{sum(1 for level in levels if level == 'edit')} edit, {sum(1 for level in levels if level == 'view')} view"
        status = "removed" if teacher.removed_at or not teacher.active else ("invited" if teacher.must_change_password else "active")
        result.append({"id": teacher.id, "name": teacher.name, "phone": teacher.phone, "is_owner": teacher.is_owner,
                       "access": access, "summary": summary, "status": status})
    return {"staff": result}


@router.post("/staff")
async def create_staff(data: StaffCreate, request: Request, payload=Depends(require_page("staff", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    if not _normal_phone(data.phone):
        raise HTTPException(status_code=400, detail="Use a Ugandan mobile number in +2567XXXXXXXX format")
    duplicate = db.exec(select(Teacher).where(Teacher.school_id == school_id, Teacher.phone == data.phone, Teacher.removed_at == None)).first()  # noqa: E711
    if duplicate:
        raise HTTPException(status_code=409, detail="A staff account with this phone already exists")
    for page, level in data.access.items():
        if page not in PAGES or level not in {"off", "view", "edit"}:
            raise HTTPException(status_code=400, detail=f"Invalid access setting for {page}")
        feature = FEATURE_BY_PAGE.get(page)
        if feature and level != "off" and not _enabled(db, school_id, feature):
            raise HTTPException(status_code=400, detail="Not on your plan, contact EduLink support")
    temp_password = generate_temp_password()
    teacher = Teacher(school_id=school_id, name=data.name.strip(), subject="Staff", phone=data.phone,
                      can_teach=False, is_admin=True, is_staff=True, active=True,
                      must_change_password=True, password_hash=hash_password(temp_password))
    db.add(teacher); db.flush()
    for page in PAGES:
        db.add(StaffPageAccess(school_id=school_id, teacher_id=teacher.id, page=page, level=data.access.get(page, "off")))
    audit(db, school_id, payload, "access.staff.created", str(teacher.id), {"pages": data.access}, "access", request.client.host if request.client else None)
    db.commit(); db.refresh(teacher)
    await send_sms(data.phone, f"Your EduLink staff account is ready. Temporary password: {temp_password}. Set a new password at first login.")
    response = {"staff": {"id": teacher.id, "name": teacher.name, "phone": teacher.phone, "access": _access_map(db, school_id, teacher.id), "status": "invited"}}
    from ..config import ENVIRONMENT
    if ENVIRONMENT == "development":
        response["dev_temp_password"] = temp_password
    return response


@router.put("/staff/{teacher_id}/access")
def update_staff_access(teacher_id: int, data: AccessUpdate, request: Request,
                        payload=Depends(require_page("staff", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    teacher = db.get(Teacher, teacher_id)
    if not teacher or teacher.school_id != school_id or not teacher.is_staff:
        raise HTTPException(status_code=404)
    if teacher.is_owner:
        raise HTTPException(status_code=403, detail="The school owner cannot have access reduced or changed")
    for page, level in data.access.items():
        if page not in PAGES or level not in {"off", "view", "edit"}:
            raise HTTPException(status_code=400, detail=f"Invalid access setting for {page}")
        feature = FEATURE_BY_PAGE.get(page)
        if feature and level != "off" and not _enabled(db, school_id, feature):
            raise HTTPException(status_code=400, detail="Not on your plan, contact EduLink support")
    before = _access_map(db, school_id, teacher_id)
    for page, level in data.access.items():
        row = db.exec(select(StaffPageAccess).where(StaffPageAccess.school_id == school_id,
            StaffPageAccess.teacher_id == teacher_id, StaffPageAccess.page == page)).first()
        if row:
            row.level = level; db.add(row)
        else:
            db.add(StaffPageAccess(school_id=school_id, teacher_id=teacher_id, page=page, level=level))
    audit(db, school_id, payload, "access.changed", str(teacher_id), {"before": before, "after": data.access}, "access", request.client.host if request.client else None)
    db.commit()
    return {"access": _access_map(db, school_id, teacher_id)}


@router.delete("/staff/{teacher_id}")
def remove_staff(teacher_id: int, request: Request, payload=Depends(require_page("staff", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    teacher = db.get(Teacher, teacher_id)
    if not teacher or teacher.school_id != school_id or not teacher.is_staff:
        raise HTTPException(status_code=404)
    if teacher.is_owner:
        raise HTTPException(status_code=403, detail="The school owner cannot be removed")
    owners = db.exec(select(Teacher).where(Teacher.school_id == school_id, Teacher.is_owner == True, Teacher.active == True)).all()  # noqa: E712
    if not owners:
        raise HTTPException(status_code=409, detail="At least one active owner must remain")
    teacher.active = False; teacher.removed_at = datetime.utcnow().isoformat() + "Z"
    db.add(teacher)
    audit(db, school_id, payload, "access.staff.removed", str(teacher_id), {"name": teacher.name}, "access", request.client.host if request.client else None)
    db.commit()
    return {"removed": True}


@router.get("/audit")
def read_audit(staff_id: Optional[int] = None, category: str = "", from_at: str = Query(default="", alias="from"),
               to_at: str = Query(default="", alias="to"), limit: int = 50, offset: int = 0,
               payload=Depends(require_page("staff", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    limit = max(1, min(limit, 200)); offset = max(0, offset)
    query = select(AuditLog).where(AuditLog.school_id == school_id)
    if staff_id is not None:
        query = query.where(AuditLog.actor_id == str(staff_id))
    if category:
        query = query.where(AuditLog.category == category)
    if from_at:
        query = query.where(AuditLog.at >= from_at)
    if to_at:
        query = query.where(AuditLog.at <= to_at)
    rows = db.exec(query.order_by(AuditLog.at.desc()).offset(offset).limit(limit)).all()
    return {"audit": [row.model_dump() for row in rows], "limit": limit, "offset": offset}
