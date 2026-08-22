"""
Guide S5: grading is *data*, not code. A School holds one or more
GradingScheme rows (a secondary school can hold both O-level and
A-level at once, since S1-S4 and S5-S6 coexist). Each scheme has
weighted Components (what feeds the grade) and GradeBands (the
score-to-grade / score-to-points mapping).

This is what lets the 2028 A-level reform (100% exam -> 20/80 CA+exam,
A=6..E=2 -> A=5..E=1) land as new rows, not a code change.
"""
from typing import Optional

from sqlmodel import Field, SQLModel


class GradingScheme(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    name: str  # e.g. "O-level 2026", "A-level (pre-2028 reform)"
    level: str  # primary | o_level | a_level
    # points-then-division (primary) vs direct letter lookup (O/A level).
    # Kept explicit rather than inferred from `level` so a future grade
    # type doesn't require touching every place that branches on level.
    outcome_type: str = "letter"  # letter | division_points
    active: bool = True


class GradingComponent(SQLModel, table=True):
    """One scored input into a scheme's grade, e.g. {CA: 20%, exam: 80%}."""
    id: Optional[int] = Field(default=None, primary_key=True)
    scheme_id: int = Field(foreign_key="gradingscheme.id", index=True)
    name: str  # "CA", "exam", "project_work"
    weight_percent: float = 0.0
    # Guide S5: project work is tracked/shown but never blended into the
    # letter grade. standalone=True means "score it, report it, exclude
    # it from the weighted-sum grade calculation."
    standalone: bool = False
    sort_order: int = 0


class GradeBand(SQLModel, table=True):
    """One row of the score -> grade/points mapping for a scheme."""
    id: Optional[int] = Field(default=None, primary_key=True)
    scheme_id: int = Field(foreign_key="gradingscheme.id", index=True)
    label: str  # "A", "Division I", etc.
    min_percent: float
    max_percent: float
    points: Optional[int] = None  # only meaningful for division_points schemes
    is_principal_subject_band: bool = True  # A-level: principal vs subsidiary differ

    class Config:
        # keep row ordering predictable when listing bands for a scheme
        arbitrary_types_allowed = True


def default_o_level_bands() -> list[dict]:
    """Seed helper -- current known shape per the guide's table in S5.
    Verify against UNEB before shipping; these evolve."""
    return [
        {"label": "A", "min_percent": 80, "max_percent": 100},
        {"label": "B", "min_percent": 65, "max_percent": 79.99},
        {"label": "C", "min_percent": 50, "max_percent": 64.99},
        {"label": "D", "min_percent": 35, "max_percent": 49.99},
        {"label": "E", "min_percent": 0, "max_percent": 34.99},
    ]


def default_a_level_bands_pre_2028() -> list[dict]:
    return [
        {"label": "A", "min_percent": 80, "max_percent": 100, "points": 6},
        {"label": "B", "min_percent": 70, "max_percent": 79.99, "points": 5},
        {"label": "C", "min_percent": 60, "max_percent": 69.99, "points": 4},
        {"label": "D", "min_percent": 50, "max_percent": 59.99, "points": 3},
        {"label": "E", "min_percent": 40, "max_percent": 49.99, "points": 2},
        {"label": "O", "min_percent": 30, "max_percent": 39.99, "points": 1},
        {"label": "F", "min_percent": 0, "max_percent": 29.99, "points": 0},
    ]
