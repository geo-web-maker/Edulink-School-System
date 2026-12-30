"""M09 discipline records with teacher-only drafts until admin review."""
from datetime import date, datetime

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Query
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..auth import require_page, require_role, scoped_school_id
from ..database import get_session
from ..models import (ClassTeacher, DisciplineEntry, Student, Teacher,
    TeacherSubjectAssignment, TimetableSlot, DisciplineCategory)
from ..services.audit import audit
from ..services.clock import school_today
from ..services.notifications import create_notice, dispatch_notice, SmsCreditsLow

teacher_router = APIRouter(prefix="/api/teacher/discipline", tags=["discipline"])
admin_router = APIRouter(prefix="/api/admin/discipline", tags=["discipline"])
parent_router = APIRouter(prefix="/api/parent/discipline", tags=["parent discipline"])

CATEGORIES = {"Fighting", "Bullying", "Absenteeism", "Late to class", "Disruptive behavior",
              "Missing homework", "Dress code", "Vandalism", "Other"}
SEVERITIES = {"minor", "moderate", "severe"}


class TeacherIncidentIn(BaseModel):
    student_id: int
    category: str
    description: str = Field(min_length=5, max_length=3000)
    escalate: bool = False
    client_id: str | None = None


class AdminIncidentIn(BaseModel):
    student_id: int
    date: str | None = None
    category: str
    severity: str = "minor"
    description: str
    action_taken: str = ""
    notify_parent: bool = False
    parent_visible: bool = True


class ReviewIn(BaseModel):
    severity: str
    action_taken: str = ""
    parent_visible: bool = False
    notify_parent: bool = False
    status: str = "reviewed"


class FollowUpIn(BaseModel):
    note: str = Field(min_length=2, max_length=1000)


def _categories(db: Session, school_id: int) -> set[str]:
    custom = db.exec(select(DisciplineCategory).where(DisciplineCategory.school_id == school_id,
        DisciplineCategory.active == True)).all()  # noqa: E712
    return set(CATEGORIES) | {row.name for row in custom}


def _student(db: Session, school_id: int, student_id: int) -> Student:
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id:
        raise HTTPException(status_code=404, detail="Student not found")
    return student


def _teacher_classes(db: Session, school_id: int, teacher_id: int) -> set[str]:
    assignments = db.exec(select(TeacherSubjectAssignment).where(
        TeacherSubjectAssignment.school_id == school_id, TeacherSubjectAssignment.teacher_id == teacher_id)).all()
    classes = {a.class_name for a in assignments if a.class_name}
    class_teacher_rows = db.exec(select(ClassTeacher).where(
        ClassTeacher.school_id == school_id, ClassTeacher.teacher_id == teacher_id)).all()
    classes.update(r.class_name for r in class_teacher_rows)
    slots = db.exec(select(TimetableSlot).where(
        TimetableSlot.school_id == school_id, TimetableSlot.teacher_id == teacher_id)).all()
    classes.update(r.class_name for r in slots)
    return classes


def _notify_parent(db: Session, school_id: int, student: Student, entry: DisciplineEntry,
                   actor: str, background_tasks: BackgroundTasks) -> None:
    # Factual, short message; avoid judgemental descriptions.
    subject = "A school incident has been recorded"
    body = f"The school has recorded a {entry.category.lower()} incident for {student.name} on {entry.date}. Please contact the school for details."
    try:
        notice, _, sms_count = create_notice(db, school_id, {"type": "parent", "value": student.parent_phone},
            subject, body, ["in_app", "sms"], "general", "discipline", actor)
    except SmsCreditsLow:
        # Do not block review or parent visibility because the SMS balance is low.
        notice, _, sms_count = create_notice(db, school_id, {"type": "parent", "value": student.parent_phone},
            subject, body, ["in_app"], "general", "discipline", actor)
    entry.notified_at = datetime.utcnow().isoformat() + "Z"
    entry.notify_parent = True
    db.add(entry)
    if sms_count:
        background_tasks.add_task(dispatch_notice, notice.id, school_id)


@teacher_router.post("")
def teacher_create_incident(data: TeacherIncidentIn, request: Request, payload=Depends(require_role("teacher")),
                            db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    student = _student(db, school_id, data.student_id)
    classes = _teacher_classes(db, school_id, teacher_id)
    if student.class_name not in classes:
        raise HTTPException(status_code=403, detail="You may only log incidents for students in your assigned classes")
    if data.category not in _categories(db, school_id): raise HTTPException(status_code=400, detail="Invalid incident category")
    if data.client_id:
        duplicate = db.exec(select(DisciplineEntry).where(DisciplineEntry.school_id == school_id,
            DisciplineEntry.client_id == data.client_id)).first()
        if duplicate: return {"incident": duplicate.model_dump(), "duplicate": True}
    row = DisciplineEntry(school_id=school_id, student_id=student.id, date=school_today().isoformat(),
        category=data.category, severity="minor", description=data.description.strip(), action_taken="",
        logged_by_type="teacher", logged_by_id=str(teacher_id), teacher_id=teacher_id,
        escalated=data.escalate, parent_visible=False, notify_parent=False, status="open", client_id=data.client_id)
    db.add(row); db.flush()
    audit(db, school_id, payload, "discipline.teacher_logged", str(row.id),
          {"student_id": student.id, "category": row.category, "escalated": row.escalated}, "discipline",
          request.client.host if request.client else None)
    db.commit(); db.refresh(row)
    return {"incident": row.model_dump()}


@teacher_router.get("")
def teacher_list_incidents(mine: bool = True, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    rows = db.exec(select(DisciplineEntry).where(DisciplineEntry.school_id == school_id,
        DisciplineEntry.logged_by_type == "teacher", DisciplineEntry.logged_by_id == str(teacher_id)).order_by(DisciplineEntry.created_at.desc()).limit(100)).all()
    result = []
    for row in rows:
        student = _student(db, school_id, row.student_id)
        result.append({"id": row.id, "date": row.date, "student_id": student.id, "student": student.name,
            "class_name": student.class_name, "category": row.category, "severity": row.severity,
            "status": row.status, "escalated": row.escalated, "description": row.description,
            "follow_up_note": row.follow_up_note})
    return {"incidents": result}


@teacher_router.post("/{incident_id}/follow-up")
def teacher_follow_up(incident_id: int, data: FollowUpIn, request: Request,
                      payload=Depends(require_role("teacher")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    row = db.exec(select(DisciplineEntry).where(DisciplineEntry.school_id == school_id,
        DisciplineEntry.id == incident_id, DisciplineEntry.logged_by_type == "teacher",
        DisciplineEntry.logged_by_id == str(teacher_id))).first()
    if not row: raise HTTPException(status_code=404)
    row.follow_up_note = (row.follow_up_note + "\n" if row.follow_up_note else "") + data.note.strip()
    row.updated_at = datetime.utcnow().isoformat() + "Z"; db.add(row)
    audit(db, school_id, payload, "discipline.teacher_followup", str(row.id), {"note_length": len(data.note)}, "discipline",
        request.client.host if request.client else None)
    db.commit(); return {"saved": True}


@admin_router.get("/categories")
def list_categories(payload=Depends(require_page("discipline", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    rows = db.exec(select(DisciplineCategory).where(DisciplineCategory.school_id == school_id,
        DisciplineCategory.active == True).order_by(DisciplineCategory.name)).all()  # noqa: E712
    return {"categories": sorted(CATEGORIES | {r.name for r in rows}), "custom_categories": [r.model_dump() for r in rows]}


@admin_router.post("/categories")
def add_category(data: dict, request: Request, payload=Depends(require_page("discipline", "edit")),
                 db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); name = str(data.get("name") or "").strip()
    if not name or len(name) > 80: raise HTTPException(status_code=400, detail="Category name must be 1-80 characters")
    if name.casefold() in {item.casefold() for item in CATEGORIES}:
        return {"category": name, "existing": True}
    existing = db.exec(select(DisciplineCategory).where(DisciplineCategory.school_id == school_id,
        DisciplineCategory.name == name)).first()
    if existing:
        existing.active = True; db.add(existing)
    else:
        existing = DisciplineCategory(school_id=school_id, name=name, created_by=str(payload.get("sub"))); db.add(existing)
    audit(db, school_id, payload, "discipline.category.created", name, {}, "discipline",
          request.client.host if request.client else None)
    db.commit(); db.refresh(existing)
    return {"category": existing.model_dump()}


@admin_router.get("")
def admin_list_incidents(class_name: str = "", severity: str = "", student_id: int | None = None,
                         from_date: str = Query(default="", alias="from"), to_date: str = Query(default="", alias="to"),
                         payload=Depends(require_page("discipline", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    query = select(DisciplineEntry).where(DisciplineEntry.school_id == school_id)
    if severity: query = query.where(DisciplineEntry.severity == severity)
    if student_id is not None: query = query.where(DisciplineEntry.student_id == student_id)
    if from_date: query = query.where(DisciplineEntry.date >= from_date)
    if to_date: query = query.where(DisciplineEntry.date <= to_date)
    rows = db.exec(query.order_by(DisciplineEntry.escalated.desc(), DisciplineEntry.created_at.desc()).limit(300)).all()
    result = []
    for row in rows:
        student = _student(db, school_id, row.student_id)
        if class_name and student.class_name != class_name: continue
        logged_by = db.get(Teacher, int(row.logged_by_id)) if row.logged_by_id.isdigit() else None
        result.append({**row.model_dump(), "student": student.name, "class_name": student.class_name,
                       "logged_by": logged_by.name if logged_by else row.logged_by_type,
                       "needs_review": bool(row.escalated and row.status == "open")})
    return {"incidents": result}


@admin_router.post("")
def admin_create_incident(data: AdminIncidentIn, request: Request, background_tasks: BackgroundTasks,
                          payload=Depends(require_page("discipline", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); student = _student(db, school_id, data.student_id)
    if data.category not in _categories(db, school_id): raise HTTPException(status_code=400, detail="Invalid incident category")
    if data.severity not in SEVERITIES: raise HTTPException(status_code=400, detail="Invalid severity")
    incident_date = data.date or school_today().isoformat()
    try: date.fromisoformat(incident_date)
    except ValueError: raise HTTPException(status_code=400, detail="Date must be YYYY-MM-DD")
    row = DisciplineEntry(school_id=school_id, student_id=student.id, date=incident_date,
        category=data.category, severity=data.severity, description=data.description.strip(),
        action_taken=data.action_taken.strip(), logged_by_type="staff", logged_by_id=str(payload["sub"]),
        parent_visible=data.parent_visible, notify_parent=False, status="reviewed")
    db.add(row); db.flush()
    if data.notify_parent and data.parent_visible:
        _notify_parent(db, school_id, student, row, str(payload["sub"]), background_tasks)
    audit(db, school_id, payload, "discipline.admin_created", str(row.id), row.model_dump(), "discipline",
        request.client.host if request.client else None)
    db.commit(); db.refresh(row)
    return {"incident": row.model_dump()}


@admin_router.put("/{incident_id}")
def admin_review_incident(incident_id: int, data: ReviewIn, request: Request, background_tasks: BackgroundTasks,
                          payload=Depends(require_page("discipline", "edit")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload)
    row = db.exec(select(DisciplineEntry).where(DisciplineEntry.school_id == school_id,
        DisciplineEntry.id == incident_id)).first()
    if not row: raise HTTPException(status_code=404)
    if data.severity not in SEVERITIES or data.status not in {"reviewed", "closed", "open"}:
        raise HTTPException(status_code=400, detail="Invalid review values")
    before = row.model_dump(); student = _student(db, school_id, row.student_id)
    row.severity = data.severity; row.action_taken = data.action_taken.strip()
    row.parent_visible = data.parent_visible; row.status = data.status
    row.updated_at = datetime.utcnow().isoformat() + "Z"; db.add(row)
    if data.notify_parent and row.parent_visible:
        _notify_parent(db, school_id, student, row, str(payload["sub"]), background_tasks)
    audit(db, school_id, payload, "discipline.reviewed", str(row.id),
        {"before": before, "after": row.model_dump()}, "discipline", request.client.host if request.client else None)
    db.commit(); db.refresh(row); return {"incident": row.model_dump()}


@admin_router.get("/repeat")
def repeat_incidents(term: str = "", year: int = 0,
                     payload=Depends(require_page("discipline", "view")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload)
    if year and term:
        start_month = {"Term 1": 1, "Term 2": 5, "Term 3": 9}.get(term, 1)
        start = date(year, start_month, 1).isoformat()
        end = date(year, min(12, start_month + 3), 28).isoformat()
    else:
        start, end = date(school_today().year, 1, 1).isoformat(), school_today().isoformat()
    rows = db.exec(select(DisciplineEntry).where(DisciplineEntry.school_id == school_id,
        DisciplineEntry.date >= start, DisciplineEntry.date <= end).order_by(DisciplineEntry.date.desc())).all()
    counts = {}
    for row in rows:
        current = counts.setdefault(row.student_id, {"count": 0, "latest": row})
        current["count"] += 1
        if row.date > current["latest"].date: current["latest"] = row
    result = []
    for sid, info in counts.items():
        if info["count"] > 1:
            student = _student(db, school_id, sid)
            result.append({"student_id": sid, "student": student.name, "class_name": student.class_name,
                "count": info["count"], "latest": info["latest"].model_dump()})
    return {"repeat_incidents": sorted(result, key=lambda x: x["count"], reverse=True)}


@admin_router.get("/student/{student_id}")
def student_history(student_id: int, payload=Depends(require_page("discipline", "view")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); student = _student(db, school_id, student_id)
    rows = db.exec(select(DisciplineEntry).where(DisciplineEntry.school_id == school_id,
        DisciplineEntry.student_id == student_id).order_by(DisciplineEntry.date.desc())).all()
    return {"student": {"id": student.id, "name": student.name, "class_name": student.class_name},
            "incidents": [r.model_dump() for r in rows]}


@parent_router.get("/{student_id}")
def parent_history(student_id: int, payload=Depends(require_role("parent")), db: Session=Depends(get_session)):
    school_id = scoped_school_id(payload); student = _student(db, school_id, student_id)
    if student.parent_phone != payload["sub"]: raise HTTPException(status_code=403, detail="Not your child")
    rows = db.exec(select(DisciplineEntry).where(DisciplineEntry.school_id == school_id,
        DisciplineEntry.student_id == student_id, DisciplineEntry.parent_visible == True).order_by(DisciplineEntry.date.desc())).all()  # noqa: E712
    return {"incidents": [{"id": r.id, "date": r.date, "category": r.category,
        "severity": r.severity, "action_taken": r.action_taken, "status": r.status} for r in rows]}


__all__ = ["teacher_router", "admin_router", "parent_router"]
