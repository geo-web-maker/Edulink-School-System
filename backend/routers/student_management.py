"""M03 student lifecycle, imports, promotions and optional-subject rules."""
from datetime import datetime
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import require_page, scoped_school_id
from ..database import get_session
from ..models import Student, StudentSubject
from ..services.audit import audit
from .grading_profiles import resolve_profile

router = APIRouter(prefix="/api/admin/students", tags=["student management"])
PHONE_RE = re.compile(r"^\+2567\d{8}$")


class StatusIn(BaseModel):
    status: str
    note: str = ""


class ImportRows(BaseModel):
    rows: list[dict]
    allow_warnings: bool = False


class PromoteIn(BaseModel):
    from_class: str
    to_class: str
    student_ids: list[int] | None = None
    year: int


class SubjectsIn(BaseModel):
    subjects: list[str]
    year: int


def _student_row(row: dict):
    warnings = []
    name = str(row.get("name", "")).strip()
    class_name = str(row.get("class_name", "")).strip()
    phone = str(row.get("parent_phone", "")).strip()
    if not name: warnings.append("Name is required")
    if not class_name: warnings.append("Class is required")
    if not PHONE_RE.fullmatch(phone): warnings.append("Parent phone must be +2567XXXXXXXX")
    return {"name": name, "class_name": class_name, "parent_phone": phone,
            "uneb_index_number": str(row.get("uneb_index", row.get("uneb_index_number", ""))).strip() or None,
            "warnings": warnings}


@router.post("/{student_id}/status")
def change_status(student_id: int, data: StatusIn, payload=Depends(require_page("students", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    if data.status not in {"active", "expelled", "graduated", "withdrawn"}:
        raise HTTPException(status_code=400, detail="Status must be active, expelled, graduated or withdrawn")
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id:
        raise HTTPException(status_code=404)
    before = {"status": student.status, "class_name": student.class_name}
    student.status, student.status_changed_at, student.status_note = data.status, datetime.utcnow().isoformat() + "Z", data.note.strip()
    db.add(student)
    audit(db, school_id, payload, "student.status", str(student_id), {"before": before, "after": {"status": student.status, "note": student.status_note}}, "students")
    db.commit()
    db.refresh(student)
    return {"student": student.model_dump(), "effects": "The student is removed from active class lists and new marks and attendance registers, while past marks and released reports remain available to the parent."}


@router.post("/import-preview")
def import_preview(data: ImportRows, payload=Depends(require_page("students", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    existing_classes = {s.class_name for s in db.exec(select(Student).where(Student.school_id == school_id)).all()}
    result = []
    for index, raw in enumerate(data.rows):
        row = _student_row(raw)
        existing = db.exec(select(Student).where(Student.school_id == school_id,
            Student.name.ilike(row["name"]), Student.class_name == row["class_name"],
            Student.parent_phone == row["parent_phone"])).first() if row["name"] and row["class_name"] and row["parent_phone"] else None
        if existing: row["warnings"].append(f"Duplicate of student #{existing.id}")
        if existing_classes and row["class_name"] not in existing_classes: row["warnings"].append("Unknown class")
        row["row"] = index + 1
        row["status"] = "ready" if not row["warnings"] else "warning"
        result.append(row)
    return {"rows": result, "ready": sum(r["status"] == "ready" for r in result),
            "warnings": sum(r["status"] == "warning" for r in result)}


@router.post("/import")
def import_students(data: ImportRows, payload=Depends(require_page("students", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    existing_classes = {s.class_name for s in db.exec(select(Student).where(Student.school_id == school_id)).all()}
    created, skipped = [], []
    for index, raw in enumerate(data.rows):
        row = _student_row(raw)
        existing = db.exec(select(Student).where(Student.school_id == school_id,
            Student.name.ilike(row["name"]), Student.class_name == row["class_name"],
            Student.parent_phone == row["parent_phone"])).first() if row["name"] and row["class_name"] and row["parent_phone"] else None
        if existing: row["warnings"].append("Duplicate student")
        if existing_classes and row["class_name"] not in existing_classes: row["warnings"].append("Unknown class")
        if row["warnings"] and not data.allow_warnings:
            skipped.append({"row": index + 1, "name": row["name"], "reasons": row["warnings"]}); continue
        if row["warnings"] and data.allow_warnings and any("required" in w or "Parent phone" in w or "Duplicate" in w for w in row["warnings"]):
            skipped.append({"row": index + 1, "name": row["name"], "reasons": row["warnings"]}); continue
        student = Student(school_id=school_id, name=row["name"], class_name=row["class_name"],
                          parent_phone=row["parent_phone"], uneb_index_number=row["uneb_index_number"])
        db.add(student); db.flush(); created.append(student.id); existing_classes.add(row["class_name"])
    if created:
        audit(db, school_id, payload, "student.imported", "bulk", {"created_ids": created, "skipped": skipped}, "students")
    db.commit()
    return {"created": len(created), "student_ids": created, "skipped": skipped}


@router.post("/promote/preview")
def promote_preview(data: PromoteIn, payload=Depends(require_page("students", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    query = select(Student).where(Student.school_id == school_id, Student.class_name == data.from_class, Student.status == "active")
    if data.student_ids is not None: query = query.where(Student.id.in_(data.student_ids))
    rows = db.exec(query.order_by(Student.name)).all()
    return {"count": len(rows), "students": [{"id": s.id, "name": s.name, "from_class": s.class_name, "to_class": data.to_class} for s in rows]}


@router.post("/promote")
def promote(data: PromoteIn, payload=Depends(require_page("students", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    query = select(Student).where(Student.school_id == school_id, Student.class_name == data.from_class, Student.status == "active")
    if data.student_ids is not None: query = query.where(Student.id.in_(data.student_ids))
    rows = db.exec(query).all()
    moved = []
    for student in rows:
        before = student.class_name; student.class_name = data.to_class; student.year = data.year
        db.add(student); moved.append({"id": student.id, "from": before, "to": data.to_class})
    audit(db, school_id, payload, "student.promoted", data.from_class, {"to_class": data.to_class, "year": data.year, "students": moved}, "students")
    db.commit()
    return {"promoted": len(moved), "students": moved}


@router.get("/{student_id}/subjects")
def get_subjects(student_id: int, year: int, payload=Depends(require_page("students", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id: raise HTTPException(status_code=404)
    rows = db.exec(select(StudentSubject).where(StudentSubject.school_id == school_id,
        StudentSubject.student_id == student_id, StudentSubject.year == year)).all()
    return {"student_id": student_id, "year": year, "optional_subjects": [r.subject for r in rows]}


@router.put("/{student_id}/subjects")
def set_subjects(student_id: int, data: SubjectsIn, payload=Depends(require_page("students", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    student = db.get(Student, student_id)
    if not student or student.school_id != school_id: raise HTTPException(status_code=404)
    rules = resolve_profile(db, school_id, student.class_name, None, data.year)["data"].get("subject_rules", {})
    cap = int(rules.get("optional_cap", rules.get("max_optional", 99))) if isinstance(rules, dict) else 99
    unique = list(dict.fromkeys(s.strip() for s in data.subjects if s.strip()))
    if len(unique) > cap: raise HTTPException(status_code=400, detail=f"Optional subject cap is {cap}")
    existing = db.exec(select(StudentSubject).where(StudentSubject.school_id == school_id,
        StudentSubject.student_id == student_id, StudentSubject.year == data.year)).all()
    for row in existing: db.delete(row)
    for subject in unique: db.add(StudentSubject(school_id=school_id, student_id=student_id, subject=subject, year=data.year))
    audit(db, school_id, payload, "student.subjects.updated", str(student_id), {"subjects": unique, "year": data.year}, "students")
    db.commit()
    return {"optional_subjects": unique}
