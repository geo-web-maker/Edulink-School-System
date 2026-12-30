"""M15 owner grading console and admin mirrored grading settings."""
from __future__ import annotations

import json
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..auth import require_page, require_superadmin, scoped_school_id
from ..database import get_session
from ..models import GradingPreset, GradingProfile, GradingMirror, GradingChange, School, ResultsRelease
from ..models.modules import utcnow
from ..services.audit import audit
from ..services.grading_registry import SETTING_LABELS, validate_profile_changes
from ..services.grading_profiles import resolve_profile, _level
from ..services.results_snapshot import publish_release

router = APIRouter(tags=["grading profiles"])


def _json(value):
    return json.loads(value or "{}")


def _mirror_access(db, school_id: int, class_name: str, key: str, term: str | None = None, year: int | None = None):
    level = _level(class_name)
    scopes = [("class", class_name), ("level", level), ("school", None)]
    for scope_type, scope_value in scopes:
        row = db.exec(select(GradingMirror).where(
            GradingMirror.school_id == school_id, GradingMirror.scope_type == scope_type,
            GradingMirror.scope_value == scope_value, GradingMirror.setting_key == key,
        )).first()
        if row:
            return row.access
    return "hidden"


class ProfileWrite(BaseModel):
    scope_type: str = "school"
    scope_value: Optional[str] = None
    term: Optional[str] = None
    year: Optional[int] = None
    set: dict
    reason: str = ""


class PresetIn(BaseModel):
    name: str
    description: str = ""
    data: dict


class ApplyPresetIn(BaseModel):
    school_ids: list[int]
    scopes: list[dict]
    term: Optional[str] = None
    year: Optional[int] = None
    keys: Optional[list[str]] = None
    force: bool = False
    reason: str = ""


@router.get("/api/superadmin/grading/presets")
def list_presets(payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    rows = db.exec(select(GradingPreset).order_by(GradingPreset.name)).all()
    return {"presets": [{**row.model_dump(), "data": _json(row.data_json)} for row in rows]}


@router.post("/api/superadmin/grading/presets")
def create_preset(data: PresetIn, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    try:
        clean = validate_profile_changes(data.data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    row = GradingPreset(name=data.name.strip(), description=data.description, data_json=json.dumps(clean), created_by=str(payload.get("sub")))
    db.add(row); db.commit(); db.refresh(row)
    return {**row.model_dump(), "data": clean}


@router.put("/api/superadmin/grading/presets/{preset_id}")
def update_preset(preset_id: int, data: PresetIn, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    row = db.get(GradingPreset, preset_id)
    if not row:
        raise HTTPException(status_code=404)
    try:
        clean = validate_profile_changes(data.data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    row.name, row.description, row.data_json = data.name.strip(), data.description, json.dumps(clean)
    row.version += 1
    db.add(row); db.commit(); db.refresh(row)
    return {**row.model_dump(), "data": clean}


@router.delete("/api/superadmin/grading/presets/{preset_id}")
def delete_preset(preset_id: int, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    row = db.get(GradingPreset, preset_id)
    if not row:
        raise HTTPException(status_code=404)
    db.delete(row); db.commit()
    return {"deleted": True}


@router.get("/api/superadmin/schools/{school_id}/grading")
def get_school_grading(school_id: int, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    if not db.get(School, school_id):
        raise HTTPException(status_code=404)
    profiles = db.exec(select(GradingProfile).where(GradingProfile.school_id == school_id).order_by(GradingProfile.scope_type, GradingProfile.scope_value)).all()
    mirrors = db.exec(select(GradingMirror).where(GradingMirror.school_id == school_id)).all()
    return {
        "profiles": [{**p.model_dump(), "data": _json(p.data_json)} for p in profiles],
        "mirrors": [m.model_dump() for m in mirrors],
    }


@router.put("/api/superadmin/schools/{school_id}/grading/profile")
def put_owner_profile(school_id: int, data: ProfileWrite, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    school = db.get(School, school_id)
    if not school:
        raise HTTPException(status_code=404)
    if data.scope_type not in {"school", "level", "class"} or (data.scope_type != "school" and not data.scope_value):
        raise HTTPException(status_code=400, detail="Invalid grading scope")
    try:
        clean = validate_profile_changes(data.set)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    profile = db.exec(select(GradingProfile).where(
        GradingProfile.school_id == school_id, GradingProfile.scope_type == data.scope_type,
        GradingProfile.scope_value == data.scope_value, GradingProfile.term == data.term,
        GradingProfile.year == data.year,
    )).first()
    if not profile:
        profile = GradingProfile(school_id=school_id, scope_type=data.scope_type, scope_value=data.scope_value,
                                 term=data.term, year=data.year, updated_by_type="superadmin", updated_by_id=str(payload.get("sub")))
        db.add(profile); db.flush()
    old = _json(profile.data_json)
    released = db.exec(select(ResultsRelease).where(
        ResultsRelease.school_id == school_id, ResultsRelease.published == True  # noqa: E712
    )).all()
    reason = data.reason.strip()
    if released and not reason:
        raise HTTPException(status_code=400, detail="A reason is required because this school has released results")
    profile.version += 1
    profile.data_json = json.dumps({**old, **clean}, ensure_ascii=False)
    profile.updated_by_type, profile.updated_by_id, profile.updated_at = "superadmin", str(payload.get("sub")), utcnow()
    db.add(profile)
    for key, value in clean.items():
        db.add(GradingChange(school_id=school_id, profile_id=profile.id, version=profile.version,
                             actor_type="superadmin", actor_id=str(payload.get("sub")), setting_key=key,
                             before_json=json.dumps(old.get(key)), after_json=json.dumps(value), reason=reason))
    db.commit(); db.refresh(profile)
    return {"profile_id": profile.id, "version": profile.version, "data": _json(profile.data_json)}


@router.put("/api/superadmin/schools/{school_id}/grading/mirror")
def put_mirrors(school_id: int, rows: list[dict], payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    if not db.get(School, school_id):
        raise HTTPException(status_code=404)
    for item in rows:
        key, access = item.get("setting_key"), item.get("access")
        scope_type, scope_value = item.get("scope_type", "school"), item.get("scope_value")
        if key not in SETTING_LABELS or access not in {"hidden", "view", "edit"} or scope_type not in {"school", "level", "class"}:
            raise HTTPException(status_code=400, detail="Invalid grading mirror setting")
        row = db.exec(select(GradingMirror).where(
            GradingMirror.school_id == school_id, GradingMirror.scope_type == scope_type,
            GradingMirror.scope_value == scope_value, GradingMirror.setting_key == key,
        )).first()
        if row:
            row.access = access; row.updated_by = str(payload.get("sub")); row.updated_at = utcnow(); db.add(row)
        else:
            db.add(GradingMirror(school_id=school_id, scope_type=scope_type, scope_value=scope_value,
                                 setting_key=key, access=access, updated_by=str(payload.get("sub"))))
    db.commit()
    return {"updated": len(rows)}


@router.post("/api/superadmin/schools/{school_id}/grading/preview")
def preview_grading(school_id: int, data: dict, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    class_name = str(data.get("class_name") or data.get("scope_value") or "")
    resolved = resolve_profile(db, school_id, class_name, data.get("term"), data.get("year"))
    profile = resolved["data"]
    components = profile.get("components", [])
    scores = data.get("sample_scores", {})
    if not components:
        raise HTTPException(status_code=400, detail="No grading components are configured")
    total = 0.0
    for component in components:
        if component.get("standalone"):
            continue
        value = scores.get(component["name"])
        if value is None:
            raise HTTPException(status_code=400, detail=f"Missing score for {component['name']}")
        value = float(value)
        if value < 0 or value > float(component["max_score"]):
            raise HTTPException(status_code=400, detail=f"Score for {component['name']} is out of range")
        total += value / float(component["max_score"]) * float(component["weight_percent"])
    decimals = int(profile.get("rounding", {}).get("decimals", 0))
    percent = round(total, decimals)
    band = next((b for b in profile.get("bands", []) if float(b["min_percent"]) <= percent <= float(b["max_percent"])), None)
    return {"percent": percent, "grade": band.get("label") if band else None, "points": band.get("points") if band else None,
            "division": band.get("label") if profile.get("outcome_type") == "division" and band else None,
            "version": resolved["version"], "flags": []}


@router.get("/api/superadmin/schools/{school_id}/grading/history")
def grading_history(school_id: int, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    changes = db.exec(select(GradingChange).where(GradingChange.school_id == school_id).order_by(GradingChange.at.desc()).limit(500)).all()
    return {"history": [{**c.model_dump(), "before": json.loads(c.before_json), "after": json.loads(c.after_json)} for c in changes]}


@router.get("/api/superadmin/grading/admin-changes")
def admin_grading_changes(since: str = "", payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    query = select(GradingChange).where(GradingChange.actor_type == "admin")
    if since:
        query = query.where(GradingChange.at >= since)
    rows = db.exec(query.order_by(GradingChange.at.desc()).limit(500)).all()
    return {"changes": [r.model_dump() for r in rows]}


@router.post("/api/superadmin/schools/{school_id}/grading/revert/{version}")
def revert_grading(school_id: int, version: int, data: dict | None = None, payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    profile_id = (data or {}).get("profile_id")
    if not profile_id:
        raise HTTPException(status_code=400, detail="profile_id is required")
    profile = db.get(GradingProfile, int(profile_id))
    if not profile or profile.school_id != school_id:
        raise HTTPException(status_code=404)
    changes = db.exec(select(GradingChange).where(GradingChange.profile_id == profile.id, GradingChange.version == version)).all()
    if not changes:
        raise HTTPException(status_code=404, detail="Version not found")
    current = _json(profile.data_json)
    for change in changes:
        current[change.setting_key] = json.loads(change.before_json)
    profile.version += 1; profile.data_json = json.dumps(current); profile.updated_at = utcnow()
    profile.updated_by_type, profile.updated_by_id = "superadmin", str(payload.get("sub"))
    db.add(profile)
    db.add(GradingChange(school_id=school_id, profile_id=profile.id, version=profile.version,
                         actor_type="superadmin", actor_id=str(payload.get("sub")), setting_key="revert",
                         before_json="{}", after_json=json.dumps(current), reason=str((data or {}).get("reason", "Revert"))))
    db.commit()
    return {"version": profile.version, "data": current}


@router.post("/api/superadmin/grading/presets/{preset_id}/apply")
def apply_preset(preset_id: int, data: ApplyPresetIn, dry_run: bool = Query(False), payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    preset = db.get(GradingPreset, preset_id)
    if not preset:
        raise HTTPException(status_code=404)
    values = _json(preset.data_json)
    if data.keys is not None:
        values = {key: value for key, value in values.items() if key in set(data.keys)}
    try:
        clean = validate_profile_changes(values)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    plans = []
    for school_id in data.school_ids:
        if not db.get(School, school_id):
            raise HTTPException(status_code=404, detail=f"School {school_id} not found")
        for scope in data.scopes:
            scope_type, scope_value = scope.get("scope_type", "school"), scope.get("scope_value")
            if scope_type not in {"school", "level", "class"} or (scope_type != "school" and not scope_value):
                raise HTTPException(status_code=400, detail="Invalid preset scope")
            row = db.exec(select(GradingProfile).where(
                GradingProfile.school_id == school_id, GradingProfile.scope_type == scope_type,
                GradingProfile.scope_value == scope_value, GradingProfile.term == data.term,
                GradingProfile.year == data.year,
            )).first()
            released = db.exec(select(ResultsRelease).where(
                ResultsRelease.school_id == school_id, ResultsRelease.published == True  # noqa: E712
            )).first()
            if released and not (data.force and data.reason.strip()):
                raise HTTPException(status_code=409, detail=f"School {school_id} has released results; force and a reason are required")
            plans.append({"school_id": school_id, "scope_type": scope_type, "scope_value": scope_value,
                          "existing_profile_id": row.id if row else None, "keys": list(clean)})
    if dry_run:
        return {"dry_run": True, "changes": plans}
    for plan in plans:
        row = db.get(GradingProfile, plan["existing_profile_id"]) if plan["existing_profile_id"] else None
        old = _json(row.data_json) if row else {}
        if not row:
            row = GradingProfile(school_id=plan["school_id"], scope_type=plan["scope_type"], scope_value=plan["scope_value"],
                                 term=data.term, year=data.year, preset_id=preset.id)
            db.add(row); db.flush()
        row.version += 1; row.preset_id = preset.id; row.data_json = json.dumps({**old, **clean})
        row.updated_by_type, row.updated_by_id, row.updated_at = "superadmin", str(payload.get("sub")), utcnow()
        db.add(row)
        for key, value in clean.items():
            db.add(GradingChange(school_id=plan["school_id"], profile_id=row.id, version=row.version,
                                 actor_type="superadmin", actor_id=str(payload.get("sub")), setting_key=key,
                                 before_json=json.dumps(old.get(key)), after_json=json.dumps(value), reason=data.reason))
    db.commit()
    return {"applied": len(plans), "keys": list(clean)}


@router.get("/api/admin/grading/effective")
def admin_effective_grading(class_name: str = "", term: str = "", year: Optional[int] = None,
                            payload=Depends(require_page("settings", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    resolved = resolve_profile(db, school_id, class_name, term, year)
    items = []
    for key, value in resolved["data"].items():
        access = _mirror_access(db, school_id, class_name, key, term, year)
        if access in {"view", "edit"}:
            items.append({"key": key, "label": SETTING_LABELS.get(key, key), "value": value,
                          "access": access, "version": resolved["version"]})
    return {"settings": items, "version": resolved["version"], "class_name": class_name, "term": term, "year": year}


@router.put("/api/admin/grading/profile")
def admin_write_grading(data: dict, payload=Depends(require_page("settings", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    class_name, term, year = str(data.get("class_name", "")), data.get("term"), data.get("year")
    try:
        clean = validate_profile_changes(data.get("set", {}))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    resolved = resolve_profile(db, school_id, class_name, term, year)
    base_version = data.get("base_version")
    if base_version is not None and int(base_version) != int(resolved["version"]):
        raise HTTPException(status_code=409, detail={"message": "Grading profile changed", "current_version": resolved["version"]})
    for key in clean:
        if _mirror_access(db, school_id, class_name, key, term, year) != "edit":
            raise HTTPException(status_code=403, detail=f"You cannot edit {key}")
    scope_type, scope_value = "class", class_name
    row = db.exec(select(GradingProfile).where(
        GradingProfile.school_id == school_id, GradingProfile.scope_type == scope_type,
        GradingProfile.scope_value == scope_value, GradingProfile.term == term,
        GradingProfile.year == year,
    )).first()
    if not row:
        row = GradingProfile(school_id=school_id, scope_type=scope_type, scope_value=scope_value,
                             term=term, year=year, updated_by_type="admin", updated_by_id=str(payload.get("sub")))
        db.add(row); db.flush()
    old = _json(row.data_json)
    row.version += 1; row.data_json = json.dumps({**old, **clean}); row.updated_by_type = "admin"
    row.updated_by_id = str(payload.get("sub")); row.updated_at = utcnow(); db.add(row)
    reason = str(data.get("reason", "")).strip()
    for key, value in clean.items():
        db.add(GradingChange(school_id=school_id, profile_id=row.id, version=row.version,
                             actor_type="admin", actor_id=str(payload.get("sub")), setting_key=key,
                             before_json=json.dumps(old.get(key)), after_json=json.dumps(value), reason=reason))
    audit(db, school_id, payload, "grading.profile.updated", class_name, {"keys": list(clean), "version": row.version}, "other")
    db.commit()
    return {"version": row.version, "data": _json(row.data_json)}


class ReReleaseIn(BaseModel):
    reason: str = Field(min_length=8, max_length=1000)


@router.post("/api/superadmin/schools/{school_id}/grading/rerelease")
def superadmin_rerelease(school_id: int, data: ReReleaseIn, class_name: str, term: str, year: int,
                         payload=Depends(require_superadmin), db: Session = Depends(get_session)):
    school = db.get(School, school_id)
    if not school: raise HTTPException(status_code=404, detail="School not found")
    release = db.exec(select(ResultsRelease).where(ResultsRelease.school_id == school_id,
        ResultsRelease.class_name == class_name, ResultsRelease.term == term, ResultsRelease.year == year)).first()
    if not release: raise HTTPException(status_code=404, detail="Results release not found")
    if not release.published: raise HTTPException(status_code=409, detail="Only previously published results can be re-released")
    old_version = release.grading_version
    publish_release(db, release)
    audit(db, school_id, payload, "results.superadmin_rereleased", f"{class_name}/{term}/{year}",
          {"reason": data.reason, "before_grading_version": old_version, "after_grading_version": release.grading_version}, "results")
    db.commit(); db.refresh(release)
    return {"release": release.model_dump(), "re_released": True, "reason": data.reason}
