"""
Public, unauthenticated endpoint (guide-driven addition): the frontend
needs to skin the login screen *before* a JWT exists, so this can't sit
behind the usual auth guards. Cosmetics only (name/logo/colors) -- never
weakens the school_id-from-JWT rule everywhere else.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from ..database import get_session
from ..models import School

router = APIRouter(prefix="/api/schools", tags=["schools-public"])


@router.get("/branding")
def get_branding(slug: str, db: Session = Depends(get_session)):
    school = db.exec(select(School).where(School.slug == slug)).first()
    if not school:
        raise HTTPException(status_code=404, detail="Unknown school")
    return {
        "school_id": school.id,
        "name": school.name,
        "logo_url": school.logo_url,
        "primary_color": school.primary_color,
        "secondary_color": school.secondary_color,
    }
