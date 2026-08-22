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
