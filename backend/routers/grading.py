from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import require_role, scoped_school_id
from ..database import get_session
from ..models import GradeBand, GradingComponent, GradingScheme
from ..services.grading_engine import grade_student_subject

router = APIRouter(prefix="/api/admin/grading-schemes", tags=["grading"])


@router.get("")
def list_schemes(payload=Depends(require_role("admin")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    schemes = db.exec(select(GradingScheme).where(GradingScheme.school_id == school_id)).all()
    out = []
    for s in schemes:
        components = db.exec(select(GradingComponent).where(GradingComponent.scheme_id == s.id)).all()
        bands = db.exec(select(GradeBand).where(GradeBand.scheme_id == s.id)).all()
        out.append({**s.model_dump(), "components": [c.model_dump() for c in components], "bands": [b.model_dump() for b in bands]})
    return {"schemes": out}


class ComponentUpdate(BaseModel):
    id: Optional[int] = None
    name: str
    weight_percent: float
    standalone: bool = False


@router.put("/{scheme_id}/components")
def update_components(
    scheme_id: int,
    components: List[ComponentUpdate],
    payload=Depends(require_role("admin")),
    db: Session = Depends(get_session),
):
    """Post-enrollment customization (guide S5: 'grading scheme(s) applied
    automatically, customizable after enrollment'). Replaces the full
    component set for a scheme -- simplest correct semantics for a small
    list edited from an admin settings screen."""
    school_id = scoped_school_id(payload)
    scheme = db.get(GradingScheme, scheme_id)
    if not scheme or scheme.school_id != school_id:
        raise HTTPException(status_code=404)

    existing = db.exec(select(GradingComponent).where(GradingComponent.scheme_id == scheme_id)).all()
    for e in existing:
        db.delete(e)
    db.commit()

    for i, c in enumerate(components):
        db.add(
            GradingComponent(
                scheme_id=scheme_id, name=c.name, weight_percent=c.weight_percent,
                standalone=c.standalone, sort_order=i,
            )
        )
    db.commit()
    return {"message": "updated"}


class GradeRequest(BaseModel):
    scheme_id: int
    component_scores: dict[str, float]


@router.post("/grade")
def grade(
    data: GradeRequest, payload=Depends(require_role("admin", "teacher")), db: Session = Depends(get_session)
):
    """Thin HTTP wrapper over services.grading_engine -- used by the marks
    grid (guide S6) to preview a computed grade before submit."""
    school_id = scoped_school_id(payload)
    scheme = db.get(GradingScheme, data.scheme_id)
    if not scheme or scheme.school_id != school_id:
        # Security fix: without this check, any teacher/admin could pass
        # another school's scheme_id and read back that school's custom
        # grade-band cutoffs -- a cross-tenant config leak, even though
        # no student data was exposed.
        raise HTTPException(status_code=404)
    return grade_student_subject(db, data.scheme_id, data.component_scores)
