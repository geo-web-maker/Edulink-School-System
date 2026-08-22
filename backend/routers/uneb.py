"""
Guide S7. Split exactly as the build order (S10 steps 8-9) intends:
completeness endpoints don't depend on the mapping engine and can be
used the moment component data exists; the mapping/export endpoints
are the piece still blocked on an actual UNEB template copy (S7 open
item, S11 open item).
"""
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import require_role, scoped_school_id
from ..database import get_session
from ..models import (
    ActivityOfIntegration,
    ProjectImplementation,
    ProjectPlanning,
    Student,
    SubjectAchievement,
    TeacherSubjectAssignment,
    TemplateMapping,
)
from ..services.template_mapping import carry_forward_mapping, fingerprint_template, guess_mapping

router = APIRouter(prefix="/api/admin/uneb", tags=["uneb"])

COMPONENT_MODELS = {
    "subject_achievement": SubjectAchievement,
    "activity_of_integration": ActivityOfIntegration,
    "project_planning": ProjectPlanning,
    "project_implementation": ProjectImplementation,
}


# -- Completeness dashboard (guide S7 point 2) --------------------------------

@router.get("/completeness")
def completeness_dashboard(
    class_name: str,
    subject: str,
    term: str,
    year: int,
    payload=Depends(require_role("admin")),
    db: Session = Depends(get_session),
):
    """Per subject, per class: who's missing what against real UNEB
    deadlines. This is the 'turns a manual audit into a glance' feature
    the guide calls out as the actual pain point schools hit."""
    school_id = scoped_school_id(payload)
    students = db.exec(
        select(Student).where(Student.school_id == school_id, Student.class_name == class_name)
    ).all()

    rows = []
    for student in students:
        row = {"student_id": student.id, "name": student.name, "uneb_index_number": student.uneb_index_number}
        missing = []
        for key, model in COMPONENT_MODELS.items():
            record = db.exec(
                select(model).where(
                    model.school_id == school_id,
                    model.student_id == student.id,
                    model.subject == subject,
                    model.term == term,
                    model.year == year,
                )
            ).first()
            row[key] = record.score if record else None
            row[f"{key}_deadline"] = record.deadline if record else None
            if not record or record.score is None:
                missing.append(key)
        row["missing"] = missing
        row["complete"] = len(missing) == 0
        rows.append(row)

    return {"class_name": class_name, "subject": subject, "rows": rows, "incomplete_count": sum(1 for r in rows if not r["complete"])}


class ComponentScoreIn(BaseModel):
    student_id: int
    subject: str
    term: str
    year: int
    component: str  # one of COMPONENT_MODELS keys
    score: Optional[float] = None
    deadline: Optional[str] = None


@router.post("/component-score")
def set_component_score(
    data: ComponentScoreIn, payload=Depends(require_role("admin", "teacher")), db: Session = Depends(get_session)
):
    school_id = scoped_school_id(payload)
    model = COMPONENT_MODELS.get(data.component)
    if not model:
        raise HTTPException(status_code=400, detail=f"unknown component: {data.component}")

    if payload.get("role") == "teacher":
        # Same subject-scoping rule as submit-marks (routers/teacher.py):
        # a teacher may only enter UNEB component scores for a (subject,
        # class) pair they're actually assigned to.
        student = db.get(Student, data.student_id)
        if not student or student.school_id != school_id:
            raise HTTPException(status_code=404)
        assignments = db.exec(
            select(TeacherSubjectAssignment).where(TeacherSubjectAssignment.teacher_id == int(payload["sub"]))
        ).all()
        if assignments and not any(
            a.subject == data.subject and a.class_name == student.class_name for a in assignments
        ):
            raise HTTPException(status_code=403, detail="You are not assigned to this subject/class")
    existing = db.exec(
        select(model).where(
            model.school_id == school_id,
            model.student_id == data.student_id,
            model.subject == data.subject,
            model.term == data.term,
            model.year == data.year,
        )
    ).first()
    if existing:
        existing.score = data.score
        existing.deadline = data.deadline
        db.add(existing)
    else:
        db.add(
            model(
                school_id=school_id, student_id=data.student_id, subject=data.subject,
                term=data.term, year=data.year, score=data.score, deadline=data.deadline,
            )
        )
    db.commit()
    return {"message": "saved"}


# -- Template mapping engine (guide S7 point 3-4) -----------------------------

class FingerprintRequest(BaseModel):
    headers: List[str]
    sheet_name: str


@router.post("/template/identify")
def identify_template(
    data: FingerprintRequest, payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    """First step of the upload flow: fingerprint the uploaded file's
    header row. If it's known, return the confirmed mapping for a
    one-click apply. If not, fuzzy-guess and return confidence-flagged
    suggestions for the teacher/admin to confirm."""
    fp = fingerprint_template(data.headers, data.sheet_name)
    known = db.exec(select(TemplateMapping).where(TemplateMapping.fingerprint == fp)).first()
    if known and known.confirmed:
        import json
        return {"fingerprint": fp, "known": True, "column_map": json.loads(known.column_map_json), "flagged": known.flagged}

    guess = guess_mapping(data.headers)
    return {"fingerprint": fp, "known": False, "suggestions": guess}


class ConfirmMappingRequest(BaseModel):
    fingerprint: str
    template_label: str = ""
    column_map: dict[str, str]  # {header: internal_field_name}
    confidence: dict[str, float] = {}
    predecessor_fingerprint: Optional[str] = None


@router.post("/template/confirm")
def confirm_mapping(
    data: ConfirmMappingRequest, payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    """Guide S7: 'mappings are scoped platform-wide' -- the first school
    to confirm a template's mapping solves it for every school. Nothing
    is final until this endpoint is called (identify_template alone
    never persists a guess)."""
    import json

    school_id = scoped_school_id(payload)
    existing = db.exec(select(TemplateMapping).where(TemplateMapping.fingerprint == data.fingerprint)).first()
    if existing:
        existing.column_map_json = json.dumps(data.column_map)
        existing.confidence_json = json.dumps(data.confidence)
        existing.confirmed = True
        existing.confirmed_by_school_id = school_id
        db.add(existing)
    else:
        db.add(
            TemplateMapping(
                fingerprint=data.fingerprint,
                template_label=data.template_label,
                column_map_json=json.dumps(data.column_map),
                confidence_json=json.dumps(data.confidence),
                confirmed=True,
                confirmed_by_school_id=school_id,
                predecessor_fingerprint=data.predecessor_fingerprint,
            )
        )
    db.commit()
    return {"message": "confirmed"}


class CarryForwardRequest(BaseModel):
    headers: List[str]
    predecessor_fingerprint: str


@router.post("/template/carry-forward")
def carry_forward(
    data: CarryForwardRequest, payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    """Guide S7: a revised template (new fingerprint) fuzzy-matches
    against the *previous* mapping first, so a revision costs one
    re-confirmation, not a full rebuild."""
    import json

    predecessor = db.exec(
        select(TemplateMapping).where(TemplateMapping.fingerprint == data.predecessor_fingerprint)
    ).first()
    if not predecessor:
        raise HTTPException(status_code=404, detail="predecessor mapping not found")
    prev_map = json.loads(predecessor.column_map_json)
    suggestions = carry_forward_mapping(data.headers, prev_map)
    return {"suggestions": suggestions, "predecessor_fingerprint": data.predecessor_fingerprint}


class FlagMappingRequest(BaseModel):
    fingerprint: str
    reason: str


@router.post("/template/flag")
def flag_mapping(
    data: FlagMappingRequest, payload=Depends(require_role("admin")), db: Session = Depends(get_session)
):
    """Guide S7: a second school can dispute a mapping it believes is
    wrong, rather than silently inheriting another school's mistake."""
    mapping = db.exec(select(TemplateMapping).where(TemplateMapping.fingerprint == data.fingerprint)).first()
    if not mapping:
        raise HTTPException(status_code=404)
    mapping.flagged = True
    mapping.flagged_reason = data.reason
    db.add(mapping)
    db.commit()
    return {"message": "flagged"}


# NOTE (guide S7 + S11 open items): the actual "fill UNEB's real .xlsx via
# openpyxl, preserving formatting/validation" export endpoint is NOT built
# here. It is explicitly blocked on obtaining a real UNEB CA/project
# template -- building against a guessed layout risks shipping something
# that looks right and gets rejected by UNEB's upload validator, which is
# worse than not having the feature yet. Everything above it (completeness
# tracking, fingerprinting, mapping confirm/flag/carry-forward) is real and
# unblocked, per the build order's explicit sequencing (S10 steps 8-9).
