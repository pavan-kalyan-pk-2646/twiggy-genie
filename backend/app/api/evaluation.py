"""Read-only data for the evaluation dashboard. No customer data: only the catalogue, the agent setup and saved evaluation reports."""
from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter
from sqlalchemy import func, select

from ..agent.providers import describe_provider
from ..models import Dish, Restaurant
from ..config import get_settings
from ..services import activity, catalog
from ..services.guardrails import looks_like_injection
from ..tools import TOOLS
from .deps import CurrentUser, Db

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])
REPORTS = Path(__file__).resolve().parents[2] / "evals" / "reports"
KEEP = ("id", "scenario", "passed", "graded", "failures", "violations", "tool_calls", "tools", "latency_ms", "turns", "replies")


def _suite(name: str) -> dict | None:
    f = REPORTS / f"{name}.json"
    if not f.is_file():
        return None
    data = json.loads(f.read_text("utf-8"))
    return {"meta": data["meta"], "summary": data["summary"], "results": [{k: r.get(k) for k in KEEP} for r in data["results"]]}


@router.get("")
def evaluation(user: CurrentUser, db: Db) -> dict:
    shown = catalog.listed(db)
    texts = list(db.scalars(select(Restaurant.description).where(shown)))
    log = REPORTS / "history.jsonl"
    runs = [json.loads(x) for x in log.read_text("utf-8").splitlines() if x.strip()][-20:] if log.is_file() else []
    admins = {e.strip().lower() for e in get_settings().admin_emails.split(",") if e.strip()}
    allowed = not admins or user.email in admins
    return {
        "activity": {"api": activity.api.snapshot(), "tools": activity.tools(db), "totals": activity.totals(db)} if allowed else None,
        "agent": describe_provider(),
        "catalogue": {
            "source": db.scalar(select(Restaurant.source).where(shown).limit(1)), "restaurants": len(texts),
            "dishes": db.scalar(select(func.count(Dish.id)).join(Restaurant).where(shown)),
            "closed": db.scalar(select(func.count(Restaurant.id)).where(shown, Restaurant.accepting_orders.is_(False))),
            "withheld_descriptions": sum(looks_like_injection(t) for t in texts),
            "dishes_without_allergen_data": db.scalar(select(func.count(Dish.id)).join(Restaurant).where(shown, Dish.allergens_known.is_(False)))},
        "tools": [{"name": t.name, "description": t.description, "read_only": t.read_only, "destructive": t.destructive} for t in TOOLS.values()],
        "suites": {k: v for k in ("official", "report") if (v := _suite(k))}, "history": runs}
