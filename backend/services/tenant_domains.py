"""Host-based school and CORS origin resolution for verified custom domains."""
from __future__ import annotations

from urllib.parse import urlsplit

from types import SimpleNamespace

from fastapi import HTTPException, Request
from sqlmodel import Session, select

from .. import config
from ..models import School, SchoolDomain

APP_DOMAIN_KINDS = {"parent", "teacher", "admin"}
API_DOMAIN_KIND = "api"


def normalize_host(value: str | None) -> str:
    raw = (value or "").strip()
    if not raw:
        return ""
    if "://" in raw:
        raw = urlsplit(raw).hostname or ""
    else:
        raw = raw.split("]:", 1)[0] if raw.startswith("[") else raw.split(":", 1)[0]
    raw = raw.rstrip(".").lower()
    try:
        return raw.encode("idna").decode("ascii")
    except UnicodeError:
        return ""


def request_host(request: Request) -> str:
    host = request.headers.get("host", request.url.hostname or "")
    forwarded = request.headers.get("x-forwarded-host")
    client_ip = request.client.host if request.client else ""
    if forwarded and client_ip in config.TRUSTED_PROXY_IPS:
        host = forwarded.split(",", 1)[0].strip()
    return normalize_host(host)


def _owner_domain_match(host: str, kind: str) -> SchoolDomain | None:
    """Resolve EduLink-managed fallback hosts without creating tenant DNS rows."""
    owner = normalize_host(config.OWNER_DOMAIN)
    prefix = f"{kind}."
    suffix = f".{owner}"
    if not owner or not host.startswith(prefix) or not host.endswith(suffix):
        return None
    slug = host[len(prefix):-len(suffix)]
    if not slug or "." in slug:
        return None
    return slug


def resolve_school_domain(db: Session, host: str, kind: str) -> SchoolDomain | None:
    if not host:
        return None
    verified = db.exec(
        select(SchoolDomain).where(
            SchoolDomain.domain == host,
            SchoolDomain.kind == kind,
            SchoolDomain.verified_at.is_not(None),
        )
    ).first()
    if verified:
        return verified
    fallback_slug = _owner_domain_match(host, kind)
    if fallback_slug:
        school = db.exec(select(School).where(School.slug == fallback_slug)).first()
        if school:
            # A transient value object: fallback domains are owned and routed
            # by EduLink, so they do not need per-school DNS proof records.
            return SimpleNamespace(
                school_id=school.id, domain=host, kind=kind,
                root_domain=f"{school.slug}.{owner_domain()}",
                verification_token="", verified_at="system-managed",
            )
    return None


def owner_domain() -> str:
    return normalize_host(config.OWNER_DOMAIN)


def resolve_api_domain(db: Session, host: str) -> SchoolDomain | None:
    return resolve_school_domain(db, host, API_DOMAIN_KIND)


def school_id_for_request(request: Request, db: Session, legacy_school_id: int | None = None) -> int:
    """In production, only the verified API host defines the tenant.

    The body field is accepted solely as a one-release compatibility path while
    DOMAIN_TENANCY_ENFORCED is false. It is ignored whenever a domain resolves.
    """
    resolved = getattr(request.state, "resolved_school_id", None)
    if resolved is not None:
        return int(resolved)
    domain = resolve_api_domain(db, request_host(request))
    if domain:
        request.state.resolved_school_id = domain.school_id
        return int(domain.school_id)
    if not config.DOMAIN_TENANCY_ENFORCED and legacy_school_id is not None:
        request.state.school_id = int(legacy_school_id)
    if config.DOMAIN_TENANCY_ENFORCED:
        raise HTTPException(status_code=404, detail="Unknown or unverified API host")
    if legacy_school_id is None:
        raise HTTPException(status_code=400, detail="A school domain or legacy school_id is required")
    return int(legacy_school_id)


def is_allowed_origin(db: Session, origin: str | None) -> bool:
    if not origin:
        return False
    if origin in config.ALLOWED_ORIGINS or origin in {"https://localhost", "capacitor://localhost"}:
        return True
    parsed = urlsplit(origin)
    if parsed.scheme != "https" or not parsed.hostname or parsed.port not in (None, 443):
        return False
    host = normalize_host(parsed.hostname)
    return any(resolve_school_domain(db, host, kind) is not None for kind in APP_DOMAIN_KINDS)


def enforce_host_tenancy(request: Request, db: Session) -> None:
    """Set request.state.resolved_school_id or reject an unknown production API host."""
    if not config.DOMAIN_TENANCY_ENFORCED:
        domain = resolve_api_domain(db, request_host(request))
        if domain:
            request.state.resolved_school_id = domain.school_id
        return
    path = request.url.path
    if path in {"/api/health", "/api/health/deep", "/api/openapi.json", "/docs", "/redoc"}:
        return
    # Owner-hosted control-plane routes are not school tenants. Mobile build
    # callbacks are protected by MOBILE_BUILD_TOKEN; release publication uses
    # RELEASE_PUBLISH_KEY; bundle lookup is public but rate-limited and signed.
    if path.startswith(("/api/superadmin/", "/api/mobile-builds/", "/api/app-bundles/")):
        return
    domain = resolve_api_domain(db, request_host(request))
    if not domain:
        raise HTTPException(status_code=404, detail="Unknown or unverified API host")
    request.state.resolved_school_id = domain.school_id


def request_origin_host(origin: str) -> str:
    return normalize_host(urlsplit(origin).hostname)
