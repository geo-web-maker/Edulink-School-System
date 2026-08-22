from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import require_role, scoped_school_id
from ..database import get_session
from ..models import Student, SubjectSubmission, StudentMark, Teacher, TeacherNote, TeacherSubjectAssignment
from ..services.cloudinary_upload import upload_note_attachment

router = APIRouter(prefix="/api/teacher", tags=["teacher"])


# -- Notes -----------------------------------------------------------------

@router.get("/notes")
def get_notes(
    share_level: str = "all",
    subject: str = "",
    payload=Depends(require_role("teacher", "admin")),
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
    payload=Depends(require_role("teacher", "admin")),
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
    payload=Depends(require_role("teacher", "admin")),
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
    note_id: int, payload=Depends(require_role("teacher", "admin")), db: Session = Depends(get_session)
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
    mark: int
    out_of: int = 100


class SubmitMarks(BaseModel):
    class_name: str
    term: str
    year: int
    marks: List[MarkEntry]
    comment: str = ""
    # Sync support (guide S4): the client sends back the `version` it last
    # saw for this submission so the server can detect a conflicting
    # offline-queued edit rather than silently overwriting it.
    base_version: Optional[int] = None


@router.post("/submit-marks")
def submit_marks(
    data: SubmitMarks,
    payload=Depends(require_role("teacher")),
    db: Session = Depends(get_session),
):
    school_id = scoped_school_id(payload)
    teacher = db.get(Teacher, int(payload["sub"]))

    # Guide-driven access control: if this teacher has any subject
    # assignments on record, they may only submit for an assigned
    # (subject, class) pair -- not just "any class, my display subject".
    # No assignments on record at all = not yet configured by admin;
    # falls back to the old teacher.subject-only behavior rather than
    # locking every teacher out the moment this feature ships.
    assignments = db.exec(
        select(TeacherSubjectAssignment).where(TeacherSubjectAssignment.teacher_id == teacher.id)
    ).all()
    if assignments:
        match = next((a for a in assignments if a.class_name == data.class_name), None)
        if not match:
            raise HTTPException(status_code=403, detail="You are not assigned to this class")
        subject = match.subject
    else:
        subject = teacher.subject

    existing = db.exec(
        select(SubjectSubmission).where(
            SubjectSubmission.teacher_id == teacher.id,
            SubjectSubmission.class_name == data.class_name,
            SubjectSubmission.term == data.term,
            SubjectSubmission.year == data.year,
        )
    ).first()
    if existing and existing.status == "approved":
        raise HTTPException(status_code=400, detail="Already approved, cannot edit")

    if existing and data.base_version is not None and existing.version != data.base_version:
        # Optimistic-locking conflict: an offline-queued edit is stale
        # against what the server now has. Surface it to the client's
        # sync layer (lib/sync.js) instead of blindly overwriting.
        raise HTTPException(
            status_code=409,
            detail={"message": "Submission changed since your last sync", "current_version": existing.version},
        )

    if not existing:
        sub = SubjectSubmission(
            school_id=school_id,
            teacher_id=teacher.id,
            subject=subject,
            class_name=data.class_name,
            term=data.term,
            year=data.year,
            status="submitted",
            teacher_comment=data.comment,
            submitted_at=datetime.now().isoformat(),
            version=1,
        )
        db.add(sub)
        db.commit()
        db.refresh(sub)
    else:
        existing.status = "submitted"
        existing.teacher_comment = data.comment
        existing.submitted_at = datetime.now().isoformat()
        existing.updated_at = datetime.now().isoformat()
        existing.version += 1
        db.add(existing)
        db.commit()
        db.refresh(existing)
        sub = existing

    for entry in data.marks:
        mark = db.exec(
            select(StudentMark).where(
                StudentMark.submission_id == sub.id, StudentMark.student_id == entry.student_id
            )
        ).first()
        if mark:
            mark.mark = entry.mark
            mark.out_of = entry.out_of
            mark.updated_at = datetime.now().isoformat()
            mark.version += 1
        else:
            mark = StudentMark(
                submission_id=sub.id,
                student_id=entry.student_id,
                school_id=school_id,
                mark=entry.mark,
                out_of=entry.out_of,
            )
        db.add(mark)
    db.commit()
    return {"message": "Marks submitted for review", "submission_id": sub.id, "version": sub.version}


@router.get("/students/{class_name}")
def get_class_students(
    class_name: str, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    students = db.exec(
        select(Student).where(Student.school_id == school_id, Student.class_name == class_name)
    ).all()
    return {"students": [s.model_dump() for s in students]}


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
            SubjectSubmission.teacher_id == int(payload["sub"]),
            SubjectSubmission.term == term,
            SubjectSubmission.year == year,
        )
    ).all()
    return {"submissions": [s.model_dump() for s in subs]}
