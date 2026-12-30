"""EduLink FastAPI entry point, dynamic tenant CORS and verified API-host gate."""
from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from sqlmodel import Session

from . import config
from .database import create_db_and_tables, engine
from .routers import (
    admin, admin_auth, analytics, attendance, bursar, communications, discipline,
    domains, grading, grading_profiles, mobile_builds, parent, parent_auth,
    schools_public, staff_access, student_management, subscriptions, superadmin,
    teacher, teacher_auth, teacher_management, timetable, uneb, uneb_management, web_bundles,
)
from .services.tenant_domains import enforce_host_tenancy, is_allowed_origin

app = FastAPI(title="EduLink API")

app.include_router(schools_public.router)
app.include_router(parent_auth.router)
app.include_router(parent.router)
app.include_router(bursar.parent_router)
app.include_router(communications.parent_router)
app.include_router(discipline.parent_router)
app.include_router(teacher_auth.router)
app.include_router(teacher_auth.legacy_router)
app.include_router(admin_auth.admin_router)
app.include_router(teacher.router)
app.include_router(communications.teacher_router)
app.include_router(discipline.teacher_router)
app.include_router(analytics.teacher_router)
app.include_router(attendance.router)
app.include_router(timetable.router)
app.include_router(admin.router)
app.include_router(student_management.router)
app.include_router(teacher_management.router)
app.include_router(staff_access.router)
app.include_router(bursar.admin_router)
app.include_router(communications.admin_router)
app.include_router(discipline.admin_router)
app.include_router(analytics.admin_router)
app.include_router(uneb_management.router)
app.include_router(grading_profiles.router)
app.include_router(subscriptions.admin_router)
app.include_router(subscriptions.superadmin_router)
app.include_router(domains.router)
app.include_router(mobile_builds.admin_router)
app.include_router(mobile_builds.superadmin_router)
app.include_router(mobile_builds.ci_router)
app.include_router(web_bundles.router)
app.include_router(superadmin.router)
app.include_router(grading.router)
app.include_router(uneb.router)

if config.ENVIRONMENT == "development":
    from .routers import dev
    app.include_router(dev.router)


@app.middleware("http")
async def tenant_and_cors_gate(request: Request, call_next):
    """Resolve API tenants from verified Host entries and add verified-domain CORS.

    Forwarded host values are only honoured for explicitly trusted proxy IPs. A
    school_id in a login body is ignored whenever a verified API host is present.
    """
    db_engine = getattr(request.app.state, "tenant_engine", engine)
    origin = request.headers.get("origin")
    origin_allowed = False
    try:
        with Session(db_engine) as db:
            enforce_host_tenancy(request, db)
            if origin:
                origin_allowed = is_allowed_origin(db, origin)
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})
    except Exception:
        if config.DOMAIN_TENANCY_ENFORCED and request.url.path not in {"/api/health"}:
            return JSONResponse(status_code=503, content={"detail": "Tenant domain lookup unavailable"})

    if origin and request.method == "OPTIONS":
        if not origin_allowed:
            return Response(status_code=403)
        response = Response(status_code=204)
    else:
        response = await call_next(request)

    if origin and origin_allowed:
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Access-Control-Allow-Credentials"] = "true"
        response.headers["Access-Control-Allow-Methods"] = "GET,POST,PUT,PATCH,DELETE,OPTIONS"
        requested = request.headers.get("access-control-request-headers", "")
        allowed_headers = {"authorization", "content-type", "x-client-build", "x-mobile-build-token", "x-release-key"}
        asked = [part.strip() for part in requested.split(",") if part.strip()]
        if all(part.lower() in allowed_headers for part in asked):
            response.headers["Access-Control-Allow-Headers"] = ", ".join(asked) or "Authorization,Content-Type,X-Client-Build"
        else:
            return Response(status_code=403)
        response.headers["Access-Control-Max-Age"] = "600"
        vary = response.headers.get("Vary", "")
        response.headers["Vary"] = f"{vary}, Origin".strip(", ") if vary else "Origin"

    if request.url.path != "/api/health":
        raw_build = request.headers.get("x-client-build")
        if raw_build is not None:
            try:
                build = int(raw_build)
            except ValueError:
                build = 0
            if build < config.MINIMUM_CLIENT_BUILD:
                upgrade = {
                    "detail": "This EduLink app version is no longer supported. Please update to continue.",
                    "minimum_client_build": config.MINIMUM_CLIENT_BUILD,
                    "download_url": config.CLIENT_UPGRADE_URL or None,
                    "sha256": None,
                }
                school_id = getattr(request.state, "resolved_school_id", None)
                if school_id is not None:
                    try:
                        from .models import MobileBuild
                        from .services.delivery_storage import presigned_download
                        from sqlmodel import select
                        with Session(db_engine) as build_db:
                            builds = build_db.exec(
                                select(MobileBuild).where(
                                    MobileBuild.school_id == int(school_id),
                                    MobileBuild.app == "parent",
                                    MobileBuild.status == "succeeded",
                                    MobileBuild.version_code >= config.MINIMUM_CLIENT_BUILD,
                                ).order_by(MobileBuild.version_code.desc())
                            ).all()
                            if builds:
                                latest = builds[0]
                                if latest.apk_object_key and latest.sha256:
                                    upgrade.update({
                                        "download_url": presigned_download(latest.apk_object_key, 300, f"edulink-parent-{latest.version}.apk"),
                                        "sha256": latest.sha256,
                                        "version": latest.version,
                                        "version_code": latest.version_code,
                                        "certificate_fingerprint": latest.certificate_fingerprint,
                                    })
                    except Exception:
                        # A missing private APK must not cause the API to skip the forced-upgrade response.
                        pass
                return JSONResponse(
                    status_code=426,
                    content=upgrade,
                    headers={"Cache-Control": "no-store"},
                )
    return response


@app.on_event("startup")
def on_startup():
    if config.ENVIRONMENT == "development":
        create_db_and_tables()


@app.get("/api/health")
def health():
    return {"status": "ok"}
