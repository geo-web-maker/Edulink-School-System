"""Role-specific staff authentication with a one-release legacy alias."""
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import decode_token_raw, make_must_change_password_token, make_pending_2fa_token, make_token
from ..database import get_session
from ..models import Teacher
from ..services.otp import create_and_send_otp, verify_and_consume_otp
from ..services.passwords import hash_password, verify_password
from ..services.school_access import ensure_open
from ..services.tenant_domains import school_id_for_request


class StaffLoginStep1(BaseModel):
    phone: str
    password: str
    school_id: int | None = None


class StaffLoginStep2(BaseModel):
    pending_token: str
    otp: str


class SetNewPassword(BaseModel):
    change_token: str
    new_password: str


class ForgotPassword(BaseModel):
    phone: str
    school_id: int | None = None


class ResetPassword(BaseModel):
    phone: str
    school_id: int | None = None
    otp: str
    new_password: str


def _has_access(teacher: Teacher, role: str) -> bool:
    return teacher.can_teach if role == "teacher" else teacher.is_admin


def _legacy_role(teacher: Teacher) -> str | None:
    # The former shared staff login has no app/audience selector. Prefer
    # teacher when an identity has both flags; new apps use the distinct
    # /teacher/auth and /admin/auth endpoints for independent sessions.
    if teacher.can_teach:
        return "teacher"
    if teacher.is_admin:
        return "admin"
    return None


async def _login_step1(data: StaffLoginStep1, role: str | None, db: Session):
    teacher = db.exec(
        select(Teacher).where(Teacher.phone == data.phone, Teacher.school_id == data.school_id)
    ).first()
    target_role = role or (_legacy_role(teacher) if teacher else None)
    if (
        not teacher
        or not teacher.active
        or not target_role
        or not _has_access(teacher, target_role)
        or not verify_password(data.password, teacher.password_hash)
    ):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not await create_and_send_otp(db, teacher.phone, purpose="2fa"):
        raise HTTPException(status_code=502, detail="Failed to send verification code. Try again.")

    pending_token = make_pending_2fa_token(
        str(teacher.id),
        target_role,
        teacher.phone,
        school_id=data.school_id,
        extra={"teacher_name": teacher.name, "subject": teacher.subject},
    )
    return {"requires_otp": True, "pending_token": pending_token}


def _validate_pending_claims(claims: dict, role: str | None) -> str:
    token_role = claims.get("role", "")
    target_role = token_role.split(":", 1)[1] if token_role.startswith("pending_2fa:") else None
    if target_role not in ((role,) if role else ("teacher", "admin")) or claims.get("aud") != target_role:
        raise HTTPException(status_code=401, detail="Password verification required first")
    return target_role


def _validate_teacher(teacher: Teacher | None, target_role: str):
    if not teacher or not teacher.active:
        raise HTTPException(status_code=401, detail="Account revoked")
    if not _has_access(teacher, target_role):
        raise HTTPException(status_code=403, detail=f"{target_role.title()} access not enabled")


def _verify_step2(data: StaffLoginStep2, role: str | None, db: Session):
    claims = decode_token_raw(data.pending_token)
    target_role = _validate_pending_claims(claims, role)
    db.info["school_id"] = claims.get("school_id")
    if not verify_and_consume_otp(db, claims["phone"], data.otp, purpose="2fa"):
        raise HTTPException(status_code=400, detail="Invalid or expired code")

    teacher = db.get(Teacher, int(claims["sub"]))
    _validate_teacher(teacher, target_role)

    if teacher.must_change_password:
        change_token = make_must_change_password_token(str(teacher.id), target_role, claims["school_id"])
        return {"requires_password_change": True, "change_token": change_token}

    token = make_token(
        str(teacher.id),
        target_role,
        claims["school_id"],
        {"teacher_name": teacher.name, "subject": teacher.subject},
    )
    teacher_data = teacher.model_dump(exclude={"password_hash"})
    teacher_data["role"] = target_role
    return {"token": token, "teacher": teacher_data}


def _set_new_password(data: SetNewPassword, role: str | None, db: Session):
    claims = decode_token_raw(data.change_token)
    token_role = claims.get("role", "")
    target_role = token_role.split(":", 1)[1] if token_role.startswith("must_change_password:") else None
    if target_role not in ((role,) if role else ("teacher", "admin")) or claims.get("aud") != target_role:
        raise HTTPException(status_code=401, detail="Password change was not requested")
    db.info["school_id"] = claims.get("school_id")
    if len(data.new_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    teacher = db.get(Teacher, int(claims["sub"]))
    _validate_teacher(teacher, target_role)
    teacher.password_hash = hash_password(data.new_password)
    teacher.must_change_password = False
    db.add(teacher)
    db.commit()
    return {"message": "Password set. Please log in."}


async def _forgot_password(data: ForgotPassword, role: str | None, db: Session):
    teacher = db.exec(
        select(Teacher).where(Teacher.phone == data.phone, Teacher.school_id == data.school_id)
    ).first()
    allowed = bool(teacher and teacher.active and (_has_access(teacher, role) if role else (teacher.can_teach or teacher.is_admin)))
    if allowed and not await create_and_send_otp(db, teacher.phone, purpose="reset"):
        raise HTTPException(status_code=502, detail="Failed to send verification code. Try again.")
    return {"message": "If that account exists, a reset code was sent by SMS."}


def _reset_password(data: ResetPassword, role: str | None, db: Session):
    if len(data.new_password) < 8:
        raise HTTPException(status_code=400, detail="Password must be at least 8 characters")
    if not verify_and_consume_otp(db, data.phone, data.otp, purpose="reset"):
        raise HTTPException(status_code=400, detail="Invalid or expired code")
    teacher = db.exec(
        select(Teacher).where(Teacher.phone == data.phone, Teacher.school_id == data.school_id)
    ).first()
    target_role = role or (_legacy_role(teacher) if teacher else None)
    if not target_role:
        raise HTTPException(status_code=401, detail="Account revoked")
    _validate_teacher(teacher, target_role)
    teacher.password_hash = hash_password(data.new_password)
    teacher.must_change_password = False
    db.add(teacher)
    db.commit()
    return {"message": "Password reset. Please log in."}


def build_staff_auth_router(prefix: str, role: str | None):
    router = APIRouter(prefix=prefix, tags=[f"{role or 'legacy'}-staff-auth"])

    @router.post("/login")
    async def login(data: StaffLoginStep1, request: Request, db: Session = Depends(get_session)):
        data.school_id = school_id_for_request(request, db, data.school_id)
        ensure_open(db, data.school_id)
        return await _login_step1(data, role, db)

    @router.post("/verify-2fa")
    def verify(data: StaffLoginStep2, db: Session = Depends(get_session)):
        return _verify_step2(data, role, db)

    @router.post("/set-new-password")
    def set_password(data: SetNewPassword, db: Session = Depends(get_session)):
        return _set_new_password(data, role, db)

    @router.post("/forgot-password")
    async def forgot(data: ForgotPassword, request: Request, db: Session = Depends(get_session)):
        data.school_id = school_id_for_request(request, db, data.school_id)
        ensure_open(db, data.school_id)
        return await _forgot_password(data, role, db)

    @router.post("/reset-password")
    def reset(data: ResetPassword, request: Request, db: Session = Depends(get_session)):
        data.school_id = school_id_for_request(request, db, data.school_id)
        ensure_open(db, data.school_id)
        return _reset_password(data, role, db)

    return router


teacher_router = build_staff_auth_router("/api/teacher/auth", "teacher")
admin_router = build_staff_auth_router("/api/admin/auth", "admin")
legacy_router = build_staff_auth_router("/api/teacher", None)
