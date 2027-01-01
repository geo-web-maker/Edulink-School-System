"""M06 school timetable and date-specific cover requests."""
from datetime import date, timedelta
import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlmodel import Session, select

from ..auth import require_page, require_role, scoped_school_id
from ..database import get_session
from ..services.cache import cache
from ..models import Teacher
from ..models.modules import Period, TimetableSlot, CoverRequest, AttendanceRegister, utcnow
from ..services.audit import audit
from ..services.clock import school_today

router = APIRouter(tags=["timetable"])


class SlotIn(BaseModel):
    class_name: str
    day: int
    period: int
    subject: str
    teacher_id: int


class PeriodIn(BaseModel):
    number: int
    start: str
    end: str


class CoverIn(BaseModel):
    date: str
    period: int
    class_name: str
    original_teacher_id: int
    covering_teacher_id: int | None = None
    client_id: str | None = None


class CoverResolve(BaseModel):
    action: str
    winner_id: int | None = None


def _date_valid(value: str):
    try: return date.fromisoformat(value)
    except ValueError: raise HTTPException(status_code=400, detail="Date must be YYYY-MM-DD")


def _active_cover(db, school_id, day, class_name, period):
    return db.exec(select(CoverRequest).where(CoverRequest.school_id == school_id,
        CoverRequest.date == day, CoverRequest.class_name == class_name, CoverRequest.period == period,
        CoverRequest.status.in_(["accepted", "confirmed", "unconfirmed"])).order_by(CoverRequest.created_at.desc())).all()


@router.get("/api/admin/timetable")
def get_timetable(class_name: str = "", day: int = 0, payload=Depends(require_page("timetable", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    query = select(TimetableSlot).where(TimetableSlot.school_id == school_id)
    if class_name: query = query.where(TimetableSlot.class_name == class_name)
    if day: query = query.where(TimetableSlot.day == day)
    rows = db.exec(query.order_by(TimetableSlot.class_name, TimetableSlot.day, TimetableSlot.period)).all()
    periods = {p.number: p for p in db.exec(select(Period).where(Period.school_id == school_id)).all()}
    today = school_today().isoformat()
    result = []
    for slot in rows:
        cover = _active_cover(db, school_id, today, slot.class_name, slot.period)
        effective = next((c for c in cover if c.status in {"accepted", "confirmed"}), cover[0] if cover else None)
        teacher = db.get(Teacher, effective.covering_teacher_id if effective else slot.teacher_id)
        result.append({**slot.model_dump(), "period_info": periods.get(slot.period).model_dump() if slot.period in periods else None,
                       "teacher_name": teacher.name if teacher else "Unknown",
                       "today_status": f"Covered by {teacher.name}" if effective and teacher else "As scheduled",
                       "cover_status": effective.status if effective else None})
    return {"slots": result}


@router.put("/api/admin/timetable/slot")
def put_slot(data: SlotIn, payload=Depends(require_page("timetable", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    if not 1 <= data.day <= 6 or data.period <= 0: raise HTTPException(status_code=400, detail="Day must be 1-6 and period positive")
    teacher = db.get(Teacher, data.teacher_id)
    if not teacher or teacher.school_id != school_id or not teacher.active: raise HTTPException(status_code=404, detail="Teacher not found")
    clash = db.exec(select(TimetableSlot).where(TimetableSlot.school_id == school_id,
        TimetableSlot.teacher_id == data.teacher_id, TimetableSlot.day == data.day, TimetableSlot.period == data.period,
        TimetableSlot.class_name != data.class_name)).first()
    if clash: raise HTTPException(status_code=409, detail=f"{teacher.name} is already booked for {clash.class_name} in this period")
    existing = db.exec(select(TimetableSlot).where(TimetableSlot.school_id == school_id,
        TimetableSlot.class_name == data.class_name, TimetableSlot.day == data.day, TimetableSlot.period == data.period)).first()
    today = school_today().isoformat()
    if db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id,
        AttendanceRegister.class_name == data.class_name, AttendanceRegister.date == today)).first():
        raise HTTPException(status_code=409, detail="Today's timetable is frozen because an attendance register already exists")
    if existing:
        before = existing.model_dump(); existing.subject = data.subject; existing.teacher_id = data.teacher_id
        existing.effective_from = (school_today() + timedelta(days=1)).isoformat(); db.add(existing); row = existing
    else:
        row = TimetableSlot(school_id=school_id, class_name=data.class_name, day=data.day, period=data.period,
                            subject=data.subject, teacher_id=data.teacher_id,
                            effective_from=(school_today() + timedelta(days=1)).isoformat())
        db.add(row); db.flush(); before = None
    audit(db, school_id, payload, "timetable.slot.updated", str(row.id), {"before": before, "after": row.model_dump()}, "other")
    db.commit(); db.refresh(row)
    return {"slot": row.model_dump(), "effective_from": row.effective_from}


@router.delete("/api/admin/timetable/slot/{slot_id}")
def delete_slot(slot_id: int, payload=Depends(require_page("timetable", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); row = db.get(TimetableSlot, slot_id)
    if not row or row.school_id != school_id: raise HTTPException(status_code=404)
    today = school_today().isoformat()
    if db.exec(select(AttendanceRegister).where(AttendanceRegister.school_id == school_id,
        AttendanceRegister.class_name == row.class_name, AttendanceRegister.date == today)).first():
        raise HTTPException(status_code=409, detail="Today's timetable is frozen because an attendance register already exists")
    before = row.model_dump(); db.delete(row)
    audit(db, school_id, payload, "timetable.slot.deleted", str(slot_id), before, "other")
    db.commit(); return {"deleted": True, "effective_from": (school_today() + timedelta(days=1)).isoformat()}


@router.get("/api/admin/periods")
def get_periods(payload=Depends(require_page("timetable", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    rows = db.exec(select(Period).where(Period.school_id == school_id).order_by(Period.number)).all()
    return {"periods": [r.model_dump() for r in rows]}


@router.put("/api/admin/periods")
def put_periods(data: list[PeriodIn], payload=Depends(require_page("timetable", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    for item in data:
        if item.number <= 0 or len(item.start) != 5 or len(item.end) != 5 or item.start >= item.end:
            raise HTTPException(status_code=400, detail="Periods need a positive number and valid start/end times")
    existing = db.exec(select(Period).where(Period.school_id == school_id)).all()
    for row in existing: db.delete(row)
    db.flush()  # deletes must reach the DB before inserts, or re-saving a period number violates the unique constraint
    for item in data: db.add(Period(school_id=school_id, number=item.number, start=item.start, end=item.end))
    audit(db, school_id, payload, "timetable.periods.updated", "periods", {"count": len(data)}, "other")
    db.commit(); return {"periods": len(data)}


@router.get("/api/teacher/timetable/snapshot")
def teacher_snapshot(request: Request, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    def load():
        slots = db.exec(select(TimetableSlot).where(TimetableSlot.school_id == school_id).order_by(
            TimetableSlot.class_name, TimetableSlot.day, TimetableSlot.period)).all()
        periods = db.exec(select(Period).where(Period.school_id == school_id).order_by(Period.number)).all()
        covers = db.exec(select(CoverRequest).where(CoverRequest.school_id == school_id,
            CoverRequest.status.in_(["requested", "accepted", "confirmed", "unconfirmed"]))).all()
        return {"slots": [{"c": s.class_name, "d": s.day, "p": s.period, "s": s.subject, "t": s.teacher_id,
                           "from": s.effective_from} for s in slots],
                "periods": [{"n": p.number, "s": p.start, "e": p.end} for p in periods],
                "covers": [{"id": c.id, "date": c.date, "class_name": c.class_name, "period": c.period,
                            "original_teacher_id": c.original_teacher_id, "covering_teacher_id": c.covering_teacher_id,
                            "status": c.status, "origin": c.origin} for c in covers]}

    body = cache.fetch("timetable", school_id, "snapshot", 3600, load)
    etag = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    if request.headers.get("if-none-match", "").strip('"') == etag: return Response(status_code=304, headers={"ETag": etag})
    return Response(content=json.dumps(body), media_type="application/json", headers={"ETag": etag})


@router.get("/api/admin/cover-requests")
def admin_covers(week: str = "", payload=Depends(require_page("timetable", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); query = select(CoverRequest).where(CoverRequest.school_id == school_id)
    if week: query = query.where(CoverRequest.date >= week, CoverRequest.date < (date.fromisoformat(week) + timedelta(days=7)).isoformat())
    rows = db.exec(query.order_by(CoverRequest.date, CoverRequest.period)).all()
    return {"requests": [r.model_dump() for r in rows]}


@router.post("/api/admin/cover-requests")
def admin_assign_cover(data: CoverIn, payload=Depends(require_page("timetable", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); day = _date_valid(data.date)
    covering = data.covering_teacher_id or int(payload["sub"])
    for tid in (data.original_teacher_id, covering):
        teacher = db.get(Teacher, tid)
        if not teacher or teacher.school_id != school_id: raise HTTPException(status_code=404, detail="Teacher not found")
    row = CoverRequest(school_id=school_id, date=day.isoformat(), period=data.period, class_name=data.class_name,
        original_teacher_id=data.original_teacher_id, covering_teacher_id=covering, status="confirmed", origin="offered", resolved_by=str(payload["sub"]), resolved_at=utcnow())
    db.add(row); db.flush(); audit(db, school_id, payload, "timetable.cover.confirmed", str(row.id), row.model_dump(), "other")
    db.commit(); db.refresh(row); return {"request": row.model_dump()}


@router.post("/api/admin/cover-requests/{request_id}/resolve")
def resolve_cover(request_id: int, data: CoverResolve, payload=Depends(require_page("timetable", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); row = db.get(CoverRequest, request_id)
    if not row or row.school_id != school_id: raise HTTPException(status_code=404)
    if data.action not in {"confirm", "cancel"}: raise HTTPException(status_code=400, detail="Action must be confirm or cancel")
    if data.action == "confirm" and data.winner_id:
        if data.winner_id not in {row.covering_teacher_id, row.original_teacher_id}: raise HTTPException(status_code=400, detail="Winner must be one of the teachers in this request")
        row.covering_teacher_id = data.winner_id
    row.status = "confirmed" if data.action == "confirm" else "cancelled"
    row.resolved_by, row.resolved_at = str(payload["sub"]), utcnow(); db.add(row)
    audit(db, school_id, payload, "timetable.cover.resolved", str(request_id), {"action": data.action, "winner_id": data.winner_id}, "other")
    db.commit(); db.refresh(row); return {"request": row.model_dump()}


def _teacher_timetable_authority(db, school_id: int, class_name: str, day: str, period: int, mode: str):
    weekday = date.fromisoformat(day).isoweekday()
    slots = db.exec(select(TimetableSlot).where(TimetableSlot.school_id == school_id,
        TimetableSlot.class_name == class_name, TimetableSlot.day == weekday).order_by(TimetableSlot.period)).all()
    target_period = period
    if mode == "first_teacher" and slots: target_period = slots[0].period
    slot = next((s for s in slots if s.period == target_period), None)
    if not slot: return None, None, "not_on_timetable"
    covers = _active_cover(db, school_id, day, class_name, target_period)
    accepted = next((c for c in covers if c.status in {"accepted", "confirmed"}), None)
    unconfirmed = next((c for c in covers if c.status == "unconfirmed"), None)
    if accepted: return accepted.covering_teacher_id, slot.teacher_id, "confirmed"
    if unconfirmed: return unconfirmed.covering_teacher_id, slot.teacher_id, "unconfirmed"
    return slot.teacher_id, slot.teacher_id, "confirmed"


@router.post("/api/teacher/cover-requests")
def teacher_cover_request(data: CoverIn, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    if data.client_id:
        existing = db.exec(select(CoverRequest).where(CoverRequest.school_id == school_id, CoverRequest.client_id == data.client_id)).first()
        if existing: return {"request": existing.model_dump()}
    row = CoverRequest(school_id=school_id, date=_date_valid(data.date).isoformat(), period=data.period,
        class_name=data.class_name, original_teacher_id=data.original_teacher_id, covering_teacher_id=teacher_id,
        status="requested", origin="request", client_id=data.client_id)
    db.add(row); db.commit(); db.refresh(row); return {"request": row.model_dump()}


@router.post("/api/teacher/cover-requests/declare")
def declare_cover(data: CoverIn, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); teacher_id = int(payload["sub"])
    if data.client_id:
        existing = db.exec(select(CoverRequest).where(CoverRequest.school_id == school_id, CoverRequest.client_id == data.client_id)).first()
        if existing: return {"request": existing.model_dump()}
    row = CoverRequest(school_id=school_id, date=_date_valid(data.date).isoformat(), period=data.period,
        class_name=data.class_name, original_teacher_id=data.original_teacher_id, covering_teacher_id=teacher_id,
        status="unconfirmed", origin="declared", client_id=data.client_id)
    db.add(row); db.commit(); db.refresh(row); return {"request": row.model_dump(), "authority_state": "unconfirmed"}


@router.post("/api/teacher/cover-requests/{request_id}/respond")
def respond_cover(request_id: int, data: dict, payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); row = db.get(CoverRequest, request_id)
    if not row or row.school_id != school_id or row.original_teacher_id != int(payload["sub"]): raise HTTPException(status_code=404)
    row.status = "accepted" if bool(data.get("accept")) else "declined"
    row.resolved_at, row.resolved_by = utcnow(), str(payload["sub"]); db.add(row); db.commit(); db.refresh(row)
    return {"request": row.model_dump()}
