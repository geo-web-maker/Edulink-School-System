from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import (
    decode_token_raw,
    make_must_change_password_token,
    make_pending_2fa_token,
    make_token,
)
from ..database import get_session
from ..models import Teacher
from ..services.otp import create_and_send_otp, verify_and_consume_otp
from ..services.passwords import hash_password, verify_password

router = APIRouter(prefix="/api/teacher", tags=["teacher-auth"])


class TeacherLoginStep1(BaseModel):
    phone: str
    password: str
    school_id: int


@router.post("/login")
async def teacher_login_step1(data: TeacherLoginStep1, db: Session = Depends(get_session)):
    """Factor 1: phone + password. On success, sends an SMS OTP and
    returns a short-lived pending_token -- NOT a real session token.
    Same error on a wrong phone, wrong password, or a revoked account,
    so this can't be used to enumerate registered phones or which
    accounts are revoked."""
    teacher = db.exec(
        select(Teacher).where(Teacher.phone == data.phone, Teacher.school_id == data.school_id)
    ).first()
    if not teacher or not teacher.active or not verify_password(data.password, teacher.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not await create_and_send_otp(db, teacher.phone, purpose="2fa"):
        raise HTTPException(status_code=502, detail="Failed to send verification code. Try again.")
        
    pending_token = make_pending_2fa_token(
        str(teacher.id), "teacher", teacher.phone, school_id=data.school_id,
        extra={"teacher_name": teacher.name, "subject": teacher.subject, "actual_role": teacher.role},
    )
    return {"requires_otp": True, "pending_token": pending_token}


class TeacherLoginStep2(BaseModel):
    pending_token: str
    otp: str


@router.post("/verify-2fa")
def teacher_login_step2(data: TeacherLoginStep2, db: Session = Depends(get_session)):
    claims = decode_token_raw(data.pending_token)
    if claims.get("role") != "pending_2fa:teacher":
        raise HTTPException(status_code=401, detail="Password verification required first")

    if not verify_and_consume_otp(db, claims["phone"], data.otp, purpose="2fa"):
        raise HTTPException(status_code=400, detail="Invalid or expired code")

    teacher = db.get(Teacher, int(claims["sub"]))
    if not teacher or not teacher.active:
        raise HTTPException(status_code=401, detail="Account revoked")

    if teacher.must_change_password:
        # Guide-driven: a temp password (or a post-reset password) can't
        # log the account all the way in -- it's stuck to /set-new-password
        # until a real password is chosen.
        change_token = make_must_change_password_token(str(teacher.id), "teacher", claims["school_id"])
        return {"requires_password_change": True, "change_token": change_token}

    token = make_token(
        str(teacher.id), claims.get("actual_role", teacher.role), claims["school_id"],
        {"teacher_name": teacher.name, "subject": teacher.subject},
    )
    return {"token": token, "teacher": teacher.model_dump(exclude={"password_hash"})}


class SetNewPassword(BaseModel):
    change_token: str
    new_password: str


@router.post("/set-new-password")
def set_new_password(data: SetNewPassword, db: Session = Depends(get_session)):
    """Clears the forced must_change_password state. Deliberately does
    NOT return a session token -- lands back at login, so this can't
    quietly become a second, weaker login path (same call made for the
    forgot-password flow below)."""
    claims = decode_token_raw(data.change_token)
    role = claims.get("role", "")
    if not role.startswith("must_change_password:") or role.split(":", 1)[1] != "teacher":
        raise HTTPException(status_code=401, detail="Password change was not requested")
    if len(data.new_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")

    teacher = db.get(Teacher, int(claims["sub"]))
    if not teacher or not teacher.active:
        raise HTTPException(status_code=401, detail="Account revoked")
    teacher.password_hash = hash_password(data.new_password)
    teacher.must_change_password = False
    db.add(teacher)
    db.commit()
    return {"message": "Password set. Please log in."}


class ForgotPassword(BaseModel):
    phone: str
    school_id: int


@router.post("/forgot-password")
async def forgot_password(data: ForgotPassword, db: Session = Depends(get_session)):
    """Self-service reset -- deliberately with no admin involvement. This
    is what makes the admin's revoke-only power safe: a compromised
    admin account can lock a teacher out but can never take over their
    identity by resetting their password."""
    teacher = db.exec(
        select(Teacher).where(Teacher.phone == data.phone, Teacher.school_id == data.school_id)
    ).first()
    if teacher and teacher.active:
        if not await create_and_send_otp(db, teacher.phone, purpose="reset"):
            raise HTTPException(status_code=502, detail="Failed to send verification code. Try again.")
    # Same response either way -- don't leak whether the phone is registered.
    return {"message": "If that account exists, a reset code was sent by SMS."}


class ResetPassword(BaseModel):
    phone: str
    school_id: int
    otp: str
    new_password: str


@router.post("/reset-password")
def reset_password(data: ResetPassword, db: Session = Depends(get_session)):
    if len(data.new_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if not verify_and_consume_otp(db, data.phone, data.otp, purpose="reset"):
        raise HTTPException(status_code=400, detail="Invalid or expired code")
    teacher = db.exec(
        select(Teacher).where(Teacher.phone == data.phone, Teacher.school_id == data.school_id)
    ).first()
    if not teacher or not teacher.active:
        raise HTTPException(status_code=401, detail="Account revoked")
    teacher.password_hash = hash_password(data.new_password)
    teacher.must_change_password = False
    db.add(teacher)
    db.commit()
    # Lands back at login, same reasoning as /set-new-password.
    return {"message": "Password reset. Please log in."}
