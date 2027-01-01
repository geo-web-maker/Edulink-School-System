"""Shared notice/notification delivery service.

SMS is sent through the configured provider in a background task. In-app
messages are persisted first so request success never depends on the SMS
provider. Push delivery is deliberately disabled until push credentials are
provisioned and the per-school native app enables it.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from sqlmodel import Session, select

from ..database import engine
from .school_access import is_disabled
from .school_db import open_school_session
from ..models import Notice, NoticeDelivery, Student, Teacher
from ..config import ENVIRONMENT, EGOSMS_PASSWORD, EGOSMS_USERNAME
from ..services.sms import send_sms


class SmsCreditsLow(Exception):
    def __init__(self, estimate: int, available: int):
        self.estimate = estimate
        self.available = available
        super().__init__("Not enough SMS credits")


def _now() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def resolve_recipients(db: Session, school_id: int, audience: dict[str, Any]) -> list[tuple[str, str]]:
    kind = str(audience.get("type") or audience.get("audience_type") or "").strip()
    value = audience.get("value") or audience.get("audience_value")
    if kind == "school_parents":
        students = db.exec(select(Student).where(Student.school_id == school_id)).all()
        return sorted({("parent", s.parent_phone) for s in students if s.parent_phone})
    if kind == "class":
        students = db.exec(select(Student).where(Student.school_id == school_id, Student.class_name == str(value or ""))).all()
        return sorted({("parent", s.parent_phone) for s in students if s.parent_phone})
    if kind == "parent":
        phone = str(value or "")
        exists = db.exec(select(Student.id).where(Student.school_id == school_id, Student.parent_phone == phone)).first()
        return [("parent", phone)] if exists else []
    if kind == "teachers":
        teachers = db.exec(select(Teacher).where(Teacher.school_id == school_id, Teacher.can_teach.is_(True),
            Teacher.active.is_(True), Teacher.removed_at.is_(None))).all()
        return sorted({("teacher", t.phone) for t in teachers if t.phone})
    raise ValueError("Unsupported notice audience")


def create_notice(db: Session, school_id: int, audience: dict[str, Any], subject: str, body: str,
                  channels: list[str] | None = None, priority: str = "general", source: str = "manual",
                  created_by: str = "system", send_at: str | None = None) -> tuple[Notice, int, int]:
    recipients = resolve_recipients(db, school_id, audience)
    selected = set(channels or ["in_app"])
    selected.add("in_app")
    selected.intersection_update({"in_app", "sms", "push"})
    if priority == "urgent" and audience.get("type") in {"school_parents", "class", "parent"}:
        selected.add("sms")
    # Push is intentionally unavailable in this release. Keep a skipped row
    # rather than implying that a token or device received the notice.
    selected_order = [c for c in ("in_app", "sms", "push") if c in selected]
    notice = Notice(
        school_id=school_id, audience_type=str(audience.get("type") or audience.get("audience_type")),
        audience_value=str(audience.get("value") or audience.get("audience_value") or "") or None,
        subject=subject.strip(), body=body.strip(), priority=priority,
        channels_json=json.dumps(selected_order), send_at=send_at, status="scheduled" if send_at else "sending",
        created_by=str(created_by), source=source,
    )
    db.add(notice)
    db.flush()
    sms_count = 0
    for recipient_type, phone in recipients:
        for channel in selected_order:
            if channel == "push":
                status, error = "skipped", "Push notifications are disabled in this build"
            elif channel == "in_app":
                status, error = "delivered", ""
            else:
                status, error = "queued", ""
                sms_count += 1
            db.add(NoticeDelivery(school_id=school_id, notice_id=notice.id,
                recipient_type=recipient_type, recipient_phone=phone, channel=channel,
                status=status, error=error, sent_at=_now() if status == "delivered" else None))
    db.flush()
    return notice, len(recipients), sms_count


async def dispatch_notice(notice_id: int, school_id: int) -> dict[str, int]:
    """Claim queued rows transactionally before provider calls to avoid duplicate SMS.

    Claims older than 15 minutes are recoverable after a worker crash. A second
    overlapping worker sees no queued/stale deliveries and exits without sending.
    """
    from datetime import timedelta
    if not (EGOSMS_USERNAME and EGOSMS_PASSWORD) and ENVIRONMENT != "development":
        return {"sent": 0, "failed": 0}
    cutoff = (datetime.utcnow() - timedelta(minutes=15)).replace(microsecond=0).isoformat() + "Z"
    with open_school_session(engine, school_id) as db:
        if is_disabled(db, school_id):
            return {"sent": 0, "failed": 0}
        notice = db.exec(select(Notice).where(Notice.id == notice_id, Notice.school_id == school_id)).first()
        if not notice or notice.status in {"cancelled", "sent"}:
            return {"sent": 0, "failed": 0}
        rows = db.exec(select(NoticeDelivery).where(NoticeDelivery.school_id == school_id,
            NoticeDelivery.notice_id == notice_id, NoticeDelivery.channel == "sms",
            (NoticeDelivery.status == "queued") | ((NoticeDelivery.status == "sending") & (NoticeDelivery.claimed_at <= cutoff)))).all()
        for row in rows:
            row.status = "sending"; row.claimed_at = _now(); db.add(row)
        notice.status = "dispatching"; db.add(notice)
        db.commit()
        claimed = [(row.id, row.recipient_phone) for row in rows]
    sent = failed = 0
    for delivery_id, phone in claimed:
        ok = await send_sms(phone, f"{notice.subject}: {notice.body}")
        if not ok:
            ok = await send_sms(phone, f"{notice.subject}: {notice.body}")
        with open_school_session(engine, school_id) as db:
            row = db.exec(select(NoticeDelivery).where(NoticeDelivery.id == delivery_id,
                NoticeDelivery.school_id == school_id)).first()
            if row:
                row.status = "sent" if ok else "failed"
                row.error = "" if ok else "SMS provider did not confirm delivery after retry"
                row.sent_at = _now() if ok else None
                row.claimed_at = None
                db.add(row); db.commit()
        sent += int(ok); failed += int(not ok)
    with open_school_session(engine, school_id) as db:
        notice = db.exec(select(Notice).where(Notice.id == notice_id, Notice.school_id == school_id)).first()
        if notice:
            remaining = db.exec(select(NoticeDelivery).where(NoticeDelivery.school_id == school_id,
                NoticeDelivery.notice_id == notice_id, NoticeDelivery.channel == "sms",
                NoticeDelivery.status.in_(["queued", "sending"]))).all()
            if not remaining:
                failed_rows = db.exec(select(NoticeDelivery.id).where(NoticeDelivery.school_id == school_id,
                    NoticeDelivery.notice_id == notice_id, NoticeDelivery.channel == "sms",
                    NoticeDelivery.status == "failed")).all()
                notice.status = "failed" if failed_rows else "sent"
                db.add(notice); db.commit()
    return {"sent": sent, "failed": failed}


def due_notice_ids(db: Session, school_id: int | None = None) -> list[tuple[int, int]]:
    now = _now()
    query = select(Notice).where(Notice.status == "scheduled", Notice.send_at <= now)
    if school_id is not None:
        query = query.where(Notice.school_id == school_id)
    return [(row.id, row.school_id) for row in db.exec(query).all()]
