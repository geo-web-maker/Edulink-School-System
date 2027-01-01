"""Public tenant branding lookup for login and first-launch screens."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session, select

from .. import config
from ..database import get_session
from ..models import School
from ..services.cache import cache
from ..services.tenant_domains import school_id_for_request

router = APIRouter(prefix="/api/schools", tags=["schools-public"])


@router.get("/branding")
def get_branding(request: Request, slug: str | None = None, db: Session = Depends(get_session)):
    resolved = getattr(request.state, "resolved_school_id", None)
    by_slug = resolved is None and bool(slug) and not config.DOMAIN_TENANCY_ENFORCED
    if resolved is None and not by_slug:
        resolved = school_id_for_request(request, db)

    def load():
        school = (db.exec(select(School).where(School.slug == slug)).first() if by_slug
                  else db.get(School, int(resolved)))
        if not school:
            return None
        return {
            "school_id": school.id,
            "name": school.name,
            "logo_url": school.logo_url,
            "primary_color": school.primary_color,
            "secondary_color": school.secondary_color,
        }

    key = f"s:{slug}" if by_slug else f"i:{int(resolved)}"
    branding = cache.fetch("branding", None, key, 24 * 3600, load)
    if not branding:
        raise HTTPException(status_code=404, detail="Unknown school")
    return branding
