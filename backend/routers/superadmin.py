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
import hashlib
import hmac
import io
import json
import logging
import re
import secrets
import zipfile
from datetime import datetime, timedelta

from sqlalchemy import func
from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlmodel import Session, select, update

from ..auth import decode_token_raw, make_pending_2fa_token, make_token, require_superadmin
from ..config import SUPERADMIN_BOOTSTRAP_KEY
from ..database import get_session
from ..models import GradeBand, GradingComponent, GradingScheme, GradingProfile, GradingPreset, ImpersonationAction, ImpersonationGrant, School, SchoolDomain, SchoolDatabase, SchoolProfile, SchoolSigningKey, SuperadminAccount, Student, Teacher
from .platform import primary_database
from .. import config
from ..services import backups, monitoring, school_db, school_delete
from ..services.cloudinary_upload import upload_logo
from ..services.branding import normalize_hex_color
from ..services.delivery_storage import download_private, upload_private
from ..services.signing_keys import (
    decrypt_keystore_bytes, decrypt_secret_bundle, inspect_keystore_fingerprint,
    generate_and_store_school_key, safe_keystore_filename,
)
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
    if claims.get("role") != "pending_2fa:superadmin" or claims.get("aud") != "superadmin":
        raise HTTPException(status_code=401, detail="Password verification required first")
    if not verify_and_consume_otp(db, claims["phone"], data.otp, purpose="2fa"):
        raise HTTPException(status_code=400, detail="Invalid or expired code")

    token = make_token(claims["username"], "superadmin", None, {"is_superadmin": True})
    return {
        "token": token,
        "user": {
            "id": int(claims["sub"]),
            "username": claims["username"],
            "role": "superadmin",
            "is_superadmin": True,
        },
    }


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
    grading_preset_id: int | None = None
    # Required at enrollment; the rest of the details can be completed later.
    district: str = Field(min_length=1, max_length=80)
    registration_number: str = ""
    ownership: str = Field(default="", pattern="^(|government|private)$")
    # The school's own database. Required unless developing on SQLite.
    database_name: str = Field(default="", max_length=60)
    database_url: str = Field(default="", max_length=1000)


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

    if not data.district.strip():
        raise HTTPException(status_code=400, detail="District is required")

    database_url = ""
    if data.database_url.strip():
        if not data.database_name.strip():
            raise HTTPException(status_code=400, detail="Name the school's database")
        # Checked before the school is created, so a bad string leaves nothing behind.
        database_url = school_db.check_connection(db, data.database_url)
    elif db.get_bind().dialect.name == "postgresql":
        raise HTTPException(status_code=400, detail="A database connection string is required")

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

    if database_url:
        try:
            school_db.attach(db, school, data.database_name, database_url)
        except Exception as error:
            db.rollback()
            db.delete(school)
            db.commit()
            if isinstance(error, HTTPException):
                raise
            raise HTTPException(status_code=502, detail=f"Could not set up the school's database ({type(error).__name__})")
    db.info["school_id"] = school.id

    db.add(SchoolProfile(school_id=school.id, district=data.district.strip(),
                         registration_number=data.registration_number.strip(), ownership=data.ownership,
                         onboarded_by=str(payload.get("sub")), database_id=primary_database(db).id))
    db.commit()

    schemes_created = []
    # M15 is the single grading source of truth. New schools receive no
    # hard-coded UNEB scheme; the owner may choose a verified starter preset.
    if data.grading_preset_id is not None:
        preset = db.get(GradingPreset, data.grading_preset_id)
        if not preset:
            raise HTTPException(status_code=404, detail="Grading preset not found")
        level = "primary" if data.level == "primary" else "o_level" if data.offers_o_level else "a_level"
        db.add(GradingProfile(school_id=school.id, scope_type="level", scope_value=level,
            data_json=preset.data_json, version=1, preset_id=preset.id,
            updated_by_type="superadmin", updated_by_id=str(payload.get("sub"))))
        db.commit()

    db.refresh(school)

    # Create the school's first admin account -- the same temp-password
    # pattern as create_teacher (routers/admin.py), just issued here so
    # enrollment hands off a working login instead of a dead-end school.
    temp_password = generate_temp_password()
    admin = Teacher(
        school_id=school.id, name=data.admin_name, subject="", phone=data.admin_phone,
        can_teach=False, is_admin=True, is_staff=True, is_owner=True, password_hash=hash_password(temp_password), must_change_password=True, active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    await send_sms(
        data.admin_phone,
        f"An EduLink admin account for {school.name} was created. Temporary password: {temp_password} "
        "You'll be asked to set a new password on first login.",
    )

    # A signing key is created automatically during enrollment whenever the
    # private storage and encryption master key have been configured. The
    # school remains enrolled if infrastructure is not ready; the response
    # records the outstanding operational setup without exposing secrets.
    signing_key_status = "pending_configuration"
    try:
        generate_and_store_school_key(school.id, db)
        signing_key_status = "ready"
    except Exception:
        signing_key_status = "pending_configuration"

    return {
        "school": school.model_dump(),
        "grading_scheme_ids": schemes_created,
        "admin": admin.model_dump(exclude={"password_hash"}),
        "mobile_signing_key": signing_key_status,
    }


@router.get("/schools")
def list_schools(payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    # Cross-school overview (guide-driven addition): cheap aggregate counts
    # alongside the bare rows so superadmin's schools list is actually an
    # overview, not just a picker.
    schools = db.exec(select(School)).all()
    districts = dict(db.exec(select(SchoolProfile.school_id, SchoolProfile.district)).all())
    out = []
    # One grouped query per figure instead of four queries for every school.
    student_counts = dict(school_db.across_schools(db, select(Student.school_id, func.count()).group_by(Student.school_id)))
    teacher_counts = dict(school_db.across_schools(db, select(Teacher.school_id, func.count()).group_by(Teacher.school_id)))
    with_admin = set(school_db.across_schools(db, select(Teacher.school_id).where(Teacher.is_admin.is_(True))))
    databases = {row.school_id: row for row in db.exec(select(SchoolDatabase)).all()}
    unreachable = {item["school_id"] for item in school_db.database_status(db) if not item["ok"]}
    keys = {row.school_id: row for row in db.exec(select(SchoolSigningKey)).all()}
    for s in schools:
        student_count = student_counts.get(s.id, 0)
        teacher_count = teacher_counts.get(s.id, 0)
        has_admin = s.id in with_admin
        signing_key = keys.get(s.id)
        out.append({
            **s.model_dump(),
            "district": districts.get(s.id, ""),
            "database_name": databases[s.id].name if s.id in databases else None,
            "database_host": databases[s.id].identity if s.id in databases else None,
            # Unknown, not zero, when the school's database does not answer.
            "student_count": None if s.id in unreachable else student_count,
            "teacher_count": None if s.id in unreachable else teacher_count,
            "database_ok": s.id not in unreachable,
            "has_admin": has_admin,
            "mobile_signing_key_ready": signing_key is not None,
            "mobile_signing_certificate_fingerprint": signing_key.certificate_fingerprint if signing_key else None,
        })
    return {"schools": out}


class SchoolDatabaseIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    url: str = Field(min_length=10, max_length=1000)


@router.put("/schools/{school_id}/database")
def change_school_database(school_id: int, data: SchoolDatabaseIn, payload=Depends(require_superadmin),
                           db: Session = Depends(get_session)):
    """New password or address for a database that already holds this school."""
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    if not db.exec(select(SchoolDatabase).where(SchoolDatabase.school_id == school_id)).first():
        raise HTTPException(status_code=400, detail="This school is still in the central database")
    url = school_db.check_connection(db, data.url, school_id=school_id)
    row = school_db.attach(db, school, data.name, url)
    return {"name": row.name, "host": row.identity}


class SchoolAccessIn(BaseModel):
    disabled: bool


@router.put("/schools/{school_id}/access")
def set_school_access(school_id: int, data: SchoolAccessIn,
                      payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    school.disabled_at = datetime.utcnow().replace(microsecond=0).isoformat() + "Z" if data.disabled else None
    db.add(school)
    # Logged centrally only: closing a school must work even if its database is down.
    logging.getLogger("uvicorn.error").warning("School %s %s by %s", school_id,
                                               "disabled" if data.disabled else "enabled", payload.get("sub"))
    db.commit()
    db.refresh(school)
    return {"school": school.model_dump()}


class DeleteSchoolIn(BaseModel):
    confirm_name: str
    without_backup: bool = False


@router.post("/schools/{school_id}/delete")
def remove_school(school_id: int, data: DeleteSchoolIn, payload=Depends(require_superadmin),
                  db: Session = Depends(get_session)):
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    if not school.disabled_at:
        raise HTTPException(status_code=409, detail="Disable the school first")
    if data.confirm_name.strip() != school.name.strip():
        raise HTTPException(status_code=400, detail="Type the school's name exactly to delete it")
    name = school.name
    central = db.get_bind()
    backup_key = None
    if not data.without_backup:
        if not backups.configured():
            raise HTTPException(status_code=409, detail="Backups are not configured. "
                                "Tick 'Delete without a backup' if you are sure.")
        try:
            backup_key = backups.final_backup(central, school_id)
        except Exception as error:
            raise HTTPException(status_code=502, detail=f"The final backup failed ({type(error).__name__}), "
                                "so nothing was deleted")
    db.rollback()  # release this session's read before deleting on another connection
    erased = False
    try:
        erased = school_delete.erase_database(central, school_id)
    except Exception as error:
        if not data.without_backup:
            raise HTTPException(status_code=502, detail=f"Could not erase the school's database "
                                f"({type(error).__name__}), so the school was not deleted")
        logging.getLogger("uvicorn.error").error("School %s database was not erased: %s",
                                                 school_id, type(error).__name__)
    school_delete.delete_school(central, school_id)
    logging.getLogger("uvicorn.error").warning("School %s deleted by %s, backup %s",
                                               school_id, payload.get("sub"), backup_key)
    return {"deleted": name, "backup": backup_key, "erased": erased, "keep_days": config.BACKUP_KEEP_DAYS}


# -- Backups ------------------------------------------------------------------

@router.get("/backups")
def list_backup_status(payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    return {"configured": backups.configured(), "interval_minutes": config.BACKUP_INTERVAL_MINUTES,
            "databases": monitoring.backup_status(db)}


@router.post("/backups/run", status_code=202)
def run_backups(background_tasks: BackgroundTasks, payload=Depends(require_superadmin),
                db: Session = Depends(get_session)):
    if not backups.configured():
        raise HTTPException(status_code=409, detail="Backups are not configured")
    background_tasks.add_task(backups.run_all, db.get_bind(), "app")
    return {"started": True}


# -- Per-school Android signing-key vault ------------------------------------

@router.post("/schools/{school_id}/signing-key")
def create_school_signing_key(school_id: int, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    existing = db.exec(select(SchoolSigningKey).where(SchoolSigningKey.school_id == school_id)).first()
    if existing:
        return {"status": "ready", "certificate_fingerprint": existing.certificate_fingerprint}
    try:
        row = generate_and_store_school_key(school_id, db)
    except Exception as exc:
        # No secret values or storage details are returned to the browser.
        raise HTTPException(status_code=503, detail="Could not create the school's encrypted signing key; check server vault configuration") from exc
    return {"status": "ready", "certificate_fingerprint": row.certificate_fingerprint}


@router.get("/schools/{school_id}/signing-key/backup")
def backup_school_signing_key(school_id: int, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    row = db.exec(select(SchoolSigningKey).where(SchoolSigningKey.school_id == school_id)).first()
    if not row:
        raise HTTPException(status_code=404, detail="Signing key not found")
    try:
        encrypted_keystore = download_private(row.object_key)
        # Confirm the backup can be decrypted and its clear JKS metadata agrees
        # with the stored alias and certificate fingerprint before export.
        clear_keystore = decrypt_keystore_bytes(school_id, encrypted_keystore)
        secret_bundle = decrypt_secret_bundle(school_id, row.encrypted_secrets)
        if not hmac.compare_digest(str(secret_bundle.get("alias", "")), row.key_alias):
            raise ValueError("Signing-key alias metadata does not match")
        actual_fingerprint = inspect_keystore_fingerprint(
            clear_keystore, row.key_alias, secret_bundle.get("store_password", "")
        )
        if not hmac.compare_digest(
            actual_fingerprint.replace(":", ""), row.certificate_fingerprint.replace(":", "")
        ):
            raise ValueError("Signing-key certificate fingerprint does not match")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="The encrypted signing-key backup could not be verified") from exc
    manifest = {
        "format": "edulink-school-signing-key-v1",
        "school_id": school_id,
        "key_alias": row.key_alias,
        "encrypted_secrets": row.encrypted_secrets,
        "certificate_fingerprint": row.certificate_fingerprint,
        "created_at": row.created_at,
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, separators=(",", ":")))
        archive.writestr("keystore.jks.aesgcm", encrypted_keystore)
    return Response(
        content=buffer.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{safe_keystore_filename(school_id)}.zip"', "Cache-Control": "no-store"},
    )


@router.post("/schools/{school_id}/signing-key/restore")
async def restore_school_signing_key(
    school_id: int,
    backup: UploadFile = File(...),
    payload=Depends(require_superadmin),
    db: Session = Depends(get_session),
):
    if not db.get(School, school_id):
        raise HTTPException(status_code=404, detail="School not found")
    contents = await backup.read(5 * 1024 * 1024 + 1)
    if len(contents) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Encrypted backup exceeds 5 MB")
    try:
        with zipfile.ZipFile(io.BytesIO(contents), "r") as archive:
            archive_names = archive.namelist()
            names = set(archive_names)
            if len(archive_names) != 2 or names != {"manifest.json", "keystore.jks.aesgcm"}:
                raise ValueError("Unexpected backup contents")
            if archive.getinfo("manifest.json").file_size > 1024 * 1024 or archive.getinfo("keystore.jks.aesgcm").file_size > 4 * 1024 * 1024:
                raise ValueError("Backup member exceeds the allowed uncompressed size")
            manifest = json.loads(archive.read("manifest.json"))
            encrypted_keystore = archive.read("keystore.jks.aesgcm")
        if manifest.get("format") != "edulink-school-signing-key-v1" or int(manifest.get("school_id", -1)) != school_id:
            raise ValueError("Backup belongs to a different school or format")
        encrypted_secrets = str(manifest["encrypted_secrets"])
        secrets_bundle = decrypt_secret_bundle(school_id, encrypted_secrets)
        clear_keystore = decrypt_keystore_bytes(school_id, encrypted_keystore)
        manifest_alias = str(manifest.get("key_alias", ""))
        secret_alias = str(secrets_bundle.get("alias", ""))
        if not secret_alias or not clear_keystore or not hmac.compare_digest(manifest_alias, secret_alias):
            raise ValueError("Backup is incomplete or the key aliases do not match")
        fingerprint = str(manifest.get("certificate_fingerprint", "")).upper()
        actual_fingerprint = inspect_keystore_fingerprint(
            clear_keystore, secret_alias, secrets_bundle.get("store_password", "")
        )
        if not re.fullmatch(r"[0-9A-F:]{32,128}", fingerprint) or not hmac.compare_digest(
            fingerprint.replace(":", ""), actual_fingerprint.replace(":", "")
        ):
            raise ValueError("Certificate fingerprint does not match the restored keystore")
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Backup is invalid, belongs to another school, or cannot be decrypted with the configured master key") from exc

    object_key = f"signing-keys/school-{school_id}/restore-{secrets.token_hex(16)}.jks.aesgcm"
    try:
        upload_private(object_key, encrypted_keystore, "application/octet-stream")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Could not restore encrypted signing key to private storage") from exc
    row = db.exec(select(SchoolSigningKey).where(SchoolSigningKey.school_id == school_id)).first()
    if row:
        old_object_key = row.object_key
        row.object_key = object_key
        row.key_alias = str(manifest["key_alias"])
        row.encrypted_secrets = encrypted_secrets
        row.certificate_fingerprint = fingerprint
        row.updated_at = datetime.utcnow().isoformat()
    else:
        old_object_key = None
        row = SchoolSigningKey(
            school_id=school_id,
            object_key=object_key,
            key_alias=str(manifest["key_alias"]),
            encrypted_secrets=encrypted_secrets,
            certificate_fingerprint=fingerprint,
        )
    db.add(row)
    db.commit()
    if old_object_key and old_object_key != object_key:
        try:
            from ..services.delivery_storage import delete_private
            delete_private(old_object_key)
        except Exception:
            pass
    return {"status": "restored", "certificate_fingerprint": fingerprint}


# -- Impersonation ("view as school admin") -----------------------------------
# Guide-driven addition, replacing the earlier school_id-picker idea: rather
# than every admin endpoint needing to accept a superadmin-supplied
# school_id, superadmin exchanges its own token for a short-lived, real
# admin token scoped to one school via the school's own admin account. From
# that point on it's just an ordinary admin session running the exact same
# /admin/* pages/endpoints -- no plumbing changes needed there.

class ImpersonationRequest(BaseModel):
    can_edit: bool = False


@router.post("/schools/{school_id}/impersonate")
def impersonate_school_admin(school_id: int, data: ImpersonationRequest | None = None,
                             payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    admin = db.exec(
        select(Teacher).where(Teacher.school_id == school_id, Teacher.is_admin == True, Teacher.active == True)  # noqa: E712
        .order_by(Teacher.is_owner.desc(), Teacher.id)  # the owner sees every page
    ).first()
    if not admin:
        raise HTTPException(status_code=404, detail="This school has no active admin account yet")

    # Do not write the admin JWT into the superadmin origin's localStorage:
    # the apps may be deployed on different origins. Exchange a random,
    # short-lived, one-use code inside the destination admin app instead.
    # The prefix says which school database holds the grant.
    handoff_code = f"{school_id}.{secrets.token_urlsafe(32)}"
    grant = ImpersonationGrant(
        code_hash=hashlib.sha256(handoff_code.encode("utf-8")).hexdigest(),
        admin_id=admin.id,
        school_id=school_id,
        requested_by=str(payload.get("username", payload.get("sub", "superadmin"))),
        expires_at=(datetime.utcnow() + timedelta(minutes=2)).isoformat(),
        created_at=datetime.utcnow().isoformat(),
        can_edit=bool(data and data.can_edit),
    )
    db.add(grant)
    db.commit()
    # A school with its own verified admin domain is opened there.
    domain = db.exec(select(SchoolDomain).where(SchoolDomain.school_id == school_id, SchoolDomain.kind == "admin",
        SchoolDomain.verified_at.is_not(None)).order_by(SchoolDomain.id.desc())).first()
    return {
        "admin_app_url": f"https://{domain.domain}" if domain else None,
        "handoff_code": handoff_code,
        "school_name": school.name,
        "admin_name": admin.name,
        "expires_in_seconds": 120,
        "can_edit": grant.can_edit,
    }


class ImpersonationExchange(BaseModel):
    code: str = Field(min_length=30, max_length=128)


@router.post("/impersonation/exchange")
def exchange_impersonation_code(data: ImpersonationExchange, db: Session = Depends(get_session)):
    """Exchange a destination-app handoff code for a normal admin session.

    This is intentionally unauthenticated, but the code has 256 bits of
    entropy, is stored only as a digest, expires after two minutes, and is
    consumed atomically. It cannot mint a superadmin session.
    """
    code_hash = hashlib.sha256(data.code.encode("utf-8")).hexdigest()
    now = datetime.utcnow().isoformat()
    prefix, dot, _ = data.code.partition(".")
    if not dot or not prefix.isdigit():
        raise HTTPException(status_code=401, detail="Invalid, expired, or already used handoff code")
    db.info["school_id"] = int(prefix)
    result = db.exec(
        update(ImpersonationGrant)
        .where(
            ImpersonationGrant.code_hash == code_hash,
            ImpersonationGrant.used == False,  # noqa: E712
            ImpersonationGrant.expires_at > now,
        )
        .values(used=True)
    )
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(status_code=401, detail="Invalid, expired, or already used handoff code")
    db.commit()

    grant = db.exec(select(ImpersonationGrant).where(ImpersonationGrant.code_hash == code_hash)).first()
    admin = db.get(Teacher, grant.admin_id) if grant else None
    if not admin or not admin.active or not admin.is_admin or admin.school_id != grant.school_id:
        raise HTTPException(status_code=403, detail="School admin access is no longer available")
    school = db.get(School, grant.school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")

    token = make_token(
        str(admin.id),
        "admin",
        grant.school_id,
        extra={"teacher_name": admin.name, "subject": admin.subject, "impersonated_by": grant.requested_by,
               "can_edit": grant.can_edit},
        expiry_minutes=60,
    )
    return {
        "token": token,
        "user": {
            "id": admin.id,
            "name": admin.name,
            "role": "admin",
            "school_id": grant.school_id,
            "school_name": school.name,
            "impersonated_by": grant.requested_by,
            "can_edit": grant.can_edit,
        },
    }


@router.get("/schools/{school_id}/visit-actions")
def visit_actions(school_id: int, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    rows = db.exec(select(ImpersonationAction).where(ImpersonationAction.school_id == school_id)
                   .order_by(ImpersonationAction.id.desc()).limit(20)).all()
    return {"actions": [row.model_dump() for row in rows]}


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
        try:
            school.primary_color = normalize_hex_color(primary_color)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))
    if secondary_color:
        try:
            school.secondary_color = normalize_hex_color(secondary_color)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error))
    if logo is not None:
        contents = await logo.read()
        school.logo_url = upload_logo(contents, school_id)
    db.add(school)
    db.commit()
    db.refresh(school)
    return {"school": school.model_dump()}
