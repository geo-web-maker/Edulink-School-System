"""
Shared OTP generation/verification. Previously this logic lived
inline in routers/parent_auth.py; pulled out here because it's now
used three ways:
  - parent: OTP is the *only* factor (phone -> OTP -> token)
  - teacher: OTP is the *second* factor (phone+password -> OTP -> token)
  - superadmin: same two-step shape as teacher, own account table
"""
import secrets
from datetime import datetime, timedelta

from sqlmodel import Session, select

from ..models import OTPStore
from .sms import send_sms

OTP_VALID_MINUTES = 10


async def create_and_send_otp(db: Session, phone: str, purpose: str = "2fa") -> None:
    # Security fix: `random.randint` is a Mersenne Twister PRNG, not
    # cryptographically secure -- its state is theoretically recoverable
    # from enough outputs, which is the wrong property for a one-time
    # security code. `secrets` is the stdlib's CSPRNG-backed choice.
    otp = "".join(secrets.choice("0123456789") for _ in range(6))
    expires = (datetime.utcnow() + timedelta(minutes=OTP_VALID_MINUTES)).isoformat()
    db.add(OTPStore(phone=phone, otp=otp, expires_at=expires, purpose=purpose))
    db.commit()
    label = {"login": "login code", "2fa": "verification code", "reset": "password reset code", "parent_login": "login code"}.get(purpose, "code")
    return await send_sms(phone, f"Your EduLink {label} is {otp}. Valid for {OTP_VALID_MINUTES} minutes.")


def verify_and_consume_otp(db: Session, phone: str, otp: str, purpose: str = "2fa") -> bool:
    """Security fix: purpose is now part of the match, not just
    phone+code. Previously a code sent for one flow (e.g. a staff 2FA
    login) could be replayed against a completely different flow (e.g.
    a forgot-password reset) at the same phone number, since nothing
    tied a code to the specific action that requested it."""
    record = db.exec(
        select(OTPStore).where(
            OTPStore.phone == phone, OTPStore.otp == otp, OTPStore.purpose == purpose,
            OTPStore.used == False,  # noqa: E712
        )
    ).first()
    if not record or datetime.fromisoformat(record.expires_at) < datetime.utcnow():
        return False
    record.used = True
    db.add(record)
    db.commit()
    return True
