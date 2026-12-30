from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class Student(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    name: str
    class_name: str
    parent_phone: str
    year: int = Field(default_factory=lambda: datetime.now().year)
    # Guide S4: required for candidate classes (S3/S4/S6) -- this is the
    # join key UNEB's own templates use, distinct from the internal `id`.
    # Nullable because P1-P6 / S1-S2 / S5 students never sit a UNEB exam.
    uneb_index_number: Optional[str] = Field(default=None, index=True)
    status: str = "active"  # active | expelled | graduated | withdrawn
    status_changed_at: Optional[str] = None
    status_note: str = ""


class Teacher(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    name: str
    subject: str  # display label; real access control is TeacherSubjectAssignment
    phone: str
    password_hash: str = ""
    can_teach: bool = True
    is_admin: bool = False
    # Revoke-only lifecycle (guide-driven): admin can lock an account out
    # but never reset its password -- that asymmetry only holds if
    # `active` is the sole admin-controlled gate and password reset stays
    # self-service (see routers/teacher_auth.py forgot-password).
    active: bool = True
    # Set on admin-created accounts (temp password) and after a
    # forgot-password reset. While True, the account can only reach
    # /set-new-password -- see auth.require_must_change_password.
    must_change_password: bool = False
    is_staff: bool = False
    is_owner: bool = False
    removed_at: Optional[str] = None


class TeacherSubjectAssignment(SQLModel, table=True):
    """Real access control for marks/UNEB entry (guide-driven addition):
    Teacher.subject above is a display label, not a scope. A teacher's
    actual write access to submit-marks/UNEB entry is the set of these
    rows -- one per (subject, class) they're allowed to touch."""
    id: Optional[int] = Field(default=None, primary_key=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    teacher_id: int = Field(foreign_key="teacher.id", index=True)
    subject: str
    class_name: str
