"""
Guide S7. Two halves, deliberately independent so #1 can ship without
waiting on #2 (build order S10, step 8 vs step 9):

  1. Component tracking + completeness dashboard -- SubjectAchievement /
     ActivityOfIntegration / ProjectPlanning / ProjectImplementation,
     each tied to a GradingComponent and a real UNEB deadline.

  2. Template mapping engine -- TemplateMapping, keyed by a fingerprint
     of an uploaded/target template's header row, so a school's teacher
     confirms a column mapping once and every other school on the
     platform inherits it (S7: "mappings are scoped platform-wide").
"""
from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class SubjectAchievement(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    subject: str
    term: str
    year: int
    score: Optional[float] = None
    deadline: Optional[str] = None  # ISO date, from the school's term calendar
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class ActivityOfIntegration(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    subject: str
    term: str
    year: int
    score: Optional[float] = None
    deadline: Optional[str] = None
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class ProjectPlanning(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    subject: str
    term: str
    year: int
    score: Optional[float] = None
    deadline: Optional[str] = None
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class ProjectImplementation(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    student_id: int = Field(foreign_key="student.id", index=True)
    subject: str
    term: str
    year: int
    score: Optional[float] = None
    deadline: Optional[str] = None
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class TemplateMapping(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    # sha256 of (header row text + sheet name + column count) -- see
    # services/template_mapping.py:fingerprint_template()
    fingerprint: str = Field(index=True, unique=True)
    template_label: str = ""  # human label, e.g. "UNEB CA Template 2026"
    # JSON-encoded {source_column_header: internal_field_name}
    column_map_json: str
    # JSON-encoded {source_column_header: confidence 0-1} from the fuzzy
    # match that produced this mapping, kept so a later re-review of a
    # flagged mapping can see what was low-confidence at confirm time.
    confidence_json: str = "{}"
    confirmed: bool = False
    confirmed_by_school_id: Optional[int] = Field(default=None, foreign_key="school.id")
    flagged: bool = False
    flagged_reason: str = ""
    predecessor_fingerprint: Optional[str] = None  # links a revised template to the prior one
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
