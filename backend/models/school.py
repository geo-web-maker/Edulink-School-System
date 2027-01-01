from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class School(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    location: str = ""
    plan: str = "basic_trial"  # basic_trial | standard | premium
    # Guide S5: a school can hold O-level AND A-level schemes simultaneously.
    # "level"/"cycles" describe what the school *offers*; the actual grading
    # rules live in GradingScheme rows linked to this school (see models/grading.py).
    level: str = "secondary"  # primary | secondary
    offers_o_level: bool = True
    offers_a_level: bool = False
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
    # Branding (guide-driven addition): editable anytime from the superadmin
    # panel, not baked into a frontend build. slug identifies the school to
    # the public, pre-login /api/schools/branding lookup (and, per-institution,
    # which school a given frontend deploy's VITE_SCHOOL_SLUG points at).
    slug: Optional[str] = Field(default=None, index=True, unique=True)
    logo_url: Optional[str] = None
    primary_color: str = "#0f172a"
    secondary_color: str = "#38bdf8"
    access_start: Optional[str] = None
    access_end: Optional[str] = None
    status: str = "active"  # active | expiring | expired | suspended
    grace_days: int = 7
    # Set when the operator closes the school; separate from the subscription.
    disabled_at: Optional[str] = None
    sms_credit_balance: int = 0
