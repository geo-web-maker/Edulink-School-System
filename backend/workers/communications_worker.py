"""Dispatch due scheduled notices. Run via cron/systemd every minute.

Example: python -m backend.workers.communications_worker
"""
import asyncio
import logging
from sqlmodel import Session
from ..database import engine
from ..services.monitoring import heartbeat
from ..services.school_db import school_sessions
from ..services.notifications import due_notice_ids, dispatch_notice

log = logging.getLogger(__name__)

async def run_once() -> dict[str, int]:
    jobs = []
    with Session(engine) as db:
        for school_id, school_db in school_sessions(db):
            try:
                jobs.extend(due_notice_ids(school_db, school_id))
            except Exception as error:  # one broken school must not stop the others
                log.error("School %s notices skipped: %s", school_id, type(error).__name__)
    sent = failed = processed = 0
    for notice_id, school_id in jobs:
        try:
            result = await dispatch_notice(notice_id, school_id)
        except Exception as error:
            log.error("School %s notice %s failed: %s", school_id, notice_id, type(error).__name__)
            failed += 1
            continue
        sent += result.get("sent", 0)
        failed += result.get("failed", 0)
        processed += 1
    with Session(engine) as db:
        heartbeat(db, "communications", ok=not failed, detail=f"{failed} failed" if failed else "")
    return {"processed": processed, "sent": sent, "failed": failed}

if __name__ == "__main__":
    print(asyncio.run(run_once()))
