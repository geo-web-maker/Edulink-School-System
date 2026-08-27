"""
Superadmin auth: same two-step shape as teacher (password, then SMS
OTP as the second factor) -- per instruction, deliberately not TOTP/
authenticator-app based. Own account table (SuperadminAccount), since
superadmin isn't school-scoped.

Bootstrap problem: there's no admin-of-admins to create the first
superadmin account through a normal authenticated endpoint. Handled
with a one-time bootstrap route gated by a server-side-only secret
(SUPERADMIN_BOOTSTRAP_KEY, env var, never shipped to the client) --
meant to be used once during setup and then have that env var removed/
rotated. This is a real security-relevant decision, flagged rather
than quietly picked: an ops runbook or CLI script that never exposes
an HTTP endpoint at all would be stronger for production, but that's
a deployment-process choice outside what this codebase can enforce.
"""
import re

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import decode_token_raw, make_pending_2fa_token, make_token, require_superadmin
from ..config import SUPERADMIN_BOOTSTRAP_KEY
from ..database import get_session
from ..models import GradeBand, GradingComponent, GradingScheme, School, SuperadminAccount, Student, Teacher
from ..models.grading import default_a_level_bands_pre_2028, default_o_level_bands
from ..services.cloudinary_upload import upload_logo
from ..services.otp import create_and_send_otp, verify_and_consume_otp
from ..services.passwords import generate_temp_password, hash_password, verify_password
from ..services.sms import send_sms


def _slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

router = APIRouter(prefix="/api/superadmin", tags=["superadmin"])


class BootstrapRequest(BaseModel):
    bootstrap_key: str
    username: str
    phone: str
    password: str
    name: str = ""


@router.post("/bootstrap")
def bootstrap_superadmin(data: BootstrapRequest, db: Session = Depends(get_session)):
    if not SUPERADMIN_BOOTSTRAP_KEY or data.bootstrap_key != SUPERADMIN_BOOTSTRAP_KEY:
        raise HTTPException(status_code=403, detail="Invalid bootstrap key")
    existing = db.exec(select(SuperadminAccount).where(SuperadminAccount.username == data.username)).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists")
    if len(data.password) < 12:
        raise HTTPException(status_code=400, detail="Superadmin password must be at least 12 characters")
    account = SuperadminAccount(
        username=data.username, phone=data.phone, name=data.name, password_hash=hash_password(data.password)
    )
    db.add(account)
    db.commit()
    return {"message": "Superadmin account created. Remove SUPERADMIN_BOOTSTRAP_KEY from the environment now."}


class SuperadminLoginStep1(BaseModel):
    username: str
    password: str


@router.post("/login")
async def superadmin_login_step1(data: SuperadminLoginStep1, db: Session = Depends(get_session)):
    account = db.exec(select(SuperadminAccount).where(SuperadminAccount.username == data.username)).first()
    if not account or not verify_password(data.password, account.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    if not await create_and_send_otp(db, account.phone, purpose="2fa"):
        raise HTTPException(status_code=502, detail="Failed to send verification code. Try again.")
    pending_token = make_pending_2fa_token(
        str(account.id), "superadmin", account.phone, extra={"username": account.username}
    )
    return {"requires_otp": True, "pending_token": pending_token}


class SuperadminLoginStep2(BaseModel):
    pending_token: str
    otp: str


@router.post("/verify-2fa")
def superadmin_login_step2(data: SuperadminLoginStep2, db: Session = Depends(get_session)):
    claims = decode_token_raw(data.pending_token)
    if claims.get("role") != "pending_2fa:superadmin":
        raise HTTPException(status_code=401, detail="Password verification required first")
    if not verify_and_consume_otp(db, claims["phone"], data.otp, purpose="2fa"):
        raise HTTPException(status_code=400, detail="Invalid or expired code")

    token = make_token(claims["username"], "admin", None, {"is_superadmin": True})
    return {"token": token}


# -- School enrollment (guide S5) --------------------------------------------

class EnrollSchool(BaseModel):
    name: str
    location: str = ""
    level: str
    offers_o_level: bool = False
    offers_a_level: bool = False
    # Guide-driven fix: enrollment previously created only the School row +
    # grading schemes, with no production path to that school's first admin
    # account (dev.py:/seed was the only thing that ever created one). These
    # two fields close that gap -- reuses the exact temp-password + SMS +
    # must_change_password pattern already used for teacher creation
    # (routers/admin.py:create_teacher), just issued by superadmin instead.
    admin_name: str
    admin_phone: str


def _seed_scheme(db: Session, school_id: int, name: str, level: str, outcome_type: str, components: list, bands: list):
    scheme = GradingScheme(school_id=school_id, name=name, level=level, outcome_type=outcome_type)
    db.add(scheme)
    db.commit()
    db.refresh(scheme)
    for c in components:
        db.add(GradingComponent(scheme_id=scheme.id, **c))
    for b in bands:
        db.add(GradeBand(scheme_id=scheme.id, **b))
    db.commit()
    return scheme


@router.post("/schools")
async def enroll_school(data: EnrollSchool, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    if data.level not in ("primary", "secondary"):
        raise HTTPException(status_code=400, detail="level must be primary or secondary")

    base_slug = _slugify(data.name) or "school"
    slug = base_slug
    n = 2
    while db.exec(select(School).where(School.slug == slug)).first():
        slug = f"{base_slug}-{n}"
        n += 1

    school = School(
        name=data.name,
        location=data.location,
        level=data.level,
        offers_o_level=data.offers_o_level if data.level == "secondary" else False,
        offers_a_level=data.offers_a_level if data.level == "secondary" else False,
        slug=slug,
    )
    db.add(school)
    db.commit()
    db.refresh(school)

    schemes_created = []

    if data.level == "primary":
        s = _seed_scheme(
            db, school.id, "Primary (PLE)", "primary", "division_points",
            components=[{"name": "exam", "weight_percent": 100, "sort_order": 0}],
            bands=[],
        )
        schemes_created.append(s.id)

    if data.level == "secondary" and data.offers_o_level:
        s = _seed_scheme(
            db, school.id, "O-level", "o_level", "letter",
            components=[
                {"name": "CA", "weight_percent": 20, "sort_order": 0},
                {"name": "exam", "weight_percent": 80, "sort_order": 1},
                {"name": "project_work", "weight_percent": 0, "standalone": True, "sort_order": 2},
            ],
            bands=default_o_level_bands(),
        )
        schemes_created.append(s.id)

    if data.level == "secondary" and data.offers_a_level:
        s = _seed_scheme(
            db, school.id, "A-level (pre-2028 reform)", "a_level", "letter",
            components=[{"name": "exam", "weight_percent": 100, "sort_order": 0}],
            bands=default_a_level_bands_pre_2028(),
        )
        schemes_created.append(s.id)

    db.refresh(school)

    # Create the school's first admin account -- the same temp-password
    # pattern as create_teacher (routers/admin.py), just issued here so
    # enrollment hands off a working login instead of a dead-end school.
    temp_password = generate_temp_password()
    admin = Teacher(
        school_id=school.id, name=data.admin_name, subject="", phone=data.admin_phone, role="admin",
        password_hash=hash_password(temp_password), must_change_password=True, active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    await send_sms(
        data.admin_phone,
        f"An EduLink admin account for {school.name} was created. Temporary password: {temp_password} "
        "You'll be asked to set a new password on first login.",
    )

    return {
        "school": school.model_dump(),
        "grading_scheme_ids": schemes_created,
        "admin": admin.model_dump(exclude={"password_hash"}),
    }


@router.get("/schools")
def list_schools(payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    # Cross-school overview (guide-driven addition): cheap aggregate counts
    # alongside the bare rows so superadmin's schools list is actually an
    # overview, not just a picker.
    schools = db.exec(select(School)).all()
    out = []
    for s in schools:
        student_count = len(db.exec(select(Student).where(Student.school_id == s.id)).all())
        teacher_count = len(db.exec(select(Teacher).where(Teacher.school_id == s.id)).all())
        has_admin = db.exec(select(Teacher).where(Teacher.school_id == s.id, Teacher.role == "admin")).first() is not None
        out.append({**s.model_dump(), "student_count": student_count, "teacher_count": teacher_count, "has_admin": has_admin})
    return {"schools": out}


# -- Impersonation ("view as school admin") -----------------------------------
# Guide-driven addition, replacing the earlier school_id-picker idea: rather
# than every admin endpoint needing to accept a superadmin-supplied
# school_id, superadmin exchanges its own token for a short-lived, real
# admin token scoped to one school via the school's own admin account. From
# that point on it's just an ordinary admin session running the exact same
# /admin/* pages/endpoints -- no plumbing changes needed there.

@router.post("/schools/{school_id}/impersonate")
def impersonate_school_admin(school_id: int, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    admin = db.exec(
        select(Teacher).where(Teacher.school_id == school_id, Teacher.role == "admin", Teacher.active == True)  # noqa: E712
    ).first()
    if not admin:
        raise HTTPException(status_code=404, detail="This school has no active admin account yet")

    token = make_token(
        str(admin.id), "admin", school_id,
        extra={"impersonated_by": payload.get("username", payload.get("sub"))},
        expiry_minutes=60,
    )
    return {"token": token, "school_name": school.name, "admin_name": admin.name}


# -- Branding (guide-driven addition) -----------------------------------------
# Colors/logo are data, edited here anytime -- not baked into a frontend
# build. Logo goes to Cloudinary (services/cloudinary_upload.py), never
# local disk, since the backend host is ephemeral. Superadmin-only, since
# per-school admins shouldn't be able to reskin their own tenant.

@router.put("/schools/{school_id}/branding")
async def update_branding(
    school_id: int,
    primary_color: str = Form(None),
    secondary_color: str = Form(None),
    logo: UploadFile = File(None),
    payload=Depends(require_superadmin),
    db: Session = Depends(get_session),
):
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404)
    if primary_color:
        school.primary_color = primary_color
    if secondary_color:
        school.secondary_color = secondary_color
    if logo is not None:
        contents = await logo.read()
        school.logo_url = upload_logo(contents, school_id)
    db.add(school)
    db.commit()
    db.refresh(school)
    return {"school": school.model_dump()}
