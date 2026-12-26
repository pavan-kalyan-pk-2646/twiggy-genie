"""Single source of time, so opening hours and expiry can be tested deterministically."""
from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
_fixed: datetime | None = None


def now() -> datetime:
    return _fixed or datetime.now(timezone.utc)


def now_ist() -> datetime:
    return now().astimezone(IST)


def freeze(at: datetime | None) -> None:
    """Pin the clock (tests and evaluations only). Pass None to release it."""
    global _fixed
    _fixed = at
