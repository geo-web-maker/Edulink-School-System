"""M07 attendance registers, authority checks, corrections and dashboards."""
from datetime import date
import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import require_page, require_role, scoped_school_id
from ..database import get_session
from ..models import Student, Teacher, TeacherSubjectAssignment
from ..models.modules import (AttendanceEntry, AttendanceCorrection, ClassTeacher,
                              AttendanceRegister, IdempotencyRecord, utcnow)
from ..services.audit import audit
from ..services.clock import school_today
from ..services.grading_profiles import resolve_profile
from .timetable import _teacher_timetable_authority

router = APIRouter(tags=["attendance"])
VALID_STATUSES = {"present", "absent", "late", "excused"}


class AttendanceSave(BaseModel):
    class_name: str
    date: str
    period: int | None = None
    entries: list[dict]
    client_id: str
    base_version: int | None = None
    covering_for: int | None = None


class CorrectionIn(BaseModel):
    register_id: int
    reason: str
    proposed: dict


def _parse_date(value: str):
    try: return date.fromisoformat(value)
    except ValueError: raise HTTPException(status_code=400, detail="Date must be YYYY-MM-DD")


def _mode(db, school_id, class_name, day):
    return resolve_profile(db, school_id, class_name, "", date.fromisoformat(day).year)["data"].get("attendance_mode", "per_period")


def _student_roster(db, school_id, class_name):
    return db.exec(select(Student).where(Student.school_id == school_id, Student.class_name == class_name,
        Student.status == "active").order_by(Student.name)).all()


def _teacher_authority(db, school_id, teacher_id, class_name, day, period, mode):
    if mode == "class_teacher":
        row = db.exec(select(ClassTeacher).where(ClassTeacher.school_id == school_id, ClassTeacher.class_name == class_name)).first()
        return (row.teacher_id if row else None), None, "confirmed", None
    authority, original, state = _teacher_timetable_authority(db, school_id, class_name, day, period or 1, mode)
    return authority, original, state, period


def _entries_for_register(db, register_id, school_id):
    rows = db.exec(select(AttendanceEntry).where(AttendanceEntry.school_id == school_id,
        AttendanceEntry.register_id == register_id)).all()
    return {str(r.student_id): {"status": r.status, "note": r.note, "flagged_midday": r.flagged_midday} for r in rows}


@router.get("/api/teacher/attendance/context")
def attendance_context(class_name: str, date: str, period: int | None = None,
                       payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"]); _parse_date(date)  # validates the date; raises on bad input
    mode = _mode(db, school_id, class_name, date)
    if mode == "class_teacher":
        assigned = db.exec(select(ClassTeacher).where(ClassTeacher.school_id == school_id, ClassTeacher.class_name == class_name)).first()
        if not assigned or assigned.teacher_id != teacher_id:
            assigned_teacher = db.get(Teacher, assigned.teacher_id) if assigned else None
            return {"mode": mode, "role": "not_class_teacher", "class_teacher": assigned_teacher.name if assigned_teacher else None, "roster": []}
        authority, original, state = teacher_id, teacher_id, "confirmed"
    else:
        if mode == "per_period" and period is None:
            raise HTTPException(status_code=400, detail="Select a period")
        authority, original, state, _ = _teacher_authority(db, school_id, teacher_id, class_name, date, period, mode)
    locked = db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id,
        AttendanceRegister.class_name == class_name, AttendanceRegister.date == date,
        AttendanceRegister.period == (period if mode == "per_period" else None), AttendanceRegister.locked == True)).first()  # noqa: E712
    if locked and locked.recorded_by != teacher_id:
        locking_teacher = db.get(Teacher, locked.recorded_by)
        return {"mode": mode, "role": f"locked_by={locking_teacher.name if locking_teacher else 'another teacher'}", "roster": [], "locked": True}
    if authority != teacher_id:
        scheduled = db.get(Teacher, original) if original else None
        return {"mode": mode, "role": f"not_authority_timetabled_to={scheduled.name if scheduled else 'unassigned'}", "roster": [], "periods": []}
    roster = _student_roster(db, school_id, class_name)
    register = db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id,
        AttendanceRegister.class_name == class_name, AttendanceRegister.date == date,
        AttendanceRegister.period == (period if mode == "per_period" else None))).first()
    return {"mode": mode, "role": "authority", "authority_state": state, "locked": bool(register and register.locked),
            "register": register.model_dump() if register else None,
            "roster": [{**s.model_dump(), "attendance": _entries_for_register(db, register.id, school_id).get(str(s.id)) if register else None} for s in roster],
            "periods": [p.number for p in db.exec(select(__import__("backend.models.modules", fromlist=["Period"]).Period).where(
                __import__("backend.models.modules", fromlist=["Period"]).Period.school_id == school_id)).all()]}


@router.get("/api/teacher/attendance/register")
def get_attendance_register(class_name: str, date: str, period: int | None = None,
                            payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); _parse_date(date)  # validates the date; raises on bad input
    mode = _mode(db, school_id, class_name, date)
    row = db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id,
        AttendanceRegister.class_name == class_name, AttendanceRegister.date == date,
        AttendanceRegister.period == (period if mode == "per_period" else None))).first()
    if not row: return {"register": None, "entries": {}}
    return {"register": row.model_dump(), "entries": _entries_for_register(db, row.id, school_id)}


@router.post("/api/teacher/attendance/register")
def save_attendance(data: AttendanceSave, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"]); day = _parse_date(data.date)
    if day > school_today(): raise HTTPException(status_code=400, detail="Attendance cannot be recorded for a future date")
    if (school_today() - day).days > 14: raise HTTPException(status_code=403, detail="Attendance older than 14 days requires admin access")
    duplicate = db.exec(select(IdempotencyRecord).where(IdempotencyRecord.school_id == school_id,
        IdempotencyRecord.client_id == data.client_id)).first()
    if duplicate:
        if duplicate.kind != "attendance.register": raise HTTPException(status_code=409, detail="client_id already used")
        return json.loads(duplicate.result_json)
    mode = _mode(db, school_id, data.class_name, data.date)
    authority, original, authority_state, authority_period = _teacher_authority(db, school_id, teacher_id,
        data.class_name, data.date, data.period, mode)
    if mode == "class_teacher" and authority != teacher_id:
        raise HTTPException(status_code=403, detail="Only the assigned class teacher may record this register")
    if authority != teacher_id:
        raise HTTPException(status_code=403, detail="You are not the authorised teacher for this class and period. Confirm a cover request first.")
    period = data.period if mode == "per_period" else None
    register = db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id,
        AttendanceRegister.class_name == data.class_name, AttendanceRegister.date == data.date,
        AttendanceRegister.period == period)).first()
    if register and register.locked:
        raise HTTPException(status_code=409, detail="This register is locked. Request a correction from the admin.")
    if register and data.base_version is not None and register.version != data.base_version:
        correction = AttendanceCorrection(school_id=school_id, register_id=register.id, requested_by=teacher_id,
            kind="conflict", reason="Offline register version conflict", proposed_json=json.dumps(data.entries),
            versions_json=json.dumps({"server": _entries_for_register(db, register.id, school_id), "client": data.entries}))
        db.add(correction); db.flush()
        result = {"status": "correction_created", "correction_id": correction.id, "message": "The register changed while you were offline. Both versions were preserved for admin review."}
        db.add(IdempotencyRecord(school_id=school_id, client_id=data.client_id, kind="attendance.register", result_json=json.dumps(result)))
        db.commit(); return result
    students = {s.id: s for s in _student_roster(db, school_id, data.class_name)}
    normalized = []
    for item in data.entries:
        student_id = int(item.get("student_id", 0)); status = item.get("status")
        if student_id not in students: raise HTTPException(status_code=400, detail=f"Student {student_id} is not active in this class")
        if status not in VALID_STATUSES: raise HTTPException(status_code=400, detail=f"Invalid attendance status for {students[student_id].name}")
        normalized.append({"student_id": student_id, "status": status, "note": str(item.get("note", ""))})
    if not register:
        register = AttendanceRegister(school_id=school_id, class_name=data.class_name, date=data.date, period=period,
            mode=mode, recorded_by=teacher_id, authority_teacher_id=authority or teacher_id,
            covering_for=original if original != teacher_id else data.covering_for, authority_state=authority_state,
            locked=(mode == "first_teacher"), locked_at=utcnow() if mode == "first_teacher" else None,
            client_id=data.client_id, version=1)
        db.add(register); db.flush()
    else:
        register.version += 1; register.updated_at = utcnow(); register.client_id = data.client_id
        register.authority_state = authority_state; db.add(register)
    previous_period_present = set()
    if mode == "per_period" and period:
        earlier = db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id,
            AttendanceRegister.class_name == data.class_name, AttendanceRegister.date == data.date,
            AttendanceRegister.period < period)).all()
        for prev in earlier:
            previous_period_present |= {int(sid) for sid, value in _entries_for_register(db, prev.id, school_id).items() if value["status"] in {"present", "late"}}
    old_rows = db.exec(select(AttendanceEntry).where(AttendanceEntry.school_id == school_id,
        AttendanceEntry.register_id == register.id)).all()
    old_by_student = {row.student_id: row for row in old_rows}
    for item in normalized:
        flagged = mode == "per_period" and item["status"] == "absent" and item["student_id"] in previous_period_present
        old = old_by_student.pop(item["student_id"], None)
        if old:
            old.status, old.note, old.flagged_midday = item["status"], item["note"], flagged; db.add(old)
        else:
            db.add(AttendanceEntry(school_id=school_id, register_id=register.id, student_id=item["student_id"],
                status=item["status"], note=item["note"], flagged_midday=flagged))
    for old in old_by_student.values(): db.delete(old)
    audit(db, school_id, payload, "attendance.register.saved", str(register.id),
          {"class_name": data.class_name, "date": data.date, "period": period, "entry_count": len(normalized), "authority_state": authority_state}, "attendance")
    result = {"status": "accepted_unconfirmed" if authority_state == "unconfirmed" else "accepted",
              "register_id": register.id, "version": register.version, "locked": register.locked}
    db.add(IdempotencyRecord(school_id=school_id, client_id=data.client_id, kind="attendance.register", result_json=json.dumps(result)))
    db.commit(); return result


@router.post("/api/teacher/attendance/corrections")
def create_correction(data: CorrectionIn, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    register = db.get(AttendanceRegister, data.register_id)
    if not register or register.school_id != school_id: raise HTTPException(status_code=404)
    if not register.locked: raise HTTPException(status_code=400, detail="This register is not locked")
    row = AttendanceCorrection(school_id=school_id, register_id=register.id, requested_by=teacher_id,
        kind="correction", reason=data.reason, proposed_json=json.dumps(data.proposed))
    db.add(row); db.commit(); db.refresh(row)
    return {"correction": row.model_dump()}


@router.get("/api/teacher/attendance/absentees")
def teacher_absentees(class_name: str, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    assignments = db.exec(select(TeacherSubjectAssignment).where(TeacherSubjectAssignment.school_id == school_id,
        TeacherSubjectAssignment.teacher_id == teacher_id, TeacherSubjectAssignment.class_name == class_name)).all()
    if not assignments: raise HTTPException(status_code=403, detail="You are not assigned to this class")
    students = _student_roster(db, school_id, class_name); result = []
    for student in students:
        entries = db.exec(select(AttendanceEntry).where(AttendanceEntry.school_id == school_id,
            AttendanceEntry.student_id == student.id)).all()
        counted = [e for e in entries if e.status != "excused"]
        rate = 100 * sum(e.status in {"present", "late"} for e in counted) / len(counted) if counted else 100
        if rate < 75: result.append({"student_id": student.id, "name": student.name, "rate_percent": round(rate, 1), "sessions": len(counted)})
    return {"absentees": result}


@router.get("/api/admin/attendance/overview")
def attendance_overview(date: str = "", payload=Depends(require_page("attendance", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); day = date or school_today().isoformat()
    regs = db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id, AttendanceRegister.date == day)).all()
    entries = [e for r in regs for e in db.exec(select(AttendanceEntry).where(AttendanceEntry.school_id == school_id, AttendanceEntry.register_id == r.id)).all()]
    denominator = [e for e in entries if e.status != "excused"]
    attended = sum(e.status in {"present", "late"} for e in denominator)
    classes = {s.class_name for s in db.exec(select(Student).where(Student.school_id == school_id, Student.status == "active")).all()}
    registered = {r.class_name for r in regs}
    rates = {}
    for register in regs:
        class_entries = [e for e in entries if e.register_id == register.id and e.status != "excused"]
        if class_entries:
            rates[register.class_name] = round(100 * sum(e.status in {"present", "late"} for e in class_entries) / len(class_entries), 1)
    return {"date": day, "rate_percent": round(100 * attended / len(denominator), 1) if denominator else 0,
            "flagged_midday": sum(e.flagged_midday for e in entries), "missing_register_classes": sorted(classes - registered),
            "rate_by_class": rates, "register_count": len(regs)}


@router.get("/api/admin/attendance/chronic")
def admin_chronic(term: str = "", year: int = 0, class_name: str = "", payload=Depends(require_page("attendance", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); threshold = 75.0; result = []
    students = db.exec(select(Student).where(Student.school_id == school_id, Student.status == "active")).all()
    for student in students:
        if class_name and student.class_name != class_name: continue
        regs = db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id,
            AttendanceRegister.class_name == student.class_name)).all()
        entries = []
        for register in regs:
            if year and not register.date.startswith(str(year)): continue
            if term and term not in register.date: continue
            entry = db.exec(select(AttendanceEntry).where(AttendanceEntry.school_id == school_id,
                AttendanceEntry.register_id == register.id, AttendanceEntry.student_id == student.id)).first()
            if entry and entry.status != "excused": entries.append(entry)
        rate = 100 * sum(e.status in {"present", "late"} for e in entries) / len(entries) if entries else 100
        if entries and rate < threshold: result.append({"student_id": student.id, "name": student.name, "class_name": student.class_name, "rate_percent": round(rate, 1), "sessions": len(entries)})
    return {"threshold_percent": threshold, "students": result}


@router.get("/api/admin/attendance/corrections")
def admin_corrections(status: str = "open", payload=Depends(require_page("attendance", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); rows = db.exec(select(AttendanceCorrection).where(
        AttendanceCorrection.school_id == school_id, AttendanceCorrection.status == status).order_by(AttendanceCorrection.id.desc())).all()
    return {"corrections": [{**r.model_dump(), "proposed": json.loads(r.proposed_json), "versions": json.loads(r.versions_json)} for r in rows]}


@router.post("/api/admin/attendance/corrections/{correction_id}/resolve")
def resolve_correction(correction_id: int, data: dict, payload=Depends(require_page("attendance", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); row = db.get(AttendanceCorrection, correction_id)
    if not row or row.school_id != school_id: raise HTTPException(status_code=404)
    action = data.get("action")
    if action not in {"approve", "dismiss"}: raise HTTPException(status_code=400, detail="Action must be approve or dismiss")
    selected = data.get("entries") or json.loads(row.proposed_json)
    if action == "approve":
        if row.kind == "conflict" and not data.get("entries"):
            versions = json.loads(row.versions_json)
            choose = data.get("choose")
            if choose not in {"a", "b"}: raise HTTPException(status_code=400, detail="Choose version a or b, or provide merged entries")
            selected = versions.get("server" if choose == "a" else "client", [])
        entries = selected if isinstance(selected, list) else [{"student_id": int(sid), **value} for sid, value in selected.items()]
        for item in entries:
            student_id = int(item["student_id"]); status = item["status"]
            if status not in VALID_STATUSES: raise HTTPException(status_code=400, detail="Invalid attendance status")
            existing = db.exec(select(AttendanceEntry).where(AttendanceEntry.school_id == school_id,
                AttendanceEntry.register_id == row.register_id, AttendanceEntry.student_id == student_id)).first()
            if existing:
                existing.status, existing.note = status, str(item.get("note", "")); db.add(existing)
            else:
                db.add(AttendanceEntry(school_id=school_id, register_id=row.register_id, student_id=student_id,
                    status=status, note=str(item.get("note", ""))))
    row.status = "approved" if action == "approve" else "dismissed"
    row.resolved_by, row.resolved_at = str(payload["sub"]), utcnow(); db.add(row)
    audit(db, school_id, payload, "attendance.correction.resolved", str(correction_id), {"action": action}, "attendance")
    db.commit(); return {"status": row.status}
