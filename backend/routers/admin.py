"""
This router did not exist in the pre-overhaul backend -- the old
teacher_portal had AdminDash/AdminStudents/AdminTeachers pages with
nowhere real to call. Guide S9 rule #1 applies throughout: every route
here re-checks role from the JWT, never from the fact that it's mounted
under /api/admin/*.
"""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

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
from ..services.passwords import generate_temp_password, hash_password
from ..services.sms import send_sms

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/dashboard")
def dashboard(payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    student_count = len(db.exec(select(Student).where(Student.school_id == school_id)).all())
    teacher_count = len(db.exec(select(Teacher).where(Teacher.school_id == school_id)).all())
    pending = db.exec(
        select(SubjectSubmission).where(
            SubjectSubmission.school_id == school_id, SubjectSubmission.status == "submitted"
        )
    ).all()
    return {
        "student_count": student_count,
        "teacher_count": teacher_count,
        "pending_review_count": len(pending),
        "pending_review": [s.model_dump() for s in pending[:10]],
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
    class_name: str = "", payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    query = select(Student).where(Student.school_id == school_id)
    if class_name:
        query = query.where(Student.class_name == class_name)
    students = db.exec(query).all()
    return {"students": [s.model_dump() for s in students]}


@router.post("/students")
def create_student(data: StudentIn, payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    student = Student(
        school_id=school_id,
        name=data.name,
        class_name=data.class_name,
        parent_phone=data.parent_phone,
        uneb_index_number=data.uneb_index_number,
        year=data.year or datetime.now().year,
    )
    db.add(student)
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
    student.name = data.name
    student.class_name = data.class_name
    student.parent_phone = data.parent_phone
    student.uneb_index_number = data.uneb_index_number
    db.add(student)
    db.commit()
    db.refresh(student)
    return {"student": student.model_dump()}


@router.delete("/students/{student_id}")
def delete_student(student_id: int, payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id:
        raise HTTPException(status_code=404)
    db.delete(student)
    db.commit()
    return {"message": "deleted"}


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
    role: str = "teacher"


@router.get("/teachers")
def list_teachers(payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    teachers = db.exec(select(Teacher).where(Teacher.school_id == school_id)).all()
    return {"teachers": [t.model_dump(exclude={"password_hash"}) for t in teachers]}


@router.post("/teachers")
async def create_teacher(data: TeacherIn, payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    if data.role not in ("teacher", "admin"):
        raise HTTPException(status_code=400, detail="role must be teacher or admin")
    temp_password = generate_temp_password()
    teacher = Teacher(
        school_id=school_id, name=data.name, subject=data.subject, phone=data.phone, role=data.role,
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
    return {"teacher": teacher.model_dump(exclude={"password_hash"})}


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
    if existing:
        existing.published = data.published
        existing.published_at = datetime.now().isoformat() if data.published else None
        db.add(existing)
    else:
        db.add(
            ResultsRelease(
                school_id=school_id,
                class_name=data.class_name,
                term=data.term,
                year=data.year,
                published=data.published,
                published_at=datetime.now().isoformat() if data.published else None,
            )
        )
    db.commit()
    return {"message": "updated"}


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
    for sub in submissions:
        marks = db.exec(select(StudentMark).where(StudentMark.submission_id == sub.id)).all()
        scheme = resolve_scheme_for_class(db, school_id, sub.class_name)
        for m in marks:
            pct = (m.mark / m.out_of) * 100 if m.out_of else 0
            by_subject.setdefault(sub.subject, []).append(pct)
            if scheme:
                band = band_for_percent(db, scheme.id, round(pct, 2))
                grade_key = f"{sub.subject}:{band.label if band else 'unmapped'}"
                by_subject.setdefault("__grade_dist__:" + grade_key, []).append(1)

    subjects = sorted(k for k in by_subject if not k.startswith("__grade_dist__:"))
    out = []
    for subj in subjects:
        pcts = by_subject[subj]
        pass_count = sum(1 for p in pcts if p >= 50)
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
