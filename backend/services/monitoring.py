"""Health checks, the error log and the school-by-school overview.

Privacy rule for everything written here: no student names, marks or phone
numbers. Exceptions are recorded by type and code location only, because their
messages can contain the values being saved.
"""
from __future__ import annotations

import logging
import secrets
import time
import traceback
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, text
from sqlmodel import Session, delete, select

from .. import config
from .school_db import across_schools, database_status
from . import backups
from ..models import SchoolDatabase
from ..models import (DeviceSyncStatus, Heartbeat, MobileBuild, Notice, NoticeDelivery, ReportJob, RequestStat, School,
                      SchoolActivity, SchoolDomain, Student, SuperadminAccount, SystemEvent, Teacher)
from .cache import cache
from .delivery_storage import storage_ready

log = logging.getLogger("edulink.monitoring")

EVENT_DAYS = 60
STAT_DAYS = 90
ALERT_REPEAT_HOURS = 6
# name -> (label, minutes after which a silent worker counts as stopped)
WORKERS = {
    "communications": ("Scheduled messages worker", 10),
    "subscription_notices": ("Subscription reminder worker", 26 * 60),
    "monitor": ("Monitoring worker", 20),
}


def iso(moment: datetime) -> str:
    return moment.replace(microsecond=0).isoformat() + "Z"


def ago(**delta) -> str:
    return iso(datetime.utcnow() - timedelta(**delta))


def record_error(engine, *, path: str, status_code: int, school_id: int | None,
                 error: BaseException | None = None) -> str:
    """Store one server error and return the reference a user can quote."""
    reference = secrets.token_hex(4).upper()
    message = "Server returned an error"
    if error is not None:
        frames = traceback.extract_tb(error.__traceback__)
        own = [f for f in frames if "backend" in f.filename] or frames
        where = f" at {own[-1].filename.split('backend')[-1].lstrip('/')}:{own[-1].lineno}" if own else ""
        message = f"{type(error).__name__}{where}"
    log.error("Error %s on %s: %s", reference, path, message)
    try:
        with Session(engine) as db:
            db.add(SystemEvent(level="error", source="api", school_id=school_id, path=path,
                               status_code=status_code, reference=reference, message=message))
            db.commit()
    except Exception as save_error:
        log.error("Could not store error %s: %s", reference, type(save_error).__name__)
    return reference


def heartbeat(db: Session, name: str, ok: bool = True, detail: str = "") -> None:
    row = db.get(Heartbeat, name) or Heartbeat(name=name)
    row.last_run_at, row.ok, row.detail = iso(datetime.utcnow()), ok, detail[:200]
    db.add(row)
    db.commit()


def _check(key: str, label: str, status: str, detail: str, **numbers) -> dict:
    return {"key": key, "label": label, "status": status, "detail": detail, **numbers}


def database_check(db: Session) -> dict:
    started = time.perf_counter()
    try:
        db.exec(text("SELECT 1"))
    except Exception as error:
        return _check("database", "Database", "down", type(error).__name__)
    elapsed = round((time.perf_counter() - started) * 1000, 1)
    numbers = {"latency_ms": elapsed}
    detail = f"Answered in {elapsed} ms"
    if db.get_bind().dialect.name == "postgresql":
        try:
            used, limit = db.exec(text(
                "SELECT (SELECT count(*) FROM pg_stat_activity), current_setting('max_connections')::int")).one()
            numbers.update(connections=used, max_connections=limit)
            detail += f", {used} of {limit} connections in use"
        except Exception:
            db.rollback()
    busy = numbers.get("connections", 0) > 0.8 * numbers.get("max_connections", 1e9)
    return _check("database", "Database", "warning" if elapsed > 500 or busy else "ok", detail, **numbers)


def _minutes_since(value: str | None) -> float:
    try:
        moment = datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except ValueError:
        return 0
    if moment.tzinfo:
        moment = moment.astimezone(timezone.utc).replace(tzinfo=None)
    return (datetime.utcnow() - moment).total_seconds() / 60


def queue_check(db: Session) -> dict:
    """How long the oldest queued SMS or report has been waiting."""
    waits = [_minutes_since(created) for created in across_schools(
        db, select(ReportJob.created_at).where(ReportJob.status == "queued"))]
    queued = across_schools(db, select(Notice.send_at, Notice.created_at).join(
        NoticeDelivery, NoticeDelivery.notice_id == Notice.id).where(
        NoticeDelivery.channel == "sms", NoticeDelivery.status == "queued",
        Notice.status != "cancelled").distinct())
    # A notice scheduled for later is not waiting yet (negative minutes).
    waits += [_minutes_since(send_at or created_at) for send_at, created_at in queued]
    longest = round(max([w for w in waits if w > 0], default=0))
    return _check("queue", "Queued jobs", "warning" if longest > 15 else "ok",
                  f"Oldest has waited {longest} minutes" if longest else "Nothing waiting",
                  oldest_minutes=longest)


def backup_status(db: Session) -> list[dict]:
    """Newest successful backup of each database, from the app or GitHub."""
    names = dict(db.exec(select(School.id, School.name)).all())
    targets = [("central", "Central database")] + [
        (f"school-{row.school_id}", names.get(row.school_id, row.name))
        for row in db.exec(select(SchoolDatabase)).all()]
    beats = {row.name: row for row in db.exec(select(Heartbeat)).all()}
    limit = ago(minutes=max(3 * config.BACKUP_INTERVAL_MINUTES, 180))
    out = []
    for scope, label in targets:
        rows = {source: beats.get(f"backup:{source}:{scope}") for source in ("app", "github")}
        last = max((row.last_run_at for row in rows.values() if row), default="")
        out.append({"scope": scope, "label": label, "last_success": last or None,
                    "stale": bool(last) and last < limit,
                    "app": rows["app"].last_run_at if rows["app"] else None,
                    "github": rows["github"].last_run_at if rows["github"] else None,
                    "failed": [source for source, row in rows.items() if row and not row.ok]})
    return out


def backup_check(db: Session) -> dict:
    if not backups.configured():
        return _check("backups", "Backups", "warning", "Not configured")
    rows = backup_status(db)
    stale = [row["label"] for row in rows if row["stale"]]
    failed = [row["label"] for row in rows if row["failed"]]
    never = [row["label"] for row in rows if not row["last_success"]]
    if stale:
        return _check("backups", "Backups", "down", f"Overdue: {', '.join(stale[:5])}")
    if failed or never:
        return _check("backups", "Backups", "warning", f"Check: {', '.join((failed + never)[:5])}")
    return _check("backups", "Backups", "ok", f"{len(rows)} databases backed up")


def system_health(db: Session) -> list[dict]:
    checks = [_check("api", "API", "ok", "Responding"), database_check(db)]
    if checks[1]["status"] == "down":
        return checks

    beats = {row.name: row for row in db.exec(select(Heartbeat)).all()}
    for name, (label, minutes) in WORKERS.items():
        beat = beats.get(name)
        if not beat:
            checks.append(_check(f"worker:{name}", label, "warning", "Has never reported"))
        elif beat.last_run_at < ago(minutes=minutes):
            checks.append(_check(f"worker:{name}", label, "down", f"Last ran {beat.last_run_at}"))
        else:
            checks.append(_check(f"worker:{name}", label, "ok" if beat.ok else "warning",
                                 beat.detail or f"Last ran {beat.last_run_at}"))

    failed = sum(across_schools(db, select(func.count()).select_from(NoticeDelivery).where(
        NoticeDelivery.channel == "sms", NoticeDelivery.status == "failed",
        NoticeDelivery.claimed_at >= ago(hours=24))))
    if not (config.EGOSMS_USERNAME and config.EGOSMS_PASSWORD):
        checks.append(_check("sms", "SMS provider", "warning", "Credentials are not configured", failed_24h=failed))
    else:
        checks.append(_check("sms", "SMS provider", "warning" if failed else "ok",
                             f"{failed} failed in 24 hours", failed_24h=failed))

    checks.append(queue_check(db))

    names = dict(db.exec(select(School.id, School.name)).all())
    for item in database_status(db):
        if not item["ok"]:
            state, detail = "down", f"Cannot be reached ({item['error']})"
        else:
            size = f", {item['size'] / 1_048_576:.0f} MB" if item["size"] is not None else ""
            state, detail = ("warning" if item["ms"] > 2000 else "ok"), f"{item['name']}: {item['ms']} ms{size}"
        checks.append(_check(f"database:{item['school_id']}",
                             f"Database: {names.get(item['school_id'], item['school_id'])}", state, detail))

    checks.append(backup_check(db))

    checks.append(_check("storage", "File storage", "ok" if storage_ready() else "warning",
                         "Configured" if storage_ready() else "Not configured"))

    builds = db.exec(select(func.count()).select_from(MobileBuild).where(
        MobileBuild.status == "failed", MobileBuild.created_at >= ago(hours=24))).one()
    ready = bool(config.GITHUB_TOKEN and config.GITHUB_REPOSITORY)
    checks.append(_check("builds", "App build service", "warning" if builds or not ready else "ok",
                         f"{builds} failed builds in 24 hours" if ready else "Not configured"))

    state = cache.status()
    detail = f"{state['backend']}, hit rate {state['hit_rate'] if state['hit_rate'] is not None else '—'}%"
    status = "ok" if state.get("ok") and not state.get("evicted") else "warning"
    checks.append(_check("cache", "Cache", status, detail if state.get("ok") else "Not reachable", **{
        key: state.get(key) for key in ("entries", "used_bytes", "max_bytes", "evicted", "hits", "misses")}))
    return checks


def performance(db: Session, hours: int = 24) -> dict:
    since = (datetime.utcnow() - timedelta(hours=hours - 1)).strftime("%Y-%m-%dT%H")
    totals: dict[str, dict] = {}
    for row in db.exec(select(RequestStat).where(RequestStat.hour >= since)).all():
        item = totals.setdefault(row.route, {"route": row.route, "count": 0, "errors": 0, "total_ms": 0.0,
                                             "max_ms": 0.0, "queries": 0})
        for key in ("count", "errors", "total_ms", "queries"):
            item[key] += getattr(row, key)
        item["max_ms"] = max(item["max_ms"], row.max_ms)
    requests = sum(i["count"] for i in totals.values())
    errors = sum(i["errors"] for i in totals.values())
    total_ms = sum(i["total_ms"] for i in totals.values())
    routes = [{"route": i["route"], "count": i["count"], "errors": i["errors"],
               "avg_ms": round(i["total_ms"] / i["count"], 1), "max_ms": round(i["max_ms"], 1),
               "avg_queries": round(i["queries"] / i["count"], 1)} for i in totals.values() if i["count"]]
    routes.sort(key=lambda r: -(r["avg_ms"] * r["count"]))  # where the server spends its time
    return {"hours": hours, "requests": requests,
            "error_rate": round(100 * errors / requests, 2) if requests else 0,
            "avg_ms": round(total_ms / requests, 1) if requests else 0, "routes": routes[:20]}


def school_health(db: Session) -> list[dict]:
    def grouped(query) -> dict:
        return dict(across_schools(db, query))

    def central(query) -> dict:
        return dict(db.exec(query).all())

    failed_sms = grouped(select(NoticeDelivery.school_id, func.count()).where(
        NoticeDelivery.channel == "sms", NoticeDelivery.status == "failed",
        NoticeDelivery.claimed_at >= ago(days=7)).group_by(NoticeDelivery.school_id))
    unsynced = central(select(DeviceSyncStatus.school_id, func.sum(DeviceSyncStatus.pending))
                       .group_by(DeviceSyncStatus.school_id))
    students = grouped(select(Student.school_id, func.count()).group_by(Student.school_id))
    classes = grouped(select(Student.school_id, func.count(func.distinct(Student.class_name)))
                      .group_by(Student.school_id))
    unverified = central(select(SchoolDomain.school_id, func.count()).where(
        SchoolDomain.verified_at.is_(None)).group_by(SchoolDomain.school_id))
    admins = grouped(select(Teacher.school_id, func.count()).where(Teacher.is_admin.is_(True))
                     .group_by(Teacher.school_id))
    activity = {row.school_id: row for row in db.exec(select(SchoolActivity)).all()}

    unreachable = {item["school_id"] for item in database_status(db) if not item["ok"]}
    today = datetime.utcnow().date()
    out = []
    for school in db.exec(select(School).order_by(School.name)).all():
        seen = activity.get(school.id)
        days_left = None
        if school.access_end:
            try:
                days_left = (datetime.fromisoformat(school.access_end[:10]).date() - today).days
            except ValueError:
                pass
        setup = {"admin_created": bool(admins.get(school.id)),
                 "admin_signed_in": bool(seen and seen.admin_first_seen_at),
                 "classes_added": bool(classes.get(school.id)),
                 "students_imported": bool(students.get(school.id))}
        issues = []
        if school.id in unreachable:
            issues.append("Database unreachable")
        if school.disabled_at:
            issues.append("Disabled")
        if school.status == "suspended":
            issues.append("Suspended")
        if days_left is not None and days_left < 0:
            issues.append("Subscription expired")
        elif days_left is not None and days_left <= 14:
            issues.append(f"Subscription ends in {days_left} days")
        if school.sms_credit_balance < config.SMS_CREDIT_LOW:
            issues.append("Low SMS credit")
        if failed_sms.get(school.id):
            issues.append(f"{failed_sms[school.id]} failed SMS this week")
        if unsynced.get(school.id):
            issues.append(f"{unsynced[school.id]} unsynced writes")
        if unverified.get(school.id):
            issues.append("Domain not verified")
        if school.id not in unreachable and not all(setup.values()):
            issues.append("Setup not finished")
        out.append({"id": school.id, "name": school.name,
                    "last_staff_seen_at": seen.staff_last_seen_at if seen else None,
                    "failed_sms": failed_sms.get(school.id, 0), "unsynced": unsynced.get(school.id) or 0,
                    "sms_credits": school.sms_credit_balance, "days_left": days_left,
                    "setup": setup, "issues": issues})
    out.sort(key=lambda s: -len(s["issues"]))
    return out


def prune(db: Session) -> None:
    db.exec(delete(SystemEvent).where(SystemEvent.at < ago(days=EVENT_DAYS)))
    db.exec(delete(RequestStat).where(
        RequestStat.hour < (datetime.utcnow() - timedelta(days=STAT_DAYS)).strftime("%Y-%m-%dT%H")))
    db.commit()


async def send_alerts(db: Session, send) -> int:
    """Text every superadmin about each newly failing check (repeat after a few hours)."""
    sent = 0
    for check in system_health(db):
        if check["status"] != "down":
            continue
        recent = db.exec(select(SystemEvent).where(
            SystemEvent.level == "alert", SystemEvent.source == check["key"],
            SystemEvent.at >= ago(hours=ALERT_REPEAT_HOURS))).first()
        if recent:
            continue
        message = f"EduLink alert: {check['label']} is down. {check['detail']}"
        delivered = False
        for account in db.exec(select(SuperadminAccount)).all():
            if account.phone and await send(account.phone, message):
                delivered = True
                sent += 1
        if delivered:  # an undelivered alert is retried on the next run
            db.add(SystemEvent(level="alert", source=check["key"], message=message))
            db.commit()
    return sent
