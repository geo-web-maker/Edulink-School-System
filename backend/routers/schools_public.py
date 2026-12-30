"""Public tenant branding lookup for login and first-launch screens."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlmodel import Session, select

from .. import config
from ..database import get_session
from ..models import School
from ..services.tenant_domains import school_id_for_request

router = APIRouter(prefix="/api/schools", tags=["schools-public"])


@router.get("/branding")
def get_branding(request: Request, slug: str | None = None, db: Session = Depends(get_session)):
    school = None
    resolved = getattr(request.state, "resolved_school_id", None)
    if resolved is not None:
        school = db.get(School, int(resolved))
    elif slug and not config.DOMAIN_TENANCY_ENFORCED:
        school = db.exec(select(School).where(School.slug == slug)).first()
    else:
        school_id = school_id_for_request(request, db)
        school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404, detail="Unknown school")
    return {
        "school_id": school.id,
        "name": school.name,
        "logo_url": school.logo_url,
        "primary_color": school.primary_color,
        "secondary_color": school.secondary_color,
    }
