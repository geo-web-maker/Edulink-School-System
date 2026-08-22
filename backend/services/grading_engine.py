"""
Guide S5: "grid columns are a function of the active GradingScheme...
same grid component, config-driven columns." This module is the
backend half of that -- given a scheme and a set of component scores,
produce the weighted percent and the matching GradeBand. No
`if level == "secondary" and cycle == "O"` branching anywhere here;
new curricula (e.g. the 2028 A-level reform) are new GradingScheme +
GradingComponent + GradeBand rows, not new code paths.
"""
from typing import Optional
from sqlmodel import Session, select

from ..models import GradeBand, GradingComponent, GradingScheme


def compute_weighted_percent(
    session: Session, scheme_id: int, component_scores: dict[str, float]
) -> Optional[float]:
    """component_scores: {component_name: score_as_percent_of_that_component}
    Standalone components (e.g. project work) are excluded from the blend --
    they're tracked/reported but never affect the letter grade (S5)."""
    components = session.exec(
        select(GradingComponent).where(
            GradingComponent.scheme_id == scheme_id,
            GradingComponent.standalone == False,  # noqa: E712
        )
    ).all()
    if not components:
        return None

    total_weight = 0.0
    weighted_sum = 0.0
    for comp in components:
        score = component_scores.get(comp.name)
        if score is None:
            continue  # missing component -> can't compute yet; caller decides how to flag
        weighted_sum += score * (comp.weight_percent / 100.0)
        total_weight += comp.weight_percent

    if total_weight == 0:
        return None
    # Normalize in case not every component was supplied (e.g. CA missing,
    # exam present) -- callers that need "ungraded until complete" semantics
    # should check component completeness separately, not infer it from this.
    return round(weighted_sum * (100.0 / total_weight), 2)


def band_for_percent(
    session: Session, scheme_id: int, percent: float, principal_subject: bool = True
) -> Optional[GradeBand]:
    bands = session.exec(
        select(GradeBand).where(
            GradeBand.scheme_id == scheme_id,
            GradeBand.is_principal_subject_band == principal_subject,
        )
    ).all()
    for band in bands:
        if band.min_percent <= percent <= band.max_percent:
            return band
    return None


def resolve_scheme_for_class(session: Session, school_id: int, class_name: str) -> Optional[GradingScheme]:
    """Guide-driven fix: routers/parent.py get_results used to hardcode
    A/B/C/D thresholds instead of a school's real GradingScheme/GradeBand
    rows, which is wrong the moment a school customizes its scheme (or
    isn't O-level at all). Class-name prefix -> level is a stand-in for a
    real per-class level field (S1-S4 -> o_level, S5-S6 -> a_level,
    anything else -> primary) -- flagged here since it's an assumption,
    not a modeled fact; a `level` column on Student/class would be the
    real fix if class-naming ever stops following this convention."""
    prefix = class_name.strip().upper()[:2]
    if prefix in ("S5", "S6"):
        level = "a_level"
    elif prefix.startswith("S"):
        level = "o_level"
    else:
        level = "primary"
    return session.exec(
        select(GradingScheme).where(
            GradingScheme.school_id == school_id,
            GradingScheme.level == level,
            GradingScheme.active == True,  # noqa: E712
        )
    ).first()


def grade_student_subject(
    session: Session, scheme_id: int, component_scores: dict[str, float]
) -> dict:
    scheme = session.get(GradingScheme, scheme_id)
    if not scheme:
        return {"error": "unknown_scheme"}

    percent = compute_weighted_percent(session, scheme_id, component_scores)
    if percent is None:
        return {"percent": None, "band": None, "status": "incomplete"}

    band = band_for_percent(session, scheme_id, percent)
    return {
        "percent": percent,
        "label": band.label if band else None,
        "points": band.points if band else None,
        "outcome_type": scheme.outcome_type,
        "status": "graded" if band else "unmapped_percent",
    }
