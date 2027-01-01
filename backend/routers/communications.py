"""M10 communications: controlled audience resolution and parent inbox."""
from datetime import datetime, timedelta
import hashlib
import json

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..auth import require_page, require_role, scoped_school_id
from ..config import ENVIRONMENT, EGOSMS_PASSWORD, EGOSMS_USERNAME
from ..database import get_session
from ..services.cache import cache
from ..models import Notice, NoticeDelivery, NotificationPreference, School, Student, Teacher
from ..services.audit import audit
from ..services.notifications import create_notice, dispatch_notice, due_notice_ids, SmsCreditsLow

admin_router = APIRouter(prefix="/api/admin/communications", tags=["communications"])
parent_router = APIRouter(prefix="/api/parent", tags=["parent messages"])
teacher_router = APIRouter(prefix="/api/teacher", tags=["teacher messages"])


class NoticeIn(BaseModel):
    audience_type: str
    audience_value: str | None = None
    subject: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=4000)
    priority: str = "general"
    channels: list[str] = ["in_app"]
    send_at: str | None = None
    source: str = "manual"


class PreferenceIn(BaseModel):
    push_enabled: bool = False


def _when(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo:
            parsed = parsed.astimezone().replace(tzinfo=None)
        return parsed
    except ValueError:
        raise HTTPException(status_code=400, detail="send_at must be an ISO-8601 timestamp")


@admin_router.get("/summary")
def communications_summary(payload=Depends(require_page("communications", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    students = db.exec(select(Student).where(Student.school_id == school_id)).all()
    parent_phones = {s.parent_phone for s in students if s.parent_phone}
    preferences = db.exec(select(NotificationPreference).where(NotificationPreference.school_id == school_id)).all()
    push = sum(1 for p in preferences if p.phone in parent_phones and p.push_enabled)
    with_phone = sum(1 for p in parent_phones if p)
    return {"total_parents": len(parent_phones), "push_enabled": push,
            "sms_only": max(0, with_phone - push), "unreachable": sum(1 for s in students if not s.parent_phone)}


@admin_router.post("/notices")
def post_notice(data: NoticeIn, request: Request, background_tasks: BackgroundTasks,
                dry_run: bool = False, payload=Depends(require_page("communications", "edit")),
                db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    if data.priority not in {"general", "urgent"}:
        raise HTTPException(status_code=400, detail="Invalid priority")
    if data.audience_type not in {"school_parents", "class", "parent", "teachers"}:
        raise HTTPException(status_code=400, detail="Invalid audience")
    send_at = data.send_at
    scheduled_time = _when(send_at)
    if scheduled_time and scheduled_time <= datetime.now():
        send_at = None
    recent = db.exec(select(Notice).where(Notice.school_id == school_id,
        Notice.created_at >= (datetime.utcnow() - timedelta(hours=1)).isoformat())).all()
    if data.priority != "urgent" and len(recent) >= 5 and not dry_run:
        raise HTTPException(status_code=429, detail={"detail": "notice_rate_limit", "limit": 5})
    audience = {"type": data.audience_type, "value": data.audience_value}
    try:
        # Build recipient count before modifying database for dry run.
        from ..services.notifications import resolve_recipients
        recipients = resolve_recipients(db, school_id, audience)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    selected = set(data.channels)
    selected.add("in_app")
    if data.priority == "urgent" and data.audience_type in {"school_parents", "class", "parent"}:
        selected.add("sms")
    sms_count = len(recipients) if "sms" in selected else 0
    school = db.get(School, school_id)
    mock_sms = ENVIRONMENT == "development" and not (EGOSMS_USERNAME and EGOSMS_PASSWORD)
    if sms_count and not mock_sms and int(getattr(school, "sms_credit_balance", 0) or 0) < sms_count:
        raise HTTPException(status_code=402, detail={"detail": "sms_credit_low", "estimate": sms_count,
            "available": int(getattr(school, "sms_credit_balance", 0) or 0)})
    if dry_run:
        return {"audience_count": len(recipients), "sms_estimate": sms_count,
                "channels": sorted(selected), "scheduled": bool(send_at)}
    try:
        notice, audience_count, queued_sms = create_notice(db, school_id, audience, data.subject, data.body,
            list(selected), data.priority, data.source, payload.get("sub", ""), send_at)
    except SmsCreditsLow as exc:
        raise HTTPException(status_code=402, detail={"detail": "sms_credit_low", "estimate": exc.estimate, "available": exc.available})
    audit(db, school_id, payload, "communications.notice.created", str(notice.id),
          {"audience_type": data.audience_type, "audience_count": audience_count,
           "channels": json.loads(notice.channels_json), "priority": data.priority}, "communications",
          request.client.host if request.client else None)
    db.commit(); db.refresh(notice)
    if not send_at and queued_sms:
        background_tasks.add_task(dispatch_notice, notice.id, school_id)
    return {"notice": notice.model_dump(), "audience_count": audience_count, "sms_queued": queued_sms}


@admin_router.get("/notices")
def notice_history(limit: int = 50, offset: int = 0,
                   payload=Depends(require_page("communications", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    limit = max(1, min(200, limit)); offset = max(0, offset)
    rows = db.exec(select(Notice).where(Notice.school_id == school_id).order_by(Notice.created_at.desc()).offset(offset).limit(limit)).all()
    result = []
    for notice in rows:
        deliveries = db.exec(select(NoticeDelivery).where(NoticeDelivery.school_id == school_id,
            NoticeDelivery.notice_id == notice.id)).all()
        result.append({**notice.model_dump(), "delivery_summary": {
            status: sum(1 for d in deliveries if d.status == status) for status in ("queued", "sent", "delivered", "failed", "skipped")
        }})
    return {"notices": result, "limit": limit, "offset": offset}


@admin_router.get("/notices/{notice_id}")
def notice_detail(notice_id: int, payload=Depends(require_page("communications", "view")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    notice = db.exec(select(Notice).where(Notice.id == notice_id, Notice.school_id == school_id)).first()
    if not notice: raise HTTPException(status_code=404)
    rows = db.exec(select(NoticeDelivery).where(NoticeDelivery.notice_id == notice_id, NoticeDelivery.school_id == school_id)).all()
    return {"notice": notice.model_dump(), "counts": {c: sum(1 for d in rows if d.channel == c) for c in ("in_app", "sms", "push")},
            "failed": [r.model_dump() for r in rows if r.status == "failed"]}


@admin_router.post("/notices/{notice_id}/cancel")
def cancel_notice(notice_id: int, request: Request, payload=Depends(require_page("communications", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    notice = db.exec(select(Notice).where(Notice.id == notice_id, Notice.school_id == school_id)).first()
    if not notice: raise HTTPException(status_code=404)
    if notice.status != "scheduled": raise HTTPException(status_code=409, detail="Only scheduled notices can be cancelled")
    notice.status = "cancelled"; db.add(notice)
    audit(db, school_id, payload, "communications.notice.cancelled", str(notice_id), {}, "communications",
          request.client.host if request.client else None)
    db.commit(); return {"cancelled": True}


@admin_router.post("/process-due")
async def process_due_notices(background_tasks: BackgroundTasks, payload=Depends(require_page("communications", "edit")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload)
    jobs = due_notice_ids(db, school_id)
    for notice_id, sid in jobs:
        background_tasks.add_task(dispatch_notice, notice_id, sid)
    return {"queued": len(jobs)}


@parent_router.get("/messages")
def parent_messages(limit: int = 50, offset: int = 0, payload=Depends(require_role("parent")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); phone = payload["sub"]
    limit, offset = max(1, min(limit, 100)), max(0, offset)

    def load():
        deliveries = db.exec(select(NoticeDelivery).where(NoticeDelivery.school_id == school_id,
            NoticeDelivery.recipient_type == "parent", NoticeDelivery.recipient_phone == phone,
            NoticeDelivery.channel == "in_app").order_by(NoticeDelivery.id.desc()).offset(offset).limit(limit)).all()
        items = []
        for delivery in deliveries:
            notice = db.get(Notice, delivery.notice_id)
            if notice and notice.school_id == school_id and notice.status != "cancelled":
                items.append({"id": notice.id, "subject": notice.subject, "body": notice.body,
                              "priority": notice.priority, "created_at": notice.created_at,
                              "read": bool(delivery.read_at), "source": notice.source})
        return items

    # The phone number is hashed so it never appears in a cache key.
    owner = hashlib.sha256(phone.encode()).hexdigest()[:16]
    items = cache.fetch("messages", school_id, f"{owner}:{limit}:{offset}", 3600, load)
    return {"messages": items, "limit": limit, "offset": offset}


@parent_router.post("/messages/{notice_id}/read")
def mark_message_read(notice_id: int, payload=Depends(require_role("parent")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); phone = payload["sub"]
    row = db.exec(select(NoticeDelivery).where(NoticeDelivery.school_id == school_id,
        NoticeDelivery.notice_id == notice_id, NoticeDelivery.recipient_phone == phone,
        NoticeDelivery.recipient_type == "parent", NoticeDelivery.channel == "in_app")).first()
    if not row: raise HTTPException(status_code=404)
    row.read_at = datetime.utcnow().isoformat() + "Z"; db.add(row); db.commit()
    return {"read": True}


@parent_router.get("/notification-settings")
def get_notification_settings(payload=Depends(require_role("parent")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); phone = payload["sub"]
    pref = db.exec(select(NotificationPreference).where(NotificationPreference.school_id == school_id,
        NotificationPreference.phone == phone)).first()
    masked = phone[:5] + "••••" if len(phone) > 5 else "••••"
    return {"phone": masked, "in_app_enabled": True, "sms_enabled": True,
            "push_enabled": bool(pref and pref.push_enabled), "push_available": False,
            "note": "Push notifications are not enabled in this app build. In-app and SMS notices remain available."}


@parent_router.put("/notification-settings")
def update_notification_settings(data: PreferenceIn, payload=Depends(require_role("parent")), db: Session = Depends(get_session)):
    # Push is intentionally unavailable: do not persist an enabled state that
    # the app cannot honour.
    if data.push_enabled:
        raise HTTPException(status_code=409, detail="Push notifications are not enabled in this build")
    school_id = scoped_school_id(payload); phone = payload["sub"]
    pref = db.exec(select(NotificationPreference).where(NotificationPreference.school_id == school_id,
        NotificationPreference.phone == phone)).first()
    if not pref:
        pref = NotificationPreference(school_id=school_id, phone=phone, push_enabled=False)
    pref.push_enabled = False; db.add(pref); db.commit()
    return {"push_enabled": False, "push_available": False}


@teacher_router.get("/messages")
def teacher_messages(payload=Depends(require_role("teacher")), db: Session = Depends(get_session)):
    school_id = scoped_school_id(payload); phone = payload.get("phone")
    if not phone:
        teacher = db.get(Teacher, int(payload["sub"])); phone = teacher.phone if teacher else ""
    rows = db.exec(select(NoticeDelivery).where(NoticeDelivery.school_id == school_id,
        NoticeDelivery.recipient_type == "teacher", NoticeDelivery.recipient_phone == phone,
        NoticeDelivery.channel == "in_app").order_by(NoticeDelivery.id.desc()).limit(100)).all()
    messages = []
    for row in rows:
        notice = db.get(Notice, row.notice_id)
        if notice and notice.audience_type == "teachers" and notice.school_id == school_id:
            messages.append({"id": notice.id, "subject": notice.subject, "body": notice.body,
                             "priority": notice.priority, "created_at": notice.created_at})
    return {"messages": messages}


__all__ = ["admin_router", "parent_router", "teacher_router"]
