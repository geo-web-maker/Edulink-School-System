from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class SubjectSubmission(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    teacher_id: int = Field(foreign_key="teacher.id")
    subject: str
    class_name: str
    term: str
    year: int
    status: str = "draft"  # draft|submitted|queried|approved
    teacher_comment: str = ""
    query_message: str = ""
    submitted_at: Optional[str] = None
    approved_at: Optional[str] = None
    # Guide S4: sync-support columns for offline-queued edits.
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    version: int = 0


class StudentMark(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    submission_id: int = Field(foreign_key="subjectsubmission.id", index=True)
    student_id: int = Field(foreign_key="student.id")
    school_id: int = Field(foreign_key="school.id", index=True)
    mark: int
    out_of: int = 100
    updated_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    version: int = 0
