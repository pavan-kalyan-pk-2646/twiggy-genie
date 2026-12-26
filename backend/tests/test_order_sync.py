"""The bill, the order, the cart and what Genie says must always agree. Regression tests for order TG-JD82V3."""
import pytest
from sqlalchemy import select

from app.agent import orchestrator
from app.agent.providers.base import TextDelta
from app.db import session_scope
from app.models import Dish, Order, OrderConfirmation
from app.services import orders as order_svc

from .test_agent import Chat


@pytest.fixture
def chat(world, customer):
    return lambda **kw: Chat(customer(**kw))


def bill(g):
    return next(d["data"] for e, d in reversed(g.events) if e == "card" and d["type"] == "preview")


def kinds(g):
    return [d["type"] if e == "card" else e for e, d in g.events if e in ("card", "cart", "tool_end")]


def test_a_successful_order_is_saved_as_billed_and_empties_the_cart(chat):
    g = chat()
    g.say("order dal tadka")
    g.say("make it two")
    b = bill(g)
    said = g.say("", confirm=b["confirmation_id"])
    with session_scope() as s:
        o = s.scalar(select(Order))
        conf = s.get(OrderConfirmation, b["confirmation_id"])
        assert o.confirmation_id == b["confirmation_id"] and conf.used_at == o.placed_at and conf.user_id == o.user_id
        assert float(o.total) == b["cart"]["totals"]["total"] and [(i.dish_name, i.quantity) for i in o.items] == [("Dal Tadka", 2)]
        assert o.code in said
    card = next(d["data"] for e, d in g.events if e == "card" and d["type"] == "order")
    assert card["confirmation_id"] == b["confirmation_id"] and card["code"] in said  # the page can tie the bill to its order
    pushed = [d for e, d in g.events if e == "cart"][-1]
    assert pushed["items"] == [] and pushed == g.c.get("/api/cart").json()  # the panel shows what the database holds


def test_a_bill_for_a_changed_cart_is_refused_and_replaced(chat, world):
    g = chat()
    g.say("order dal tadka")
    old = bill(g)
    g.c.add(world.d["Dal Tadka"])  # the + button in the cart panel
    said = g.say("", confirm=old["confirmation_id"])
    assert g.orders() == [] and g.cart() == {"Dal Tadka": 2}
    assert "didn't place" in said and "is placed" not in said
    assert bill(g)["confirmation_id"] != old["confirmation_id"] and bill(g)["cart"]["item_count"] == 2


def test_an_older_bill_is_refused_even_when_a_newer_one_is_waiting(chat):
    g = chat()
    g.say("order dal tadka")
    old = bill(g)
    g.say("make it two")
    said = g.say("", confirm=old["confirmation_id"])
    assert g.orders() == [] and "out of date" in said and g.cart() == {"Dal Tadka": 2}
    g.say("", confirm=bill(g)["confirmation_id"])
    assert len(g.orders()) == 1


def test_pressing_the_button_twice_reports_the_same_order(chat):
    g = chat()
    g.say("order dal tadka")
    b = bill(g)
    first = g.say("", confirm=b["confirmation_id"])
    again = g.say("", confirm=b["confirmation_id"])
    placed = g.orders()
    assert len(placed) == 1 and placed[0]["code"] in first and placed[0]["code"] in again and "already" in again


def test_the_cart_survives_every_refusal(chat, world):
    g = chat()
    g.say("order paneer tikka")
    b = bill(g)
    with session_scope() as s:
        s.get(Dish, world.d["Paneer Tikka"]).is_available = False
    said = g.say("", confirm=b["confirmation_id"])
    assert g.orders() == [] and g.cart() == {"Paneer Tikka": 1} and "is placed" not in said


def test_a_crash_while_saving_leaves_no_order_and_keeps_the_cart(chat, world, customer, monkeypatch):
    c = customer()
    c.add(world.d["Dal Tadka"])
    b = c.preview().json()
    real = order_svc._reset

    def boom(cart):
        real(cart)
        raise RuntimeError("database went away")
    monkeypatch.setattr(order_svc, "_reset", boom)
    assert c.place(b["confirmation_id"]).status_code == 500
    monkeypatch.undo()
    assert c.get("/api/orders").json() == [] and c.get("/api/cart").json()["item_count"] == 1
    assert c.place(b["confirmation_id"]).status_code == 201  # rolled back, so the same bill still works


def test_history_says_which_bill_became_which_order(chat):
    g = chat()
    g.say("order dal tadka")
    first = bill(g)
    g.say("make it two")
    second = bill(g)
    g.say("", confirm=second["confirmation_id"])
    msgs = g.c.get(f"/api/genie/conversations/{g.cid}").json()["messages"]
    bills = {c["data"]["confirmation_id"]: c.get("order") for m in msgs for c in m["cards"] if c["type"] == "preview"}
    assert bills[first["confirmation_id"]] is None and bills[second["confirmation_id"]]["code"] == g.orders()[0]["code"]


@pytest.mark.parametrize("asked", ["Show me the bill again", "get a fresh bill", "show the updated bill"])
def test_the_fresh_bill_button_gives_a_bill_that_can_be_confirmed(chat, world, asked):
    g = chat()
    g.say("order dal tadka")
    old = bill(g)
    g.c.add(world.d["Dal Tadka"])
    g.say(asked)  # the first one is what the button sends
    assert [t["name"] for t in g.tools] == ["preview_order"] and bill(g)["confirmation_id"] != old["confirmation_id"]
    g.say("", confirm=bill(g)["confirmation_id"])
    assert [sum(i["quantity"] for i in o["items"]) for o in g.orders()] == [2]


class Boaster:
    name = model = "boaster"

    def __init__(self, text):
        self.text = text

    def complete(self, *_):
        yield TextDelta(self.text)


@pytest.mark.parametrize("text,corrected", [("Your order has been placed! It arrives in 20 minutes.", True), ("Done, order TG-ABC123 is confirmed.", True),
                                            ("Say yes and your order will be placed.", False), ("Your order has not been placed yet.", False)])
def test_a_model_cannot_claim_an_order_the_server_did_not_place(chat, monkeypatch, text, corrected):
    monkeypatch.setattr(orchestrator, "make_provider", lambda: Boaster(text))
    g = chat()
    said = g.say("order something")
    assert g.orders() == [] and ("No order was placed" in said) is corrected
