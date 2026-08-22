from datetime import datetime
from typing import Optional

from sqlmodel import Field, SQLModel


class SuperadminAccount(SQLModel, table=True):
    """
    Deliberately not a Teacher row with a special role: superadmin has
    no school_id, and giving it one (even nullable) invites a school-
    scoping bug the day someone forgets to check is_superadmin first.
    Own table, own auth path (routers/superadmin.py).
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    phone: str  # SMS 2FA destination
    password_hash: str
    name: str = ""
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())
