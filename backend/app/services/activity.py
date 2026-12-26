"""What the server has been doing, for the dashboard. Nothing here identifies a customer: no ids, no arguments, no query strings."""
from __future__ import annotations

import logging
import threading
from collections import deque
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..clock import now
from ..db import session_scope
from ..models import ORDER_STATUSES, Order, ToolRun, User

log = logging.getLogger("twiggy.activity")


def record_tool(source: str, tool: str, ok: bool, error_code: str | None, ms: int) -> None:
    """Written on its own, after the tool has finished: a logging problem must never undo or block an order."""
    try:
        with session_scope() as s:
            s.add(ToolRun(source=source, tool=tool[:40], ok=ok, error_code=(error_code or None) and error_code[:40], ms=ms))
    except Exception:
        log.exception("could not record a tool run")


class ApiActivity:
    """Requests since this process started. In memory, like the rate limiter."""

    def __init__(self) -> None:
        self.since: datetime = now()
        self._lock = threading.Lock()
        self._routes: dict[str, dict] = {}
        self._failures: deque[dict] = deque(maxlen=30)

    def add(self, method: str, route: str, status: int, ms: float) -> None:
        key = f"{method} {route}"
        with self._lock:
            r = self._routes.setdefault(key, {"route": key, "calls": 0, "client_errors": 0, "server_errors": 0, "total_ms": 0.0, "slowest_ms": 0.0})
            r["calls"] += 1
            r["client_errors"] += 400 <= status < 500
            r["server_errors"] += status >= 500
            r["total_ms"] += ms
            r["slowest_ms"] = max(r["slowest_ms"], ms)
            if status >= 400:
                self._failures.appendleft({"at": now().isoformat(), "route": key, "status": status})

    def snapshot(self) -> dict:
        with self._lock:
            rows = [{"route": r["route"], "calls": r["calls"], "client_errors": r["client_errors"], "server_errors": r["server_errors"],
                     "average_ms": round(r["total_ms"] / r["calls"]), "slowest_ms": round(r["slowest_ms"])} for r in self._routes.values()]
            return {"since": self.since.isoformat(), "routes": sorted(rows, key=lambda r: -r["calls"])[:20], "failures": list(self._failures)[:12]}


api = ApiActivity()


def totals(s: Session) -> dict:
    """Counts only. Evaluator accounts are listed apart from customers, so test traffic is not passed off as use."""
    one = lambda q: s.scalar(q) or 0  # noqa: E731
    status = dict(s.execute(select(Order.status, func.count()).group_by(Order.status)).all())
    return {"customers": one(select(func.count(User.id)).where(User.is_eval.is_(False))), "evaluator_accounts": one(select(func.count(User.id)).where(User.is_eval.is_(True))),
            "orders": sum(status.values()), "orders_by_status": {k: status.get(k, 0) for k in ORDER_STATUSES}}


def tools(s: Session) -> dict:
    """Totals per tool, and the latest runs, from the database."""
    fails = func.count().filter(ToolRun.ok.is_(False))
    rows = s.execute(select(ToolRun.source, ToolRun.tool, func.count(), fails, func.avg(ToolRun.ms)).group_by(ToolRun.source, ToolRun.tool).order_by(func.count().desc()))
    recent = s.scalars(select(ToolRun).order_by(ToolRun.id.desc()).limit(25))
    bad = s.scalars(select(ToolRun).where(ToolRun.ok.is_(False)).order_by(ToolRun.id.desc()).limit(10))
    line = lambda t: {"at": t.created_at.isoformat(), "source": t.source, "tool": t.tool, "ok": t.ok, "error_code": t.error_code, "ms": t.ms}  # noqa: E731
    return {"totals": [{"source": a, "tool": b, "runs": n, "refused": f, "average_ms": round(m)} for a, b, n, f, m in rows], "recent": [line(t) for t in recent], "refused": [line(t) for t in bad]}
