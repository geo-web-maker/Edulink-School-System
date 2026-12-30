"""Shared M15 profile resolution logic used by APIs and result publishing."""
from sqlmodel import Session, select
from ..models import GradingProfile
import json

def _level(class_name: str | None) -> str:
    text = (class_name or "").strip().upper()
    if text.startswith(("S5", "S6")):
        return "a_level"
    if text.startswith("S"):
        return "o_level"
    return "primary"

def _scopes(class_name: str, term: str | None, year: int | None):
    level = _level(class_name)
    return [
        ("class", class_name, term, year), ("class", class_name, term, None),
        ("class", class_name, None, None), ("level", level, term, year),
        ("level", level, term, None), ("level", level, None, None),
        ("school", None, term, year), ("school", None, term, None),
        ("school", None, None, None),
    ]

def resolve_profile(db: Session, school_id: int, class_name: str, term: str | None, year: int | None):
    merged, versions, profile_ids = {}, [], []
    for scope_type, scope_value, scope_term, scope_year in _scopes(class_name, term, year):
        query = select(GradingProfile).where(
            GradingProfile.school_id == school_id, GradingProfile.scope_type == scope_type,
            GradingProfile.scope_value == scope_value, GradingProfile.term == scope_term,
            GradingProfile.year == scope_year,
        )
        profile = db.exec(query).first()
        if profile:
            for key, value in json.loads(profile.data_json or "{}").items():
                merged.setdefault(key, value)
            versions.append(profile.version)
            profile_ids.append(profile.id)
    return {"data": merged, "version": max(versions, default=0), "profile_ids": profile_ids}
