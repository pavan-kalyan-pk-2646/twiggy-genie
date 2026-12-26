"""Find, compare, choose and add in one go, with progress steps that match what really ran, and an activity log that identifies nobody."""
import pytest
from sqlalchemy import inspect, select

from app.config import get_settings
from app.db import get_engine, session_scope
from app.models import ToolRun

from .test_agent import Chat


@pytest.fixture
def chat(world, customer):
    return lambda **kw: Chat(customer(**kw))


def test_finds_compares_and_adds_the_best_with_reasons(chat):
    g = chat()
    said = g.say("Find me something spicy under ₹300 and add the best option to my cart")
    names = [t["name"] for t in g.tools]
    assert names[0] == "search_restaurants" and "get_menu" in names and names[-2:] == ["add_to_cart", "preview_order"]
    assert len(g.cart()) == 1 and g.orders() == []  # adding was asked for; ordering was not
    assert "I compared" in said and "Shall I place the order?" in said
    chosen = g.c.get("/api/cart").json()
    assert chosen["totals"]["total"] <= 300 and chosen["items"][0]["spice_level"] == 3


def test_progress_steps_follow_the_real_order_of_work(chat):
    g = chat()
    g.say("find paneer tikka and add the best one")
    steps = [d["name"] for e, d in g.events if e in ("phase", "tool_end")]
    assert steps[0] == "understand_request" and steps.index("get_menu") < steps.index("compare_options") < steps.index("add_to_cart")
    done = next(d for e, d in g.events if e == "done")
    assert done["tool_calls"] == len(g.tools)  # thinking steps are not counted as tools


def test_nothing_is_added_when_a_stated_wish_cannot_be_met(chat):
    g = chat()
    said = g.say("find spicy dal tadka and add the best option")  # it is mild
    assert g.cart() == {} and "couldn't find" in said and "compare_options" not in [d["name"] for e, d in g.events if e == "phase"]


def test_asks_before_replacing_another_kitchens_cart(chat):
    g = chat()
    g.say("order fried rice")
    assert "Shall I replace it?" in g.say("find the best paneer tikka and add it") and g.cart() == {"Fried Rice": 1}
    g.say("yes")
    assert g.cart() == {"Paneer Tikka": 1}


def test_every_tool_run_is_logged_without_identifying_anyone(chat, customer):
    g = chat(diet="veg")
    g.say("order dal tadka")
    with session_scope() as s:
        rows = list(s.scalars(select(ToolRun).order_by(ToolRun.id)))
    assert [r.tool for r in rows] == [t["name"] for t in g.tools] and {r.source for r in rows} == {"agent"}
    assert {c["name"] for c in inspect(get_engine()).get_columns("tool_runs")} == {"id", "source", "tool", "ok", "error_code", "ms", "created_at"}
    act = customer().get("/api/evaluation").json()["activity"]
    assert sum(t["runs"] for t in act["tools"]["totals"]) == len(rows)
    assert any(r["route"] == "POST /api/eval/token" for r in act["api"]["routes"])
    assert str(g.uid) not in str(act)


def test_activity_can_be_limited_to_admins(world, customer, monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_emails", "boss@example.com")
    assert customer().get("/api/evaluation").json()["activity"] is None


def test_mcp_refusals_are_logged_with_their_reason(world, customer):
    from app.mcp_server import _execute
    from app.tools import TOOLS
    c = customer(diet="veg")
    with pytest.raises(Exception, match="DIET_VIOLATION"):
        _execute(TOOLS["add_to_cart"], c.user_id, {"dish_id": str(world.d["Chicken Curry"])})
    with session_scope() as s:
        r = s.scalar(select(ToolRun))
        assert (r.source, r.tool, r.ok, r.error_code) == ("mcp", "add_to_cart", False, "DIET_VIOLATION")
