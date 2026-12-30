from typing import Optional

from sqlmodel import Field, SQLModel


class OTPStore(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    phone: str = Field(index=True)
    otp: str
    expires_at: str
    used: bool = False
    # Security fix: without this, a code sent for one flow (e.g. staff
    # 2FA) could be consumed by a completely different flow (e.g.
    # password reset) at the same phone number, since the old
    # verify_and_consume_otp only matched on phone+code. Purpose now has
    # to match the flow that's checking it.
    purpose: str = "2fa"


class ImpersonationGrant(SQLModel, table=True):
    """Short-lived one-use handoff from superadmin to a school-admin app.

    Only a SHA-256 digest of the random browser code is persisted. The raw
    code is returned once and exchanged by the destination admin app, which
    means the source and destination may be on different browser origins.
    """
    id: Optional[int] = Field(default=None, primary_key=True)
    code_hash: str = Field(index=True, unique=True)
    admin_id: int = Field(foreign_key="teacher.id", index=True)
    school_id: int = Field(foreign_key="school.id", index=True)
    requested_by: str
    expires_at: str
    used: bool = False
    created_at: str
