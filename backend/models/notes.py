from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class TeacherNote(SQLModel, table=True):
    """Trimmed scope (guide-driven): a staffroom resource shelf, not a
    cross-school content feed. `platform` share_level and `saves_count`
    (engagement metrics / cross-tenant sharing) were removed -- that's
    the part that competes directly with WhatsApp/Drive, which isn't
    this system's job. Only private (own) and school (staffroom-scoped)
    remain."""
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    teacher_id: int = Field(foreign_key="teacher.id")
    teacher_name: str = ""
    title: str
    content: str
    subject: str
    class_name: str
    share_level: str = "private"  # private|school
    file_urls: str = ""  # comma-separated paths
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
