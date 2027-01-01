"""A disabled school is closed to its admins, teachers and parents."""
from fastapi import HTTPException

from ..models import School

MESSAGE = "This school's account is disabled. Please contact EduLink."


def is_disabled(db, school_id) -> bool:
    school = db.get(School, int(school_id)) if school_id is not None else None
    return bool(school and school.disabled_at)


def ensure_open(db, school_id) -> None:
    if is_disabled(db, school_id):
        raise HTTPException(status_code=403, detail=MESSAGE)
