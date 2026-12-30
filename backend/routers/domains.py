"""School domain onboarding and DNS proof endpoints."""
from __future__ import annotations

import re
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from .. import config
from ..auth import scoped_school_id, require_owner
from ..database import get_session
from ..models import School, SchoolDomain

router = APIRouter(prefix="/api/admin/domains", tags=["school-domains"])
KINDS = ("api", "parent", "teacher", "admin")
_DOMAIN = re.compile(r"^(?=.{1,253}$)(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")


class DomainRequest(BaseModel):
    root_domain: str | None = Field(default=None, max_length=253)


def _normalize_domain(value: str) -> str:
    domain = value.strip().lower().rstrip(".")
    try:
        domain = domain.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise HTTPException(status_code=422, detail="Enter a valid domain name") from exc
    if not _DOMAIN.fullmatch(domain) or domain.startswith("*"):
        raise HTTPException(status_code=422, detail="Enter a valid root domain without a scheme or path")
    return domain


def _dns_records(root_domain: str, token: str) -> dict:
    return {
        "txt": {"name": f"_edulink-verify.{root_domain}", "type": "TXT", "value": token},
        "cnames": [
            {"name": f"{kind}.{root_domain}", "type": "CNAME", "value": f"{kind}.{config.EDGE_DOMAIN}"}
            for kind in KINDS
        ],
    }


@router.get("")
def list_domains(payload=Depends(require_owner()), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    rows = db.exec(select(SchoolDomain).where(SchoolDomain.school_id == school_id)).all()
    if not rows:
        from ..models import School
        school = db.get(School, school_id)
        root = f"{school.slug}.{config.OWNER_DOMAIN}" if school else config.OWNER_DOMAIN
        return {
            "items": [],
            "status": "using_edulink_domain",
            "fallback_domains": {kind: f"{kind}.{root}" for kind in KINDS},
        }
    root = rows[0].root_domain
    return {
        "items": [row.model_dump(exclude={"verification_token"}) for row in rows],
        "status": "verified" if all(row.verified_at for row in rows) else "pending_dns",
        "dns_records": _dns_records(root, rows[0].verification_token),
    }


@router.post("", status_code=201)
def request_domains(data: DomainRequest, payload=Depends(require_owner()), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="School not found")
    existing = db.exec(select(SchoolDomain).where(SchoolDomain.school_id == school_id)).all()
    if not data.root_domain:
        for row in existing:
            db.delete(row)
        db.commit()
        root = f"{school.slug}.{config.OWNER_DOMAIN}"
        return {
            "status": "using_edulink_domain",
            "root_domain": root,
            "domains": {kind: f"{kind}.{root}" for kind in KINDS},
            "note": "EduLink-managed fallback domains are resolved automatically; no DNS setup is required from the school.",
        }
    root = _normalize_domain(data.root_domain)
    token = secrets.token_urlsafe(32)
    for row in existing:
        db.delete(row)
    db.commit()
    for kind in KINDS:
        db.add(SchoolDomain(
            school_id=school_id,
            domain=f"{kind}.{root}",
            kind=kind,
            root_domain=root,
            verification_token=token,
        ))
    db.commit()
    return {"status": "pending_dns", "root_domain": root, "dns_records": _dns_records(root, token)}


@router.post("/verify")
def verify_domains(payload=Depends(require_owner()), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    rows = db.exec(select(SchoolDomain).where(SchoolDomain.school_id == school_id)).all()
    if len(rows) != 4:
        raise HTTPException(status_code=409, detail="Request the four school domains before verification")
    token = rows[0].verification_token
    root = rows[0].root_domain
    try:
        import dns.resolver
        answers = dns.resolver.resolve(f"_edulink-verify.{root}", "TXT", lifetime=5)
        txt_values = {b"".join(answer.strings).decode("utf-8", errors="replace") for answer in answers}
        missing = []
        if token not in txt_values:
            missing.append(f"TXT _edulink-verify.{root}")
        for row in rows:
            target = f"{row.kind}.{config.EDGE_DOMAIN}".rstrip(".").lower()
            try:
                cnames = dns.resolver.resolve(row.domain, "CNAME", lifetime=5)
                values = {str(answer.target).rstrip(".").lower() for answer in cnames}
                if target not in values:
                    missing.append(f"CNAME {row.domain} -> {target}")
            except Exception:
                missing.append(f"CNAME {row.domain} -> {target}")
        if missing:
            return {"status": "pending_dns", "missing_records": missing}
    except ImportError as exc:
        raise HTTPException(status_code=503, detail="DNS verification dependency is not installed") from exc
    except Exception:
        return {"status": "pending_dns", "missing_records": [f"TXT _edulink-verify.{root}"]}

    verified_at = datetime.utcnow().isoformat()
    for row in rows:
        row.verified_at = verified_at
        db.add(row)
    db.commit()
    return {"status": "verified", "verified_at": verified_at, "domains": [row.domain for row in rows]}
