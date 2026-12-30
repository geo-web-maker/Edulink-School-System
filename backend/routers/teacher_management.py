"""M04 teacher management extensions: class teachers, imports, soft removal."""
from datetime import datetime
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import require_page, scoped_school_id
from ..database import get_session
from ..models import Teacher, TeacherSubjectAssignment, ClassTeacher
from ..services.audit import audit
from ..services.passwords import generate_temp_password, hash_password
from ..services.sms import send_sms

router = APIRouter(prefix="/api/admin/teachers", tags=["teacher management"])


class ClassTeacherIn(BaseModel):
    class_name: str | None = None


class TeacherImport(BaseModel):
    rows: list[dict]


@router.put("/{teacher_id}/class-teacher")
def set_class_teacher(teacher_id: int, data: ClassTeacherIn, payload=Depends(require_page("teachers", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    teacher = db.get(Teacher, teacher_id)
    if not teacher or teacher.school_id != school_id or not teacher.active or teacher.removed_at:
        raise HTTPException(status_code=404)
    if data.class_name:
        existing = db.exec(select(ClassTeacher).where(ClassTeacher.school_id == school_id, ClassTeacher.class_name == data.class_name)).first()
        if existing and existing.teacher_id != teacher_id:
            existing.teacher_id = teacher_id; db.add(existing)
        elif not existing:
            db.add(ClassTeacher(school_id=school_id, class_name=data.class_name, teacher_id=teacher_id))
    else:
        existing = db.exec(select(ClassTeacher).where(ClassTeacher.school_id == school_id, ClassTeacher.teacher_id == teacher_id)).all()
        for row in existing: db.delete(row)
    audit(db, school_id, payload, "teacher.class_teacher.updated", str(teacher_id), {"class_name": data.class_name}, "access")
    db.commit()
    return {"class_teacher_of": data.class_name}


@router.post("/{teacher_id}/remove")
def remove_teacher(teacher_id: int, data: dict, payload=Depends(require_page("teachers", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    teacher = db.get(Teacher, teacher_id)
    if not teacher or teacher.school_id != school_id:
        raise HTTPException(status_code=404)
    if str(data.get("confirm_name", "")).strip() != teacher.name:
        raise HTTPException(status_code=400, detail="Type the teacher's full name to confirm removal")
    if teacher.is_owner:
        raise HTTPException(status_code=403, detail="The school owner cannot be removed")
    assignments = db.exec(select(TeacherSubjectAssignment).where(
        TeacherSubjectAssignment.school_id == school_id, TeacherSubjectAssignment.teacher_id == teacher_id)).all()
    for row in assignments: db.delete(row)
    class_roles = db.exec(select(ClassTeacher).where(ClassTeacher.school_id == school_id, ClassTeacher.teacher_id == teacher_id)).all()
    for row in class_roles: db.delete(row)
    teacher.active = False; teacher.removed_at = datetime.utcnow().isoformat() + "Z"
    db.add(teacher)
    audit(db, school_id, payload, "teacher.removed", str(teacher_id), {
        "name": teacher.name, "assignments_cleared": len(assignments), "class_teacher_roles_cleared": len(class_roles),
        "submitted_marks_preserved": True,
    }, "access")
    db.commit()
    return {"removed": True, "assignments_cleared": len(assignments), "class_teacher_roles_cleared": len(class_roles),
            "open_drafts_preserved": True}


def _preview_phone(phone: str):
    if not re.fullmatch(r"\+2567\d{8}", phone): return "Phone must be +2567XXXXXXXX"
    return None


@router.post("/import-preview")
def import_preview(data: TeacherImport, payload=Depends(require_page("teachers", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    result = []
    for index, row in enumerate(data.rows):
        phone = str(row.get("phone", "")).strip()
        warning = _preview_phone(phone)
        duplicate = db.exec(select(Teacher).where(Teacher.school_id == school_id, Teacher.phone == phone, Teacher.removed_at == None)).first() if phone else None  # noqa: E711
        if duplicate: warning = "Phone already exists in this school"
        result.append({"row": index + 1, "name": str(row.get("name", "")).strip(), "phone": phone,
                       "primary_subject": str(row.get("primary_subject", "")).strip(),
                       "status": "warning" if warning else "ready", "warning": warning})
    return {"rows": result, "ready": sum(r["status"] == "ready" for r in result)}


@router.post("/import")
async def import_teachers(data: TeacherImport, payload=Depends(require_page("teachers", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    created, skipped = [], []
    for index, row in enumerate(data.rows):
        name, phone, subject = str(row.get("name", "")).strip(), str(row.get("phone", "")).strip(), str(row.get("primary_subject", "")).strip()
        warning = _preview_phone(phone)
        duplicate = db.exec(select(Teacher).where(Teacher.school_id == school_id, Teacher.phone == phone, Teacher.removed_at == None)).first() if phone else None  # noqa: E711
        if duplicate: warning = "Phone already exists in this school"
        if not name or not subject: warning = "Name and primary subject are required"
        if warning:
            skipped.append({"row": index + 1, "reason": warning}); continue
        password = generate_temp_password()
        teacher = Teacher(school_id=school_id, name=name, phone=phone, subject=subject, can_teach=True,
                          is_admin=False, is_staff=False, active=True, must_change_password=True,
                          password_hash=hash_password(password))
        db.add(teacher); db.flush()
        db.add(TeacherSubjectAssignment(school_id=school_id, teacher_id=teacher.id, subject=subject, class_name=str(row.get("class_name", "")).strip())) if row.get("class_name") else None
        created.append({"id": teacher.id, "name": teacher.name, "phone": teacher.phone})
        await send_sms(phone, f"Your EduLink teacher account is ready. Temporary password: {password}. Set a new password at first login.")
    if created:
        audit(db, school_id, payload, "teacher.imported", "bulk", {"created_ids": [r["id"] for r in created], "skipped": skipped}, "access")
    db.commit()
    return {"created": created, "skipped": skipped}
