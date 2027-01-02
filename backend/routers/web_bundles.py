"""Global per-role web bundle releases and signed download lookup."""
from __future__ import annotations

import hashlib
import hmac
import re
import time
from collections import defaultdict, deque
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import config
from ..database import get_session
from ..models import MobileBuild, WebBundleRelease
from ..services.delivery_storage import download_private, object_metadata, presigned_download

router = APIRouter(prefix="/api/app-bundles", tags=["web-bundles"])
_HEX = re.compile(r"^[0-9a-f]{64}$")
_RATE: dict[str, deque[float]] = defaultdict(deque)


def _release_key(value: str | None) -> None:
    configured = config.RELEASE_PUBLISH_KEY
    if len(configured) < 32 or not value or not hmac.compare_digest(value, configured):
        raise HTTPException(status_code=404, detail="Not found")


def _parse_version(value: str) -> tuple[int, int, int]:
    match = re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", value)
    if not match:
        raise ValueError("Version must use numeric apk.a.b format")
    return tuple(map(int, match.groups()))


def _next_web_version(db: Session, app: str) -> str:
    apk_rows = db.exec(select(MobileBuild).where(MobileBuild.app == app, MobileBuild.status == "succeeded")).all()
    generation = max((_parse_version(row.version)[0] for row in apk_rows), default=0)
    web_rows = db.exec(select(WebBundleRelease).where(WebBundleRelease.app == app)).all()
    current = [
        _parse_version(row.version)[1:] for row in web_rows
        if _parse_version(row.version)[0] == generation
    ]
    minor, patch = max(current, default=(0, 0))
    if patch < 99:
        patch += 1
    else:
        minor, patch = minor + 1, 0
    if minor > 99:
        raise HTTPException(status_code=409, detail="Web version counter exhausted; publish a new APK first")
    return f"{generation}.{minor}.{patch}"


def _rate_limit(key: str, limit: int = 30, window: int = 60) -> None:
    now = time.monotonic()
    values = _RATE[key]
    while values and now - values[0] > window:
        values.popleft()
    if len(values) >= limit:
        raise HTTPException(status_code=429, detail="Too many app bundle requests")
    values.append(now)


class PublishBundle(BaseModel):
    app: Literal["parent", "teacher", "admin", "superadmin"]
    version: str = Field(min_length=5, max_length=32)
    min_native_version_code: int = Field(ge=1)
    bundle_object_key: str = Field(min_length=8, max_length=500)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    size_bytes: int = Field(gt=0)
    release_notes: str = Field(default="", max_length=2000)


@router.get("/{app}/next-version")
def next_version(
    app: Literal["parent", "teacher", "admin", "superadmin"],
    x_release_key: str | None = Header(default=None, alias="X-Release-Key"),
    db: Session = Depends(get_session),
):
    _release_key(x_release_key)
    latest_apk = db.exec(
        select(MobileBuild).where(MobileBuild.app == app, MobileBuild.status == "succeeded")
    ).all()
    minimum_native_version_code = max((row.version_code for row in latest_apk), default=1)
    return {
        "version": _next_web_version(db, app),
        "min_native_version_code": minimum_native_version_code,
    }


@router.post("/releases", status_code=201)
def publish_bundle(
    data: PublishBundle,
    x_release_key: str | None = Header(default=None, alias="X-Release-Key"),
    db: Session = Depends(get_session),
):
    _release_key(x_release_key)
    try:
        _parse_version(data.version)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    app_prefix = f"web-bundles/{data.app}/"
    if not data.bundle_object_key.startswith(app_prefix) or ".." in data.bundle_object_key:
        raise HTTPException(status_code=422, detail="Bundle object key must be scoped to its app")
    if not _HEX.fullmatch(data.sha256):
        raise HTTPException(status_code=422, detail="Bundle checksum is invalid")
    if db.exec(select(WebBundleRelease).where(WebBundleRelease.app == data.app, WebBundleRelease.version == data.version)).first():
        raise HTTPException(status_code=409, detail="This web bundle version already exists")
    try:
        metadata = object_metadata(data.bundle_object_key)
        if not metadata or int(metadata.get("ContentLength", -1)) != data.size_bytes:
            raise ValueError("Bundle object is missing or size does not match")
        stored_sha = str((metadata.get("Metadata") or {}).get("sha256", "")).lower()
        if stored_sha and not hmac.compare_digest(stored_sha, data.sha256):
            raise ValueError("Bundle checksum metadata does not match")
        actual_sha = hashlib.sha256(download_private(data.bundle_object_key)).hexdigest()
        if not hmac.compare_digest(actual_sha, data.sha256):
            raise ValueError("Bundle checksum verification failed")
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Uploaded web bundle could not be verified in private storage") from exc
    row = WebBundleRelease(**data.model_dump(), published_at=datetime.utcnow().isoformat())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": row.id, "app": row.app, "version": row.version, "active": row.active}


@router.get("/{app}/apk")
def latest_apk(
    app: Literal["parent", "teacher", "admin"],
    request: Request,
    school_id: int = Query(ge=1),
    native_code: int = Query(ge=1),
    db: Session = Depends(get_session),
):
    """A newer signed APK of this school's app, if one has been built."""
    client_ip = request.client.host if request.client else "unknown"
    _rate_limit(f"apk:{app}:{client_ip}")
    school_id = getattr(request.state, "resolved_school_id", None) or school_id
    row = db.exec(
        select(MobileBuild).where(
            MobileBuild.school_id == school_id,
            MobileBuild.app == app,
            MobileBuild.status == "succeeded",
            MobileBuild.version_code > native_code,
        ).order_by(MobileBuild.version_code.desc())
    ).first()
    if not row or not row.apk_object_key or not row.sha256:
        return {"update": False}
    try:
        url = presigned_download(row.apk_object_key, 900, f"edulink-{app}-{row.version}.apk")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Web update storage is unavailable") from exc
    return {"update": True, "version": row.version, "version_code": row.version_code,
            "url": url, "sha256": row.sha256, "size_bytes": row.size_bytes}


@router.get("/{app}/latest")
def latest_bundle(
    app: Literal["parent", "teacher", "admin", "superadmin"],
    request: Request,
    native_code: int = Query(ge=1),
    current: str = Query(default="0.0.0", max_length=32),
    db: Session = Depends(get_session),
):
    client_ip = request.client.host if request.client else "unknown"
    _rate_limit(f"{app}:{client_ip}")
    try:
        current_v = _parse_version(current)
    except ValueError:
        current_v = (0, 0, 0)
    rows = db.exec(
        select(WebBundleRelease).where(
            WebBundleRelease.app == app,
            WebBundleRelease.active == True,  # noqa: E712
            WebBundleRelease.min_native_version_code <= native_code,
        )
    ).all()
    rows = [row for row in rows if _parse_version(row.version) > current_v]
    if not rows:
        return {"update": False}
    latest = max(rows, key=lambda row: _parse_version(row.version))
    try:
        url = presigned_download(latest.bundle_object_key, 600, f"edulink-{app}-web-{latest.version}.zip")
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Web update storage is unavailable") from exc
    return {
        "update": True,
        "version": latest.version,
        "url": url,
        "sha256": latest.sha256,
        "size_bytes": latest.size_bytes,
        "release_notes": latest.release_notes,
    }
