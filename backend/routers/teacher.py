from datetime import datetime
import json
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlmodel import Session, select

from ..services.cache import cache
from ..auth import require_role, scoped_school_id
from ..database import get_session
from ..models import Student, SubjectSubmission, StudentMark, Teacher, TeacherNote, TeacherSubjectAssignment, ClassTeacher
from ..models import StudentComponentScore, IdempotencyRecord
from ..services.cloudinary_upload import upload_note_attachment

router = APIRouter(prefix="/api/teacher", tags=["teacher"])


# -- Notes -----------------------------------------------------------------

@router.get("/notes")
def get_notes(
    share_level: str = "all",
    subject: str = "",
    payload=Depends(require_role("teacher")),
    db: Session = Depends(get_session),
):
    school_id = scoped_school_id(payload)
    query = select(TeacherNote)
    if share_level == "mine":
        query = query.where(TeacherNote.teacher_id == int(payload["sub"]))
    elif share_level == "school":
        query = query.where(TeacherNote.school_id == school_id, TeacherNote.share_level == "school")
    else:
        query = query.where(
            (TeacherNote.teacher_id == int(payload["sub"]))
            | ((TeacherNote.school_id == school_id) & (TeacherNote.share_level != "private"))
        )
    if subject:
        query = query.where(TeacherNote.subject == subject)
    notes = db.exec(query.order_by(TeacherNote.created_at.desc())).all()
    return {"notes": [n.model_dump() for n in notes]}


@router.post("/notes")
async def create_note(
    title: str = Form(...),
    content: str = Form(...),
    subject: str = Form(...),
    class_name: str = Form(...),
    share_level: str = Form("private"),
    files: List[UploadFile] = File(default=[]),
    payload=Depends(require_role("teacher")),
    db: Session = Depends(get_session),
):
    school_id = scoped_school_id(payload)
    file_urls = []
    for f in files:
        contents = await f.read()
        try:
            url = upload_note_attachment(contents, f.filename, school_id, int(payload["sub"]))
        except ValueError as e:
            # Bad extension or over the size limit.
            raise HTTPException(status_code=400, detail=str(e))
        except RuntimeError:
            # CLOUDINARY_URL isn't configured on this deploy -- a config
            # gap, not something the teacher did wrong, so this shouldn't
            # surface as an opaque 500.
            raise HTTPException(status_code=503, detail="File attachments aren't available right now. Try again without attachments, or contact your admin.")
        file_urls.append(url)
    note = TeacherNote(
        school_id=school_id,
        teacher_id=int(payload["sub"]),
        teacher_name=payload.get("teacher_name", ""),
        title=title,
        content=content,
        subject=subject,
        class_name=class_name,
        share_level=share_level,
        file_urls=",".join(file_urls),
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return {"note": note.model_dump()}


@router.put("/notes/{note_id}")
def update_note(
    note_id: int,
    title: str = Form(...),
    content: str = Form(...),
    subject: str = Form(...),
    class_name: str = Form(...),
    share_level: str = Form("private"),
    payload=Depends(require_role("teacher")),
    db: Session = Depends(get_session),
):
    note = db.get(TeacherNote, note_id)
    if not note or note.teacher_id != int(payload["sub"]):
        raise HTTPException(status_code=403)
    note.title = title
    note.content = content
    note.subject = subject
    note.class_name = class_name
    note.share_level = share_level
    db.add(note)
    db.commit()
    db.refresh(note)
    return {"note": note.model_dump()}


@router.post("/notes/{note_id}/save")
def save_note_to_mine(
    note_id: int, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    original = db.get(TeacherNote, note_id)
    if not original or original.school_id != school_id:
        # Security fix: without the school_id check, a teacher at School A
        # who guessed/enumerated a note_id belonging to School B could
        # copy that school's private note content into their own account
        # -- a cross-tenant data leak. Same 404 either way so this also
        # doesn't confirm whether a given note_id exists at all.
        raise HTTPException(status_code=404)
    copy = TeacherNote(
        school_id=school_id,
        teacher_id=int(payload["sub"]),
        teacher_name=payload.get("teacher_name", ""),
        title=f"[Saved] {original.title}",
        content=original.content,
        subject=original.subject,
        class_name=original.class_name,
        share_level="private",
        file_urls=original.file_urls,
    )
    db.add(copy)
    db.commit()
    return {"message": "Saved to your notes"}


# -- Marks entry -------------------------------------------------------------
# Guide S6: paste / file-upload / direct-typing all feed this ONE endpoint.
# The frontend grid (routes/teacher/Marks.jsx) normalizes all three input
# paths into the same `marks: [{student_id, mark}]` payload before calling
# this -- there is deliberately no separate "paste" or "upload" endpoint.

class MarkEntry(BaseModel):
    student_id: int
    mark: Optional[int] = None
    out_of: int = 100
    components: Optional[dict[str, Optional[float]]] = None


class SubmitMarks(BaseModel):
    class_name: str
    term: str
    year: int
    marks: List[MarkEntry]
    comment: str = ""
    subject: Optional[str] = None
    status: str = "submitted"  # draft | submitted
    base_version: Optional[int] = None
    client_id: Optional[str] = None


def _round_half_up(value: float, decimals: int = 0) -> float:
    from decimal import Decimal, ROUND_HALF_UP
    quantum = Decimal("1").scaleb(-decimals)
    return float(Decimal(str(value)).quantize(quantum, rounding=ROUND_HALF_UP))


def _teacher_mark_assignments(db: Session, school_id: int, teacher_id: int) -> list[dict]:
    assignments = db.exec(select(TeacherSubjectAssignment).where(
        TeacherSubjectAssignment.school_id == school_id,
        TeacherSubjectAssignment.teacher_id == teacher_id)).all()
    if assignments:
        return [{"class_name": row.class_name, "subject": row.subject} for row in assignments]
    teacher = db.get(Teacher, teacher_id)
    class_roles = db.exec(select(ClassTeacher).where(
        ClassTeacher.school_id == school_id, ClassTeacher.teacher_id == teacher_id)).all()
    if teacher and teacher.subject:
        return [{"class_name": row.class_name, "subject": teacher.subject} for row in class_roles]
    return []


def _assert_mark_assignment(db: Session, school_id: int, teacher_id: int, class_name: str, subject: str) -> None:
    allowed = _teacher_mark_assignments(db, school_id, teacher_id)
    if not any(row["class_name"] == class_name and row["subject"] == subject for row in allowed):
        raise HTTPException(status_code=403, detail="You are not assigned to this subject and class")


@router.get("/marks-assignments")
def marks_assignments(payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    return {"assignments": _teacher_mark_assignments(db, scoped_school_id(payload), int(payload["sub"]))}


@router.get("/marks-sheet")
def marks_sheet(class_name: str, subject: str, term: str, year: int,
                payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    from ..services.grading_profiles import resolve_profile
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    _assert_mark_assignment(db, school_id, teacher_id, class_name, subject)
    students = db.exec(select(Student).where(Student.school_id == school_id,
        Student.class_name == class_name, Student.status == "active").order_by(Student.name)).all()
    submission = db.exec(select(SubjectSubmission).where(
        SubjectSubmission.school_id == school_id, SubjectSubmission.teacher_id == teacher_id,
        SubjectSubmission.class_name == class_name, SubjectSubmission.subject == subject,
        SubjectSubmission.term == term, SubjectSubmission.year == year)).first()
    resolved = resolve_profile(db, school_id, class_name, term, year)
    components = resolved["data"].get("components", [])
    result = []
    entered = 0
    for student in students:
        mark = db.exec(select(StudentMark).where(StudentMark.school_id == school_id,
            StudentMark.student_id == student.id, StudentMark.submission_id == (submission.id if submission else -1))).first()
        scores = {}
        for component in components:
            score = db.exec(select(StudentComponentScore).where(
                StudentComponentScore.school_id == school_id, StudentComponentScore.mark_id == (mark.id if mark else -1),
                StudentComponentScore.component_name == component["name"])).first()
            scores[component["name"]] = score.score if score else None
        complete = bool(components) and all(scores.get(c["name"]) is not None for c in components)
        if not components:
            complete = bool(mark)
        entered += int(complete)
        result.append({"id": student.id, "name": student.name, "index_number": student.uneb_index_number,
                       "scores": scores, "mark": mark.mark if mark else None, "version": mark.version if mark else 0})
    return {"submission_id": submission.id if submission else None, "status": submission.status if submission else "new",
            "version": submission.version if submission else 0, "components": components,
            "students": result, "entered": entered, "total": len(students)}


@router.post("/submit-marks")
def submit_marks(
    data: SubmitMarks,
    payload=Depends(require_role("teacher")),
    db: Session = Depends(get_session),
):
    from ..services.grading_profiles import resolve_profile
    school_id = scoped_school_id(payload)
    teacher_id = int(payload["sub"])
    teacher = db.get(Teacher, teacher_id)
    if not teacher or data.status not in {"draft", "submitted"}:
        raise HTTPException(status_code=400, detail="Invalid submission")
    if data.client_id:
        prior = db.exec(select(IdempotencyRecord).where(IdempotencyRecord.school_id == school_id,
            IdempotencyRecord.client_id == data.client_id)).first()
        if prior:
            if prior.kind != "marks.submit": raise HTTPException(status_code=409, detail="client_id already used for another operation")
            return json.loads(prior.result_json)

    assignments = _teacher_mark_assignments(db, school_id, teacher_id)
    matches = [row for row in assignments if row["class_name"] == data.class_name and
               (not data.subject or row["subject"] == data.subject)]
    if not matches:
        raise HTTPException(status_code=403, detail="You are not assigned to this class and subject")
    subjects = {row["subject"] for row in matches}
    if len(subjects) > 1 and not data.subject:
        raise HTTPException(status_code=400, detail="Specify the subject for this class")
    subject = data.subject or matches[0]["subject"]
    _assert_mark_assignment(db, school_id, teacher_id, data.class_name, subject)

    existing = db.exec(select(SubjectSubmission).where(
        SubjectSubmission.school_id == school_id, SubjectSubmission.teacher_id == teacher_id,
        SubjectSubmission.class_name == data.class_name, SubjectSubmission.subject == subject,
        SubjectSubmission.term == data.term, SubjectSubmission.year == data.year)).first()
    if existing and existing.status == "approved":
        raise HTTPException(status_code=400, detail="Already approved, cannot edit")
    if existing and data.base_version is not None and existing.version != data.base_version:
        raise HTTPException(status_code=409, detail={"message": "Submission changed since your last sync", "current_version": existing.version})

    resolved = resolve_profile(db, school_id, data.class_name, data.term, data.year)
    components = resolved["data"].get("components", [])
    if not existing:
        submission = SubjectSubmission(school_id=school_id, teacher_id=teacher_id, subject=subject,
            class_name=data.class_name, term=data.term, year=data.year, status="draft", version=0)
        db.add(submission); db.flush()
    else:
        submission = existing

    active_students = db.exec(select(Student).where(Student.school_id == school_id,
        Student.class_name == data.class_name, Student.status == "active")).all()
    allowed_student_ids = {s.id for s in active_students}
    entries = {entry.student_id: entry for entry in data.marks}
    if len(entries) != len(data.marks):
        raise HTTPException(status_code=400, detail="Each student may appear only once in a marks submission")
    for student_id in entries:
        if student_id not in allowed_student_ids:
            raise HTTPException(status_code=400, detail=f"Student {student_id} is not an active student in this class")

    missing_students = []
    for student in active_students:
        entry = entries.get(student.id)
        mark = db.exec(select(StudentMark).where(StudentMark.submission_id == submission.id,
            StudentMark.student_id == student.id, StudentMark.school_id == school_id)).first()
        if entry and entry.components is not None:
            if not components:
                raise HTTPException(status_code=400, detail="No components are configured in the grading profile")
            allowed_names = {component["name"] for component in components}
            unknown = set(entry.components) - allowed_names
            if unknown: raise HTTPException(status_code=400, detail=f"Unknown component: {sorted(unknown)[0]}")
            weighted = 0.0; complete = True
            for component in components:
                name = component["name"]; score = entry.components.get(name)
                maximum = float(component["max_score"])
                if score is None:
                    complete = False
                else:
                    score = float(score)
                    if score < 0 or score > maximum:
                        raise HTTPException(status_code=400, detail=f"{student.name}: {name} must be between 0 and {maximum:g}")
                    if not component.get("standalone"):
                        weighted += (score / maximum) * float(component["weight_percent"])
                existing_score = db.exec(select(StudentComponentScore).where(
                    StudentComponentScore.school_id == school_id,
                    StudentComponentScore.mark_id == (mark.id if mark else -1),
                    StudentComponentScore.component_name == name)).first()
                if mark:
                    if existing_score:
                        existing_score.score = score; existing_score.max_score = maximum
                        existing_score.version += 1; existing_score.updated_at = datetime.utcnow().isoformat() + "Z"; db.add(existing_score)
                    else:
                        db.add(StudentComponentScore(school_id=school_id, mark_id=mark.id,
                            component_name=name, score=score, max_score=maximum))
            if not mark:
                mark = StudentMark(school_id=school_id, submission_id=submission.id, student_id=student.id,
                                   mark=_round_half_up(weighted) if complete else 0, out_of=100)
                db.add(mark); db.flush()
                for component in components:
                    name = component["name"]
                    if name in entry.components:
                        db.add(StudentComponentScore(school_id=school_id, mark_id=mark.id,
                            component_name=name, score=entry.components[name], max_score=float(component["max_score"])))
            else:
                mark.mark = _round_half_up(weighted) if complete else 0; mark.out_of = 100
                mark.updated_at = datetime.utcnow().isoformat() + "Z"; mark.version += 1; db.add(mark)
            if not complete: missing_students.append(student.name)
        elif entry and entry.mark is not None:
            if entry.mark < 0 or entry.mark > 100 or entry.out_of <= 0:
                raise HTTPException(status_code=400, detail=f"{student.name}: mark must be between 0 and 100")
            if not mark:
                mark = StudentMark(school_id=school_id, submission_id=submission.id, student_id=student.id, mark=entry.mark, out_of=entry.out_of)
            else:
                mark.mark = entry.mark; mark.out_of = entry.out_of; mark.version += 1; mark.updated_at = datetime.utcnow().isoformat() + "Z"
            db.add(mark)
        elif components:
            scores = db.exec(select(StudentComponentScore).where(
                StudentComponentScore.school_id == school_id, StudentComponentScore.mark_id == (mark.id if mark else -1))).all() if mark else []
            available = {score.component_name: score.score for score in scores}
            if not all(available.get(component["name"]) is not None for component in components):
                missing_students.append(student.name)

    if data.status == "submitted" and components and missing_students:
        raise HTTPException(status_code=400, detail={"message": "Complete every component before submitting", "students": sorted(set(missing_students))})
    submission.status = data.status
    submission.teacher_comment = data.comment
    submission.submitted_at = datetime.utcnow().isoformat() + "Z" if data.status == "submitted" else None
    submission.updated_at = datetime.utcnow().isoformat() + "Z"
    submission.version += 1
    db.add(submission)
    result = {"message": "Marks saved as draft" if data.status == "draft" else "Marks submitted for review",
              "submission_id": submission.id, "version": submission.version, "status": submission.status}
    if data.client_id:
        db.add(IdempotencyRecord(school_id=school_id, client_id=data.client_id, kind="marks.submit", result_json=json.dumps(result)))
    db.commit()
    return result


@router.get("/students/{class_name}")
def get_class_students(
    class_name: str, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    if not any(row["class_name"] == class_name for row in _teacher_mark_assignments(db, school_id, int(payload["sub"]))):
        raise HTTPException(status_code=403, detail="You are not assigned to this class")
    def load():
        students = db.exec(select(Student).where(Student.school_id == school_id,
            Student.class_name == class_name, Student.status == "active")).all()
        return [s.model_dump() for s in students]

    # The assignment check above runs on every request; only the list is cached.
    return {"students": cache.fetch("classes", school_id, class_name, 3600, load)}


@router.get("/submission-status")
def my_submission_status(
    term: str = "Term 1",
    year: int = None,
    payload=Depends(require_role("teacher")),
    db: Session = Depends(get_session),
):
    year = year or datetime.now().year
    subs = db.exec(
        select(SubjectSubmission).where(
            SubjectSubmission.school_id == scoped_school_id(payload),
            SubjectSubmission.teacher_id == int(payload["sub"]),
            SubjectSubmission.term == term,
            SubjectSubmission.year == year,
        )
    ).all()
    return {"submissions": [s.model_dump() for s in subs]}
