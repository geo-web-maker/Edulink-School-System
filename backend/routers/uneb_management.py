"""M05 UNEB candidate assignment, readiness and deliberately blocked exporter."""
from fastapi import APIRouter, Depends, HTTPException
import math
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import require_page, require_role, scoped_school_id
from ..database import get_session
from ..models import Student, UnebCandidateSubject, SubjectAchievement, ActivityOfIntegration, ProjectPlanning, ProjectImplementation, TeacherSubjectAssignment
from ..services.audit import audit

router = APIRouter(tags=["UNEB readiness"])
CANDIDATE_PREFIXES = ("S3", "S4", "S6")
COMPONENTS = [
    ("achievement", SubjectAchievement),
    ("integration_activity", ActivityOfIntegration),
    ("project_planning", ProjectPlanning),
    ("project_implementation", ProjectImplementation),
]


class CandidateAssignment(BaseModel):
    class_name: str
    year: int
    assignments: list[dict]


@router.get("/api/admin/uneb/readiness")
def readiness(class_name: str = "", year: int = 0, term: str = "Term 1", payload=Depends(require_page("submissions", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    query = select(Student).where(Student.school_id == school_id, Student.status == "active")
    if class_name and not class_name.upper().startswith(CANDIDATE_PREFIXES):
        return {"class_name": class_name, "year": year or None, "candidate_count": 0,
                "completed_components": 0, "required_components": 0, "progress_percent": 0,
                "candidates": [], "blockers": [], "missing_index": [],
                "message": "Only S3, S4 and S6 are UNEB candidate classes"}
    if class_name: query = query.where(Student.class_name == class_name)
    else:
        query = query.where(Student.class_name.startswith("S3") | Student.class_name.startswith("S4") | Student.class_name.startswith("S6"))
    if year: query = query.where(Student.year == year)
    students = db.exec(query.order_by(Student.class_name, Student.name)).all()
    candidates = []
    blockers = []
    completed = 0
    expected = 0
    for student in students:
        subject_rows = db.exec(select(UnebCandidateSubject).where(
            UnebCandidateSubject.school_id == school_id, UnebCandidateSubject.student_id == student.id,
            UnebCandidateSubject.year == (year or student.year))).all()
        for assignment in subject_rows:
            missing = []
            for key, model in COMPONENTS:
                record = db.exec(select(model).where(model.school_id == school_id, model.student_id == student.id,
                    model.subject == assignment.subject, model.year == (year or student.year))).first()
                if not record or record.score is None: missing.append(key)
            expected += 4; completed += 4 - len(missing)
            item = {"student_id": student.id, "student": student.name, "class_name": student.class_name,
                    "index_number": student.uneb_index_number, "subject": assignment.subject,
                    "missing": missing, "complete": not missing}
            candidates.append(item)
            if missing: blockers.append(item)
    missing_index = [{"student_id": s.id, "student": s.name, "class_name": s.class_name, "reason": "UNEB index number missing"}
                     for s in students if not s.uneb_index_number]
    return {"class_name": class_name or None, "term": term, "year": year or None, "candidate_count": len(candidates),
            "completed_components": completed, "required_components": expected,
            "progress_percent": round(100 * completed / expected, 1) if expected else 0,
            "candidates": candidates, "blockers": blockers, "missing_index": missing_index}


@router.get("/api/admin/uneb/candidates")
def get_candidates(class_name: str, year: int, payload=Depends(require_page("submissions", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    if not class_name.upper().startswith(CANDIDATE_PREFIXES):
        return {"students": [], "message": "Only S3, S4 and S6 are UNEB candidate classes"}
    students = db.exec(select(Student).where(Student.school_id == school_id,
        Student.class_name == class_name, Student.status == "active")).all()
    result = []
    for student in students:
        rows = db.exec(select(UnebCandidateSubject).where(UnebCandidateSubject.school_id == school_id,
            UnebCandidateSubject.student_id == student.id, UnebCandidateSubject.year == year)).all()
        result.append({"student_id": student.id, "name": student.name, "index_number": student.uneb_index_number,
                       "subjects": [r.subject for r in rows], "blocked": not bool(student.uneb_index_number)})
    return {"students": result}


@router.put("/api/admin/uneb/candidates")
def put_candidates(data: CandidateAssignment, payload=Depends(require_page("submissions", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    if not data.class_name.upper().startswith(CANDIDATE_PREFIXES):
        raise HTTPException(status_code=400, detail="Only S3, S4 and S6 are UNEB candidate classes")
    changed = 0
    for assignment in data.assignments:
        student_id = int(assignment.get("student_id", 0))
        student = db.get(Student, student_id)
        if not student or student.school_id != school_id or student.class_name != data.class_name:
            raise HTTPException(status_code=404, detail=f"Student {student_id} not found in this class")
        if not student.uneb_index_number:
            raise HTTPException(status_code=400, detail=f"{student.name} needs a UNEB index number first")
        subjects = list(dict.fromkeys(str(s).strip() for s in assignment.get("subjects", []) if str(s).strip()))
        existing = db.exec(select(UnebCandidateSubject).where(UnebCandidateSubject.school_id == school_id,
            UnebCandidateSubject.student_id == student_id, UnebCandidateSubject.year == data.year)).all()
        for row in existing: db.delete(row)
        for subject in subjects:
            db.add(UnebCandidateSubject(school_id=school_id, student_id=student_id, subject=subject, year=data.year)); changed += 1
    audit(db, school_id, payload, "uneb.candidates.updated", data.class_name, {"year": data.year, "assignments": len(data.assignments)}, "other")
    db.commit()
    return {"updated_subject_assignments": changed}


@router.post("/api/admin/uneb/export")
def export_uneb(payload=Depends(require_page("submissions", "edit"))):
    raise HTTPException(status_code=501, detail="template_not_loaded")


@router.get("/api/teacher/uneb/subjects")
def teacher_uneb_subjects(payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    assignments = db.exec(select(TeacherSubjectAssignment).where(
        TeacherSubjectAssignment.school_id == school_id, TeacherSubjectAssignment.teacher_id == teacher_id)).all()
    items = []
    for assignment in assignments:
        if not assignment.class_name.upper().startswith(CANDIDATE_PREFIXES): continue
        students = db.exec(select(Student.id).where(Student.school_id == school_id,
            Student.class_name == assignment.class_name, Student.status == "active")).all()
        student_ids = [row[0] if isinstance(row, tuple) else row for row in students]
        candidates = db.exec(select(UnebCandidateSubject).where(UnebCandidateSubject.school_id == school_id,
            UnebCandidateSubject.subject == assignment.subject,
            UnebCandidateSubject.student_id.in_(student_ids or [-1]))).all()
        items.append({"class_name": assignment.class_name, "subject": assignment.subject,
                      "candidate_count": len(candidates)})
    return {"subjects": items}


class TeacherComponentScoreIn(BaseModel):
    student_id: int
    class_name: str
    subject: str
    term: str
    year: int
    component: str
    score: float | None = None
    deadline: str | None = None


@router.get("/api/teacher/uneb/readiness")
def teacher_uneb_readiness(class_name: str, subject: str, term: str, year: int,
                           payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    assignment = db.exec(select(TeacherSubjectAssignment).where(
        TeacherSubjectAssignment.school_id == school_id,
        TeacherSubjectAssignment.teacher_id == teacher_id,
        TeacherSubjectAssignment.class_name == class_name,
        TeacherSubjectAssignment.subject == subject)).first()
    if not assignment:
        raise HTTPException(status_code=403, detail="You are not assigned to this candidate subject and class")
    if not class_name.upper().startswith(CANDIDATE_PREFIXES):
        raise HTTPException(status_code=400, detail="Only S3, S4 and S6 are UNEB candidate classes")
    students = db.exec(select(Student).where(Student.school_id == school_id,
        Student.class_name == class_name, Student.status == "active")).all()
    rows = []
    for student in students:
        candidate = db.exec(select(UnebCandidateSubject).where(
            UnebCandidateSubject.school_id == school_id, UnebCandidateSubject.student_id == student.id,
            UnebCandidateSubject.subject == subject, UnebCandidateSubject.year == year)).first()
        if not candidate:
            continue
        item = {"student_id": student.id, "student": student.name, "index_number": student.uneb_index_number}
        missing = []
        for key, model in COMPONENTS:
            record = db.exec(select(model).where(model.school_id == school_id,
                model.student_id == student.id, model.subject == subject,
                model.term == term, model.year == year)).first()
            item[key] = record.score if record else None
            item[f"{key}_deadline"] = record.deadline if record else None
            if not record or record.score is None:
                missing.append(key)
        item["missing"] = missing
        item["complete"] = not missing
        rows.append(item)
    total_parts = len(rows) * len(COMPONENTS)
    complete_parts = sum(len(COMPONENTS) - len(row["missing"]) for row in rows)
    return {"class_name": class_name, "subject": subject, "term": term, "year": year,
            "candidate_count": len(rows), "completed_components": complete_parts,
            "required_components": total_parts,
            "progress_percent": round(100 * complete_parts / total_parts, 1) if total_parts else 0,
            "rows": rows}


@router.post("/api/teacher/uneb/component-score")
def teacher_set_uneb_component_score(data: TeacherComponentScoreIn,
                                     payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    from ..services.audit import audit
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    if not data.class_name.upper().startswith(CANDIDATE_PREFIXES):
        raise HTTPException(status_code=400, detail="Only S3, S4 and S6 are UNEB candidate classes")
    assignment = db.exec(select(TeacherSubjectAssignment).where(
        TeacherSubjectAssignment.school_id == school_id, TeacherSubjectAssignment.teacher_id == teacher_id,
        TeacherSubjectAssignment.class_name == data.class_name,
        TeacherSubjectAssignment.subject == data.subject)).first()
    if not assignment:
        raise HTTPException(status_code=403, detail="You are not assigned to this candidate subject and class")
    student = db.get(Student, data.student_id)
    if not student or student.school_id != school_id or student.class_name != data.class_name or student.status != "active":
        raise HTTPException(status_code=404, detail="Candidate student not found in your assigned class")
    candidate = db.exec(select(UnebCandidateSubject).where(
        UnebCandidateSubject.school_id == school_id, UnebCandidateSubject.student_id == student.id,
        UnebCandidateSubject.subject == data.subject, UnebCandidateSubject.year == data.year)).first()
    if not candidate:
        raise HTTPException(status_code=403, detail="Student is not assigned this UNEB subject for the selected year")
    model = next((model for key, model in COMPONENTS if key == data.component), None)
    if not model:
        raise HTTPException(status_code=400, detail=f"unknown component: {data.component}")
    if data.score is not None and (not math.isfinite(data.score) or data.score < 0):
        raise HTTPException(status_code=400, detail="Score must be a finite, non-negative number")
    existing = db.exec(select(model).where(model.school_id == school_id,
        model.student_id == student.id, model.subject == data.subject,
        model.term == data.term, model.year == data.year)).first()
    before = existing.score if existing else None
    if existing:
        existing.score = data.score; existing.deadline = data.deadline; db.add(existing)
    else:
        db.add(model(school_id=school_id, student_id=student.id, subject=data.subject,
            term=data.term, year=data.year, score=data.score, deadline=data.deadline))
    audit(db, school_id, payload, "uneb.component_score.updated", f"{student.id}/{data.subject}/{data.component}",
          {"before": before, "after": data.score, "term": data.term, "year": data.year}, "other")
    db.commit()
    return {"message": "saved", "student_id": student.id, "component": data.component, "score": data.score}
