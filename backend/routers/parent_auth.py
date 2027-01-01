from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import make_token
from ..database import get_session
from ..models import Student
from ..services.otp import create_and_send_otp, verify_and_consume_otp
from ..services.school_access import ensure_open
from ..services.tenant_domains import school_id_for_request

router = APIRouter(prefix="/api/parent", tags=["parent-auth"])


class OTPRequest(BaseModel):
    phone: str
    school_id: int | None = None


class OTPVerify(BaseModel):
    phone: str
    school_id: int | None = None
    otp: str


@router.post("/request-otp")
async def request_otp(data: OTPRequest, request: Request, db: Session = Depends(get_session)):
    """Security fix: previously returned 404 "Phone not registered with
    this school" when no match was found -- an enumeration oracle letting
    an attacker discover which phone numbers are registered as parents
    at a given (small, sequential) school_id. Now always returns the
    same response and only actually sends an OTP if a match exists,
    matching the anti-enumeration pattern already used in
    teacher_auth.forgot_password."""
    data.school_id = school_id_for_request(request, db, data.school_id)
    ensure_open(db, data.school_id)
    student = db.exec(
        select(Student).where(
            Student.parent_phone == data.phone, Student.school_id == data.school_id
        )
    ).first()
    if student:
        if not await create_and_send_otp(db, data.phone, purpose="parent_login"):
            raise HTTPException(status_code=502, detail="Failed to send verification code. Try again.")
    return {"message": "If that phone is registered, a login code was sent by SMS."}


@router.post("/verify-otp")
def verify_otp(data: OTPVerify, request: Request, db: Session = Depends(get_session)):
    data.school_id = school_id_for_request(request, db, data.school_id)
    ensure_open(db, data.school_id)
    if not verify_and_consume_otp(db, data.phone, data.otp, purpose="parent_login"):
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")
    # Re-check membership now, at verify time -- request-otp no longer
    # confirms it (see above), so this is where invalid phone/school_id
    # combinations actually get rejected.
    student = db.exec(
        select(Student).where(
            Student.parent_phone == data.phone, Student.school_id == data.school_id
        )
    ).first()
    if not student:
        raise HTTPException(status_code=400, detail="Invalid or expired OTP")
    token = make_token(data.phone, "parent", data.school_id)
    return {"token": token, "phone": data.phone}
