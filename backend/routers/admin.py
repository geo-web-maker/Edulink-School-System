"""
This router did not exist in the pre-overhaul backend -- the old
teacher_portal had AdminDash/AdminStudents/AdminTeachers pages with
nowhere real to call. Guide S9 rule #1 applies throughout: every route
here re-checks role from the JWT, never from the fact that it's mounted
under /api/admin/*.
"""
from datetime import datetime
import re
from typing import Optional

from sqlalchemy import func
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..services.cache import cache
from ..auth import require_role, scoped_school_id
from ..database import get_session
from ..models import (
    ResultsRelease,
    School,
    Student,
    SubjectSubmission,
    StudentMark,
    Teacher,
    TeacherSubjectAssignment,
)
from ..services.grading_engine import band_for_percent, resolve_scheme_for_class
from ..services.audit import audit
from ..services.passwords import generate_temp_password, hash_password
from ..services.sms import send_sms
from ..services.clock import school_today

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/dashboard")
def dashboard(payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    totals = cache.fetch("dashboard", school_id, "totals", 300, lambda: {
        "students": db.exec(select(func.count()).select_from(Student).where(Student.school_id == school_id)).one(),
        "teachers": db.exec(select(func.count()).select_from(Teacher).where(Teacher.school_id == school_id)).one(),
    })
    student_count, teacher_count = totals["students"], totals["teachers"]
    pending = db.exec(
        select(SubjectSubmission).where(
            SubjectSubmission.school_id == school_id, SubjectSubmission.status == "submitted"
        )
    ).all()
    cards = {}
    school = db.get(School, school_id)
    from ..auth import school_module_enabled
    from ..models import AttendanceRegister, AttendanceCorrection, StaffPageAccess
    actor = db.get(Teacher, int(payload["sub"]))
    is_owner = bool(actor and actor.is_owner)
    def can_view(page):
        if is_owner: return True
        grant = db.exec(select(StaffPageAccess).where(StaffPageAccess.school_id == school_id,
            StaffPageAccess.teacher_id == int(payload["sub"]), StaffPageAccess.page == page)).first()
        return bool(grant and grant.level in {"view", "edit"})
    # Dashboard cards are an aggregation of other pages, not a way to leak
    # their counts to staff who cannot open those pages. The renewal prompt
    # is deliberately owner-only, matching the subscription page policy.
    if is_owner and school and school.access_end:
        try:
            days_left = (datetime.fromisoformat(school.access_end[:10]).date() - school_today()).days
            if days_left <= 14:
                cards["subscription_renewal"] = {"days_left": days_left, "access_end": school.access_end}
        except ValueError:
            pass
    if can_view("submissions") and school_module_enabled(db, school_id, "uneb"):
        cards["pending_submissions"] = {"count": len(pending)}
    today = school_today().isoformat()
    if school_module_enabled(db, school_id, "attendance") and can_view("attendance"):
        active_classes = {s.class_name for s in db.exec(select(Student).where(Student.school_id == school_id,
            Student.status == "active")).all()}
        registers = db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id,
            AttendanceRegister.date == today)).all()
        cards["missing_registers"] = {"count": len(active_classes - {r.class_name for r in registers})}
        open_corrections = db.exec(select(AttendanceCorrection).where(AttendanceCorrection.school_id == school_id,
            AttendanceCorrection.status == "open")).all()
        cards["open_attendance_corrections"] = {"count": len(open_corrections)}
    return {
        "student_count": student_count,
        "teacher_count": teacher_count,
        "pending_review_count": len(pending) if cards.get("pending_submissions") is not None else 0,
        "pending_review": [s.model_dump() for s in pending[:10]] if cards.get("pending_submissions") is not None else [],
        "cards": cards,
    }


# -- Students ----------------------------------------------------------------

class StudentIn(BaseModel):
    name: str
    class_name: str
    parent_phone: str
    uneb_index_number: Optional[str] = None
    year: Optional[int] = None


@router.get("/students")
def list_students(
    class_name: str = "", status: str = "", q: str = "", limit: int = 50, offset: int = 0,
    payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    query = select(Student).where(Student.school_id == school_id)
    if class_name:
        query = query.where(Student.class_name == class_name)
    if status:
        query = query.where(Student.status == status)
    if q:
        query = query.where((Student.name.ilike(f"%{q}%")) | (Student.uneb_index_number.ilike(f"%{q}%")))
    limit, offset = max(1, min(limit, 200)), max(0, offset)
    rows = db.exec(query.order_by(Student.class_name, Student.name)).all()
    total = len(rows)
    page = rows[offset:offset + limit]
    # Parent contact data is sensitive; staff with view-only student access
    # receive a masked number. The owner/edit grant is enforced server-side.
    from ..models import StaffPageAccess, Teacher
    actor = db.get(Teacher, int(payload["sub"]))
    can_see_phone = bool(actor and actor.is_owner)
    if not can_see_phone:
        access = db.exec(select(StaffPageAccess).where(StaffPageAccess.school_id == school_id,
            StaffPageAccess.teacher_id == int(payload["sub"]), StaffPageAccess.page == "students")).first()
        can_see_phone = bool(access and access.level == "edit")
    output = []
    for student in page:
        item = student.model_dump()
        if not can_see_phone:
            phone = item.get("parent_phone", "")
            item["parent_phone"] = (phone[:8] + " ••••") if len(phone) >= 8 else "••••"
        output.append(item)
    return {"students": output, "total": total, "limit": limit, "offset": offset}


@router.post("/students")
def create_student(data: StudentIn, payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    if not re.fullmatch(r"\+2567\d{8}", data.parent_phone):
        raise HTTPException(status_code=400, detail="Parent phone must be in +2567XXXXXXXX format")
    existing = db.exec(select(Student).where(Student.school_id == school_id,
        Student.name.ilike(data.name.strip()), Student.class_name == data.class_name,
        Student.parent_phone == data.parent_phone)).first()
    if existing:
        raise HTTPException(status_code=409, detail={"message": "Student already exists", "student": existing.model_dump()})
    student = Student(
        school_id=school_id, name=data.name.strip(), class_name=data.class_name,
        parent_phone=data.parent_phone, uneb_index_number=data.uneb_index_number,
        year=data.year or datetime.now().year,
    )
    db.add(student)
    db.flush()
    audit(db, school_id, payload, "student.created", str(student.id), {"name": student.name, "class_name": student.class_name}, "students")
    db.commit()
    db.refresh(student)
    return {"student": student.model_dump()}


@router.put("/students/{student_id}")
def update_student(
    student_id: int, data: StudentIn, payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id:
        raise HTTPException(status_code=404)
    if not re.fullmatch(r"\+2567\d{8}", data.parent_phone):
        raise HTTPException(status_code=400, detail="Parent phone must be in +2567XXXXXXXX format")
    before = {"name": student.name, "class_name": student.class_name, "parent_phone": student.parent_phone,
              "uneb_index_number": student.uneb_index_number}
    student.name = data.name
    student.class_name = data.class_name
    student.parent_phone = data.parent_phone
    student.uneb_index_number = data.uneb_index_number
    db.add(student)
    audit(db, school_id, payload, "student.updated", str(student_id), {"before": before, "after": {"name": student.name, "class_name": student.class_name, "parent_phone": student.parent_phone, "uneb_index_number": student.uneb_index_number}}, "students")
    db.commit()
    db.refresh(student)
    return {"student": student.model_dump()}


class StudentDeleteConfirm(BaseModel):
    confirm_name: str


@router.delete("/students/{student_id}")
def delete_student(student_id: int, data: StudentDeleteConfirm,
                   payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id:
        raise HTTPException(status_code=404)
    if data.confirm_name.strip() != student.name:
        raise HTTPException(status_code=400, detail="Type the student's full name to confirm deletion")
    from ..models import StudentComponentScore, StudentSubject, AttendanceEntry, DisciplineEntry, StudentFeeAdjustment, StudentFeeOptIn, Payment
    mark_rows = db.exec(select(StudentMark).where(StudentMark.school_id == school_id, StudentMark.student_id == student_id)).all()
    component_count = 0
    for mark in mark_rows:
        components = db.exec(select(StudentComponentScore).where(StudentComponentScore.mark_id == mark.id)).all()
        component_count += len(components)
        for component in components: db.delete(component)
        db.delete(mark)
    def remove_rows(model, where):
        rows = db.exec(select(model).where(*where)).all()
        for row in rows: db.delete(row)
        return len(rows)
    counts = {
        "marks": len(mark_rows), "component_scores": component_count,
        "subjects": remove_rows(StudentSubject, [StudentSubject.school_id == school_id, StudentSubject.student_id == student_id]),
        "attendance_entries": remove_rows(AttendanceEntry, [AttendanceEntry.school_id == school_id, AttendanceEntry.student_id == student_id]),
        "discipline_entries": remove_rows(DisciplineEntry, [DisciplineEntry.school_id == school_id, DisciplineEntry.student_id == student_id]),
        "fee_adjustments": remove_rows(StudentFeeAdjustment, [StudentFeeAdjustment.school_id == school_id, StudentFeeAdjustment.student_id == student_id]),
        "fee_opt_ins": remove_rows(StudentFeeOptIn, [StudentFeeOptIn.school_id == school_id, StudentFeeOptIn.student_id == student_id]),
        "payments": remove_rows(Payment, [Payment.school_id == school_id, Payment.student_id == student_id]),
    }
    audit(db, school_id, payload, "student.deleted", str(student_id), {"name": student.name, "removed": counts}, "students")
    db.delete(student)
    db.commit()
    return {"deleted": True, "removed": counts}


# -- Teachers ------------------------------------------------------------------
# Guide-driven redesign: admin no longer sets/knows a teacher's password.
# Creation issues a one-time temp password (SMS'd, forced change on first
# login). Admin's only lifecycle control is revoke/reactivate -- never a
# password reset -- so a compromised admin account can lock a teacher out
# but can't impersonate them (self-service reset lives in teacher_auth.py).

class TeacherIn(BaseModel):
    name: str
    subject: str
    phone: str
    can_teach: bool = True
    is_admin: bool = False
    # One-release compatibility for older admin clients. New clients send
    # the independent flags so dual-role staff can receive both app sessions.
    role: Optional[str] = None


@router.get("/teachers")
def list_teachers(payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    teachers = db.exec(select(Teacher).where(Teacher.school_id == school_id)).all()
    return {"teachers": [t.model_dump(exclude={"password_hash"}) for t in teachers]}


@router.post("/teachers")
async def create_teacher(data: TeacherIn, payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    can_teach, is_admin = data.can_teach, data.is_admin
    if data.role is not None:
        if data.role not in ("teacher", "admin"):
            raise HTTPException(status_code=400, detail="role must be teacher or admin")
        can_teach, is_admin = data.role == "teacher", data.role == "admin"
    if not can_teach and not is_admin:
        raise HTTPException(status_code=400, detail="At least one staff access role is required")
    temp_password = generate_temp_password()
    teacher = Teacher(
        school_id=school_id, name=data.name, subject=data.subject, phone=data.phone,
        can_teach=can_teach, is_admin=is_admin,
        password_hash=hash_password(temp_password), must_change_password=True, active=True,
    )
    db.add(teacher)
    db.commit()
    db.refresh(teacher)
    await send_sms(
        data.phone,
        f"Your EduLink account was created. Temporary password: {temp_password} "
        "You'll be asked to set a new password on first login.",
    )
    response = {"teacher": teacher.model_dump(exclude={"password_hash"})}
    # Local development only: lets the smoke suite exercise first-login
    # without depending on an SMS provider. Never expose this in production.
    from ..config import ENVIRONMENT
    if ENVIRONMENT == "development":
        response["dev_temp_password"] = temp_password
    return response


@router.post("/teachers/{teacher_id}/revoke")
def revoke_teacher(teacher_id: int, payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    teacher = db.get(Teacher, teacher_id)
    if not teacher or teacher.school_id != school_id:
        raise HTTPException(status_code=404)
    teacher.active = False
    db.add(teacher)
    db.commit()
    return {"message": "revoked"}


@router.post("/teachers/{teacher_id}/reactivate")
def reactivate_teacher(teacher_id: int, payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    teacher = db.get(Teacher, teacher_id)
    if not teacher or teacher.school_id != school_id:
        raise HTTPException(status_code=404)
    teacher.active = True
    db.add(teacher)
    db.commit()
    return {"message": "reactivated"}


class SubjectAssignmentIn(BaseModel):
    subject: str
    class_name: str


@router.get("/teachers/{teacher_id}/subjects")
def list_teacher_subjects(teacher_id: int, payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    rows = db.exec(
        select(TeacherSubjectAssignment).where(
            TeacherSubjectAssignment.teacher_id == teacher_id, TeacherSubjectAssignment.school_id == school_id
        )
    ).all()
    return {"assignments": [r.model_dump() for r in rows]}


@router.put("/teachers/{teacher_id}/subjects")
def set_teacher_subjects(
    teacher_id: int,
    assignments: list[SubjectAssignmentIn],
    payload=Depends(require_role("admin")),
    db: Session = Depends(get_session),
):
    """Replaces the full assignment set for this teacher -- this is the
    real access-control boundary for submit-marks/UNEB entry (guide-
    driven: Teacher.subject alone was just a display label, not scoping).
    Simplest correct semantics for a small list edited from an admin
    screen (same pattern as grading-scheme component updates)."""
    school_id = scoped_school_id(payload)
    teacher = db.get(Teacher, teacher_id)
    if not teacher or teacher.school_id != school_id:
        raise HTTPException(status_code=404)
    existing = db.exec(
        select(TeacherSubjectAssignment).where(
            TeacherSubjectAssignment.teacher_id == teacher_id, TeacherSubjectAssignment.school_id == school_id
        )
    ).all()
    for e in existing:
        db.delete(e)
    db.commit()
    for a in assignments:
        db.add(TeacherSubjectAssignment(school_id=school_id, teacher_id=teacher_id, subject=a.subject, class_name=a.class_name))
    db.commit()
    return {"message": "updated"}


# -- Submission review (guide S6: "both in the grid and again at the
#    admin review stage -- don't rely on one gate") --------------------------

class QueryPayload(BaseModel):
    message: str


@router.get("/submissions")
def list_submissions(
    status: str = "submitted", payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    query = select(SubjectSubmission).where(SubjectSubmission.school_id == school_id)
    if status:
        query = query.where(SubjectSubmission.status == status)
    subs = db.exec(query).all()
    return {"submissions": [s.model_dump() for s in subs]}


@router.get("/submissions/{submission_id}/marks")
def submission_marks(
    submission_id: int, payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    sub = db.get(SubjectSubmission, submission_id)
    if not sub or sub.school_id != school_id:
        raise HTTPException(status_code=404)
    marks = db.exec(select(StudentMark).where(StudentMark.submission_id == submission_id)).all()
    out_of_range = [m.model_dump() for m in marks if m.mark < 0 or m.mark > m.out_of]
    return {
        "submission": sub.model_dump(),
        "marks": [m.model_dump() for m in marks],
        "out_of_range": out_of_range,  # second validation gate, mirrors the grid's client-side check
    }


@router.post("/submissions/{submission_id}/approve")
def approve_submission(
    submission_id: int, payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    sub = db.get(SubjectSubmission, submission_id)
    if not sub or sub.school_id != school_id:
        raise HTTPException(status_code=404)
    sub.status = "approved"
    sub.approved_at = datetime.now().isoformat()
    sub.version += 1
    db.add(sub)
    db.commit()
    return {"message": "approved"}


@router.post("/submissions/{submission_id}/query")
def query_submission(
    submission_id: int,
    data: QueryPayload,
    payload=Depends(require_role("admin")),
    db: Session = Depends(get_session),
):
    school_id = scoped_school_id(payload)
    sub = db.get(SubjectSubmission, submission_id)
    if not sub or sub.school_id != school_id:
        raise HTTPException(status_code=404)
    sub.status = "queried"
    sub.query_message = data.message
    sub.version += 1
    db.add(sub)
    db.commit()
    return {"message": "queried"}


# -- Results release + settings ------------------------------------------------

class ReleasePayload(BaseModel):
    class_name: str
    term: str
    year: int
    published: bool = True


@router.post("/results/release")
def release_results(
    data: ReleasePayload, payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    existing = db.exec(
        select(ResultsRelease).where(
            ResultsRelease.school_id == school_id,
            ResultsRelease.class_name == data.class_name,
            ResultsRelease.term == data.term,
            ResultsRelease.year == data.year,
        )
    ).first()
    if existing and existing.published:
        if not data.published:
            raise HTTPException(status_code=403, detail="Published results cannot be withdrawn by school staff")
        return {"message": "already_published", "grading_version": existing.grading_version}
    if not existing:
        existing = ResultsRelease(school_id=school_id, class_name=data.class_name,
            term=data.term, year=data.year, published=False)
        db.add(existing); db.flush()
    if data.published:
        from ..services.results_snapshot import publish_release
        publish_release(db, existing)
    else:
        existing.published = False
        existing.published_at = None
        db.add(existing)
    audit(db, school_id, payload, "results.released" if data.published else "results.release_prepared",
        f"{data.class_name}/{data.term}/{data.year}", {"published": data.published,
        "grading_version": existing.grading_version}, "settings")
    db.commit()
    return {"message": "updated", "published": existing.published,
        "grading_version": existing.grading_version}


@router.get("/settings")
def get_settings(payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    school = db.get(School, school_id)
    return {"school": school.model_dump()}


# -- Performance analytics ----------------------------------------------------
# Guide-driven addition: one real endpoint off actual approved marks data,
# not a promised "and more" the admin can't yet see numbers for.

@router.get("/performance")
def performance_overview(
    term: str = "", year: Optional[int] = None,
    payload=Depends(require_role("admin")), db: Session = Depends(get_session),
):
    school_id = scoped_school_id(payload)
    query = select(SubjectSubmission).where(
        SubjectSubmission.school_id == school_id, SubjectSubmission.status == "approved"
    )
    if term:
        query = query.where(SubjectSubmission.term == term)
    if year:
        query = query.where(SubjectSubmission.year == year)
    submissions = db.exec(query).all()

    by_subject: dict[str, list[float]] = {}
    pass_counts: dict[str, int] = {}
    from ..services.grading_profiles import resolve_profile
    for sub in submissions:
        marks = db.exec(select(StudentMark).where(StudentMark.submission_id == sub.id)).all()
        scheme = resolve_scheme_for_class(db, school_id, sub.class_name)
        profile = resolve_profile(db, school_id, sub.class_name, sub.term, sub.year)["data"]
        pass_mark = float(profile.get("pass_mark", 50))
        for m in marks:
            pct = (m.mark / m.out_of) * 100 if m.out_of else 0
            by_subject.setdefault(sub.subject, []).append(pct)
            pass_counts[sub.subject] = pass_counts.get(sub.subject, 0) + int(pct >= pass_mark)
            if scheme:
                band = band_for_percent(db, scheme.id, round(pct, 2))
                grade_key = f"{sub.subject}:{band.label if band else 'unmapped'}"
                by_subject.setdefault("__grade_dist__:" + grade_key, []).append(1)

    subjects = sorted(k for k in by_subject if not k.startswith("__grade_dist__:"))
    out = []
    for subj in subjects:
        pcts = by_subject[subj]
        pass_count = pass_counts.get(subj, 0)
        distribution: dict[str, int] = {}
        for key, vals in by_subject.items():
            if key.startswith(f"__grade_dist__:{subj}:"):
                distribution[key.rsplit(":", 1)[-1]] = len(vals)
        out.append({
            "subject": subj,
            "average_percent": round(sum(pcts) / len(pcts), 1) if pcts else 0,
            "pass_rate_percent": round((pass_count / len(pcts)) * 100, 1) if pcts else 0,
            "entries": len(pcts),
            "grade_distribution": distribution,
        })
    return {"subjects": out}
