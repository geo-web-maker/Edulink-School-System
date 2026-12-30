"""School-facing calendar helpers.

The product defaults to East Africa Time for date-only school operations.
Deployments outside that region can set EDULINK_TIMEZONE to an IANA zone.
Persisted audit timestamps remain UTC; due dates, attendance days and expiry
warnings use this calendar date to avoid midnight drift between UTC and schools.
"""
from datetime import date, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from ..config import EDULINK_TIMEZONE


def school_now() -> datetime:
    try:
        zone = ZoneInfo(EDULINK_TIMEZONE)
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("Africa/Kampala")
    return datetime.now(zone)


def school_today() -> date:
    return school_now().date()


def school_today_iso() -> str:
    return school_today().isoformat()
