"""Request measurements and staff-activity marks, buffered in memory.

Numbers are collected per process and written to the database about once a
minute, so measuring a request does not itself cost a database write.
"""
from __future__ import annotations

import contextvars
import logging
import threading
import time
from datetime import datetime

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

log = logging.getLogger("edulink.metrics")

# A one-item list so worker threads (sync endpoints) share the same counter.
query_counter: contextvars.ContextVar[list[int] | None] = contextvars.ContextVar("query_counter", default=None)

FLUSH_SECONDS = 60
_lock = threading.Lock()
_stats: dict[tuple[str, str], dict[str, float]] = {}
_staff: dict[int, dict[str, str]] = {}
_last_flush = time.monotonic()


@event.listens_for(Engine, "before_cursor_execute")
def _count_query(*_args):
    counter = query_counter.get()
    if counter is not None:
        counter[0] += 1


def _now() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def record(route: str, status_code: int, elapsed_ms: float, queries: int) -> None:
    key = (datetime.utcnow().strftime("%Y-%m-%dT%H"), route)
    with _lock:
        row = _stats.setdefault(key, {"count": 0, "errors": 0, "total_ms": 0.0, "max_ms": 0.0, "queries": 0})
        row["count"] += 1
        row["errors"] += 1 if status_code >= 500 else 0
        row["total_ms"] += elapsed_ms
        row["max_ms"] = max(row["max_ms"], elapsed_ms)
        row["queries"] += queries


def note_staff(school_id: int, role: str) -> None:
    with _lock:
        seen = _staff.setdefault(school_id, {})
        seen["last"] = _now()
        if role == "admin":
            seen.setdefault("admin", seen["last"])


def due() -> bool:
    return time.monotonic() - _last_flush >= FLUSH_SECONDS


def reset() -> None:
    with _lock:
        _stats.clear()
        _staff.clear()


def flush(engine) -> None:
    """Add the buffered numbers to the database. Never raises."""
    global _last_flush
    from ..models import RequestStat, SchoolActivity
    with _lock:
        stats, staff = dict(_stats), dict(_staff)
        _stats.clear()
        _staff.clear()
        _last_flush = time.monotonic()
    token = query_counter.set(None)
    try:
        with Session(engine) as db:
            for (hour, route), values in stats.items():
                row = db.exec(select(RequestStat).where(RequestStat.hour == hour, RequestStat.route == route)).first()
                row = row or RequestStat(hour=hour, route=route)
                row.count += int(values["count"])
                row.errors += int(values["errors"])
                row.total_ms += values["total_ms"]
                row.max_ms = max(row.max_ms, values["max_ms"])
                row.queries += int(values["queries"])
                db.add(row)
            for school_id, seen in staff.items():
                row = db.exec(select(SchoolActivity).where(SchoolActivity.school_id == school_id)).first()
                row = row or SchoolActivity(school_id=school_id)
                row.staff_last_seen_at = seen["last"]
                row.admin_first_seen_at = row.admin_first_seen_at or seen.get("admin")
                db.add(row)
            db.commit()
    except Exception as error:  # measurements are best-effort
        log.warning("Could not save measurements: %s", type(error).__name__)
    finally:
        query_counter.reset(token)
