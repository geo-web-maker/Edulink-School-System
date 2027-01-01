"""Send subscription expiry warnings to school owners.

Run daily (and after failures) from cron/systemd:
    python -m backend.workers.subscription_notices_worker

The worker sends the 14-day and 3-day reminders once per access_end date,
with a unique database key and reclaimable delivery claims. Failed attempts
remain eligible for retry on subsequent runs while the subscription is active.
"""
from datetime import date, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ..database import engine
from ..services.monitoring import heartbeat
from ..models import School, Teacher, SubscriptionNoticeLog
from ..services.school_db import open_school_session
from ..services.sms import send_sms
from ..services.clock import school_today


def _days_left(access_end: str, today: date) -> int | None:
    try:
        return (date.fromisoformat(access_end[:10]) - today).days
    except (TypeError, ValueError):
        return None


def _warning_for_days_left(days_left: int | None) -> int | None:
    """Catch up within each warning window if a scheduled run was missed."""
    if days_left is None or days_left < 0 or days_left > 14:
        return None
    return 3 if days_left <= 3 else 14


def _claim_notice(db: Session, school_id: int, access_end: str, warn_days: int) -> SubscriptionNoticeLog | None:
    now = datetime.utcnow()
    now_text = now.replace(microsecond=0).isoformat() + "Z"
    stale_before = (now - timedelta(minutes=15)).replace(microsecond=0).isoformat() + "Z"
    row = db.exec(select(SubscriptionNoticeLog).where(
        SubscriptionNoticeLog.school_id == school_id,
        SubscriptionNoticeLog.access_end == access_end,
        SubscriptionNoticeLog.warn_days == warn_days,
    )).first()
    if row is None:
        row = SubscriptionNoticeLog(school_id=school_id, access_end=access_end,
            warn_days=warn_days, status="sending", claimed_at=now_text)
        db.add(row)
        try:
            db.commit()
            db.refresh(row)
            return row
        except IntegrityError:
            db.rollback()
            return None  # another worker acquired the unique delivery key
    if row.status == "sent":
        return None
    if row.status == "sending" and row.claimed_at and row.claimed_at > stale_before:
        return None
    row.status = "sending"
    row.claimed_at = now_text
    row.error = ""
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


async def run_once(today: date | None = None) -> dict[str, int]:
    today = today or school_today()
    sent = failed = skipped = 0
    with Session(engine) as db:
        schools = db.exec(select(School).where(School.access_end != None)).all()  # noqa: E711
        for school in schools:
            days_left = _days_left(school.access_end or "", today)
            # Catch up if cron did not run on the exact 14/3-day boundary.
            # Failed claims are retried by _claim_notice; the 3-day window
            # takes priority over a still-failed 14-day notice.
            warn_days = _warning_for_days_left(days_left)
            if school.disabled_at or warn_days not in (14, 3):
                skipped += 1
                continue

            claim = _claim_notice(db, school.id, school.access_end, warn_days)
            if claim is None:
                skipped += 1
                continue

            try:
                with open_school_session(engine, school.id) as school_db:
                    owner = school_db.exec(select(Teacher).where(
                        Teacher.school_id == school.id, Teacher.is_owner.is_(True),
                        Teacher.active.is_(True), Teacher.removed_at.is_(None),
                    )).first()
            except Exception:  # one unreachable school must not stop the others
                owner = None
            if not owner or not owner.phone:
                delivered = False
                error = "Active school owner phone is not configured"
            else:
                text = (f"EduLink subscription reminder: {school.name} is due to expire in "
                    f"{warn_days} days on {school.access_end[:10]}. Please contact EduLink or arrange renewal.")
                delivered = await send_sms(owner.phone, text)
                error = "SMS provider did not confirm delivery" if not delivered else ""

            claim.status = "sent" if delivered else "failed"
            claim.sent_at = datetime.utcnow().replace(microsecond=0).isoformat() + "Z" if delivered else None
            claim.error = error[:500]
            db.add(claim)
            db.commit()
            if delivered:
                sent += 1
            else:
                failed += 1
    with Session(engine) as db:
        heartbeat(db, "subscription_notices", ok=not failed, detail=f"{failed} failed" if failed else "")
    return {"sent": sent, "failed": failed, "skipped": skipped}


if __name__ == "__main__":
    import asyncio
    print(asyncio.run(run_once()))
