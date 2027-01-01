"""Check the platform, text the operator about failures and prune old records.

Run every five minutes from cron/systemd:
    python -m backend.workers.monitor_worker

This cannot report that the whole server is down. Point an outside uptime
checker at /api/health/deep for that.
"""
import asyncio

from sqlmodel import Session

from ..database import engine
from ..services.monitoring import heartbeat, prune, send_alerts
from ..services.sms import send_sms


async def run_once() -> dict[str, int]:
    with Session(engine) as db:
        heartbeat(db, "monitor")
        sent = await send_alerts(db, send_sms)
        prune(db)
    return {"alerts_sent": sent}


if __name__ == "__main__":
    print(asyncio.run(run_once()))
