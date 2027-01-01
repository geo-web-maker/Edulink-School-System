"""School-scoped Android build requests and short-lived CI access grants."""
from __future__ import annotations

import hmac
from datetime import datetime
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import config
from ..auth import ensure_feature, require_superadmin, scoped_school_id, require_owner
from ..database import get_session
from ..models import MobileBuild, School, SchoolDomain, SchoolSigningKey
from ..services.delivery_storage import (
    download_private, object_metadata, preflight_storage_write, presigned_download,
)
from ..services.signing_keys import decrypt_keystore_bytes, decrypt_secret_bundle

admin_router = APIRouter(prefix="/api/admin/mobile-builds", tags=["mobile-builds"])
superadmin_router = APIRouter(prefix="/api/superadmin/mobile-builds", tags=["mobile-builds"])
ci_router = APIRouter(prefix="/api/mobile-builds", tags=["mobile-builds-ci"])
class BuildRequest(BaseModel):
    # The first native shell is the parent app. Additional native role shells
    # are intentionally not advertised until their own device acceptance gate.
    app: Literal["parent"] = "parent"


class BuildCompletion(BaseModel):
    apk_object_key: str = Field(min_length=8, max_length=500)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(gt=0)
    certificate_fingerprint: str = Field(min_length=20, max_length=128)


def _build_token(provided: str | None) -> None:
    expected = config.MOBILE_BUILD_TOKEN
    if len(expected) < 32 or not provided or not hmac.compare_digest(provided, expected):
        raise HTTPException(status_code=404, detail="Not found")


def _next_apk_version(db: Session, app: str) -> str:
    rows = db.exec(select(MobileBuild).where(MobileBuild.app == app, MobileBuild.status == "succeeded")).all()
    generation = 0
    for row in rows:
        try:
            generation = max(generation, int(row.version.split(".", 1)[0]))
        except (ValueError, IndexError):
            continue
    return f"{generation + 1}.0.0"


def _android_slug(value: str) -> str:
    import re
    slug = re.sub(r"[^a-z0-9]+", "", str(value or "school").lower()) or "school"
    if not slug[0].isalpha():
        slug = f"s{slug}"
    return slug


def _next_version_code(db: Session, app: str) -> int:
    # Version codes are global per role so the backend minimum-build gate is comparable across schools.
    rows = db.exec(select(MobileBuild).where(MobileBuild.app == app)).all()
    return max((row.version_code for row in rows), default=0) + 1


def _github_request(method: str, endpoint: str):
    if not config.GITHUB_TOKEN or "/" not in config.GITHUB_REPOSITORY:
        raise HTTPException(status_code=503, detail="GitHub mobile-build workflow is not configured")
    url = f"https://api.github.com/repos/{config.GITHUB_REPOSITORY}{endpoint}"
    try:
        response = httpx.request(
            method,
            url,
            headers={
                "Authorization": f"Bearer {config.GITHUB_TOKEN}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            timeout=15,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=503, detail="GitHub build service could not be reached") from exc
    return response


def _preflight_build(school_id: int, key: SchoolSigningKey) -> None:
    """Verify every external dependency before creating a build record."""
    if len(config.MOBILE_BUILD_TOKEN) < 32 or not config.S3_BUCKET_PRIVATE:
        raise HTTPException(status_code=503, detail="Mobile build service is not fully configured")
    try:
        encrypted = download_private(key.object_key)
        decrypt_keystore_bytes(school_id, encrypted)
        decrypt_secret_bundle(school_id, key.encrypted_secrets)
        preflight_storage_write()
    except Exception as exc:
        raise HTTPException(status_code=503, detail="The signing-key vault or private storage preflight failed") from exc

    repository = _github_request("GET", "")
    workflow = _github_request("GET", "/actions/workflows/android-build.yml")
    if repository.status_code != 200 or workflow.status_code != 200:
        raise HTTPException(status_code=503, detail="GitHub token cannot read the repository or the Android workflow is missing/inaccessible")


def _dispatch_workflow(build: MobileBuild, school: School) -> None:
    url = (
        f"https://api.github.com/repos/{config.GITHUB_REPOSITORY}"
        "/actions/workflows/android-build.yml/dispatches"
    )
    try:
        response = httpx.post(
            url,
            headers={
                "Authorization": f"Bearer {config.GITHUB_TOKEN}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            json={
                "ref": config.GITHUB_BRANCH,
                "inputs": {
                    "school_slug": school.slug or f"school-{school.id}",
                    "app": build.app,
                    "build_id": str(build.id),
                    "version": build.version,
                },
            },
            timeout=15,
        )
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail="Could not contact GitHub to start the Android build") from exc
    if response.status_code != 204:
        raise HTTPException(status_code=502, detail="GitHub did not accept the Android build request")


def _build_out(row: MobileBuild, db: Session) -> dict:
    result = row.model_dump()
    # Object keys are private storage implementation details; clients receive
    # only a short-lived signed URL when an artifact is available.
    result.pop("apk_object_key", None)
    if row.status == "succeeded" and row.apk_object_key:
        try:
            result["download_url"] = presigned_download(
                row.apk_object_key, 300, f"edulink-{row.app}-{row.version}.apk"
            )
        except Exception:
            result["download_url"] = None
    else:
        result["download_url"] = None
    return result


@admin_router.get("")
def list_school_builds(payload=Depends(require_owner()), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    rows = db.exec(
        select(MobileBuild).where(MobileBuild.school_id == school_id).order_by(MobileBuild.created_at.desc())
    ).all()
    return {"items": [_build_out(row, db) for row in rows]}


@admin_router.post("", status_code=202)
def request_school_build(
    data: BuildRequest,
    payload=Depends(require_owner()),
    db: Session = Depends(get_session),
):
    school_id = scoped_school_id(payload)
    ensure_feature(db, school_id, "branded_apps")
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    in_flight = db.exec(
        select(MobileBuild).where(
            MobileBuild.school_id == school_id,
            MobileBuild.app == data.app,
            MobileBuild.status.in_(["queued", "running"]),
        )
    ).first()
    if in_flight:
        raise HTTPException(status_code=409, detail="A build for this school and app is already queued or running")
    key = db.exec(select(SchoolSigningKey).where(SchoolSigningKey.school_id == school_id)).first()
    if not key:
        raise HTTPException(status_code=409, detail="This school does not have a signing key yet")
    _preflight_build(school_id, key)

    row = MobileBuild(
        school_id=school_id,
        app=data.app,
        status="queued",
        version=_next_apk_version(db, data.app),
        version_code=_next_version_code(db, data.app),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    try:
        _dispatch_workflow(row, school)
    except Exception as exc:
        row.status = "failed"
        row.failure_reason = "Build workflow dispatch failed"
        row.finished_at = datetime.utcnow().isoformat()
        db.add(row)
        db.commit()
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(status_code=502, detail="Could not start the Android build") from exc
    return {"build": _build_out(row, db)}


@admin_router.get("/{build_id}")
def get_school_build(build_id: int, payload=Depends(require_owner()), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    row = db.get(MobileBuild, build_id)
    if not row or row.school_id != school_id:
        raise HTTPException(status_code=404, detail="Build not found")
    return {"build": _build_out(row, db)}


@superadmin_router.get("")
def list_all_builds(payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    rows = db.exec(select(MobileBuild).order_by(MobileBuild.created_at.desc())).all()
    return {"items": [_build_out(row, db) for row in rows]}


@ci_router.get("/{build_id}/build-context")
def get_build_context(
    build_id: int,
    x_mobile_build_token: str | None = Header(default=None, alias="X-Mobile-Build-Token"),
    db: Session = Depends(get_session),
):
    _build_token(x_mobile_build_token)
    row = db.get(MobileBuild, build_id)
    if not row or row.status not in {"queued", "running"}:
        raise HTTPException(status_code=404, detail="Build not found")
    school = db.get(School, row.school_id)
    key = db.exec(select(SchoolSigningKey).where(SchoolSigningKey.school_id == row.school_id)).first()
    if not school or not key:
        raise HTTPException(status_code=409, detail="School signing key is not available")
    row.status = "running"
    db.add(row)
    db.commit()
    api_domain = db.exec(
        select(SchoolDomain).where(
            SchoolDomain.school_id == school.id,
            SchoolDomain.kind == "api",
            SchoolDomain.verified_at.is_not(None),
        )
    ).first()
    api_base_url = f"https://{api_domain.domain}" if api_domain else f"https://api.{school.slug}.{config.OWNER_DOMAIN}"
    return {
        "build_id": row.id,
        "school_id": school.id,
        "school_slug": school.slug or f"school-{school.id}",
        "school_name": school.name,
        "app": row.app,
        "version": row.version,
        "version_code": row.version_code,
        "app_id": f"ug.edulink.{_android_slug(school.slug or f'school{school.id}')}.{row.app}",
        "app_name": f"{school.name} {row.app.title()}",
        "api_base_url": api_base_url,
        "branding": {"primary_color": school.primary_color, "secondary_color": school.secondary_color},
        "keystore_download_url": presigned_download(key.object_key, 300, "school-signing-key.jks.aesgcm"),
        "encrypted_secrets": key.encrypted_secrets,
        "key_alias": key.key_alias,
        "certificate_fingerprint": key.certificate_fingerprint,
    }


@ci_router.post("/{build_id}/complete")
def complete_build(
    build_id: int,
    data: BuildCompletion,
    x_mobile_build_token: str | None = Header(default=None, alias="X-Mobile-Build-Token"),
    db: Session = Depends(get_session),
):
    _build_token(x_mobile_build_token)
    row = db.get(MobileBuild, build_id)
    if not row or row.status not in {"queued", "running"}:
        raise HTTPException(status_code=404, detail="Build not found")
    if not data.apk_object_key.startswith(f"mobile-apks/school-{row.school_id}/"):
        raise HTTPException(status_code=422, detail="APK object key does not match this school")
    try:
        metadata = object_metadata(data.apk_object_key)
        if not metadata:
            raise HTTPException(status_code=422, detail="Uploaded APK was not found in private storage")
        if int(metadata.get("ContentLength", -1)) != data.size_bytes:
            raise HTTPException(status_code=422, detail="Uploaded APK size does not match the build report")
        stored_sha = str((metadata.get("Metadata") or {}).get("sha256", "")).lower()
        if not stored_sha or not hmac.compare_digest(stored_sha, data.sha256):
            raise HTTPException(status_code=422, detail="Uploaded APK checksum does not match the build report")
        key = db.exec(select(SchoolSigningKey).where(SchoolSigningKey.school_id == row.school_id)).first()
        if not key or not hmac.compare_digest(key.certificate_fingerprint.replace(":", "").lower(), data.certificate_fingerprint.replace(":", "").lower()):
            raise HTTPException(status_code=422, detail="APK certificate does not match this school's signing key")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Could not verify uploaded APK") from exc
    row.status = "succeeded"
    row.apk_object_key = data.apk_object_key
    row.sha256 = data.sha256
    row.size_bytes = data.size_bytes
    row.certificate_fingerprint = data.certificate_fingerprint
    row.finished_at = datetime.utcnow().isoformat()
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"build": {"id": row.id, "status": row.status, "version": row.version}}


@ci_router.post("/{build_id}/failed")
def fail_build(
    build_id: int,
    data: dict,
    x_mobile_build_token: str | None = Header(default=None, alias="X-Mobile-Build-Token"),
    db: Session = Depends(get_session),
):
    _build_token(x_mobile_build_token)
    row = db.get(MobileBuild, build_id)
    if not row:
        raise HTTPException(status_code=404, detail="Build not found")
    row.status = "failed"
    row.failure_reason = str(data.get("reason", "Build failed"))[:500]
    row.finished_at = datetime.utcnow().isoformat()
    db.add(row)
    db.commit()
    return {"status": "failed"}
