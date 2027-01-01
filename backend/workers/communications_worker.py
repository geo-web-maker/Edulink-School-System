"""Dispatch due scheduled notices. Run via cron/systemd every minute.

Example: python -m backend.workers.communications_worker
"""
import asyncio
from sqlmodel import Session
from ..database import engine
from ..services.monitoring import heartbeat
from ..services.school_db import school_sessions
from ..services.notifications import due_notice_ids, dispatch_notice

async def run_once() -> dict[str, int]:
    jobs = []
    with Session(engine) as db:
        for school_id, school_db in school_sessions(db):
            jobs.extend(due_notice_ids(school_db, school_id))
    sent = failed = processed = 0
    for notice_id, school_id in jobs:
        result = await dispatch_notice(notice_id, school_id)
        sent += result.get("sent", 0)
        failed += result.get("failed", 0)
        processed += 1
    with Session(engine) as db:
        heartbeat(db, "communications", ok=not failed, detail=f"{failed} failed" if failed else "")
    return {"processed": processed, "sent": sent, "failed": failed}

if __name__ == "__main__":
    print(asyncio.run(run_once()))
