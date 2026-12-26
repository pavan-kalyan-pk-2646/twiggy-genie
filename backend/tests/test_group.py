"""Genie Food Intelligence: meals for several people with different rules."""
import pytest

from app.agent import nlu
from app.services.group_plan import compose

from .test_agent import Chat

ASK = "We are three friends. Our budget is ₹{}. One is vegetarian and another has a peanut allergy. We want spicy food."


@pytest.fixture
def chat(world, customer):
    return lambda **kw: Chat(customer(**kw))


def people(text):
    g = nlu.read_group(text)
    return g and (g["size"], [(m["diet"], m["allergens"]) for m in g["members"]])


@pytest.mark.parametrize("text,want", [
    (ASK.format(500), (3, [("veg", []), ("nonveg", ["peanuts"])])),
    ("Dinner for 4 people, two are vegetarian, one is jain and the last one is allergic to dairy", (4, [("veg", []), ("veg", []), ("jain", []), ("nonveg", ["dairy"])])),
    ("group of 3, all vegetarian", (3, [("veg", [])] * 3)),
    ("My wife is jain and I am allergic to nuts, plan dinner", (2, [("jain", []), ("nonveg", ["peanuts", "tree_nuts"])])),
    ("Meal for 2 people. Person 1 is vegetarian. Person 2 eats everything.", (2, [("veg", []), ("nonveg", [])])),
    ("we are a few friends, one is vegetarian", (None, [("veg", [])])),
])
def test_reads_each_person(text, want):
    assert people(text) == want


@pytest.mark.parametrize("text", ["chicken biryani for two", "Biryani for 4 people", "I'm vegetarian and allergic to peanuts", "Order one dal makhani and two butter naan", "one vegetarian pizza and another with egg", "yes"])
def test_ordinary_requests_are_not_groups(text):
    assert nlu.read_group(text) is None


def test_one_persons_diet_is_not_everyones_but_allergies_cover_the_order():
    said = nlu.read_limits(ASK.format(500))
    assert said.diet is None and said.allergens == ["peanuts"] and said.budget == 500 and said.spice == "spicy"


def test_plans_first_and_adds_only_when_asked(chat):
    g = chat()
    said = g.say(ASK.format(900))
    assert g.cart() == {} and "Shall I add this to your cart?" in said
    plan = next(d["data"] for e, d in g.events if e == "card" and d["type"] == "plan")
    assert len(plan["people"]) == 3 and plan["totals"]["total"] <= 900 and plan["avoided"] == ["peanuts"]
    assert plan["people"][0]["diet_type"] in ("veg", "jain")
    names = {p["dish"] for p in plan["people"]}
    assert not names & {"Peanut Chaat", "Mystery Curry"}  # contains it, or doesn't say
    assert {t["name"] for t in g.tools} == {"search_restaurants", "get_menu"}
    g.say("add it")
    assert sum(g.cart().values()) == 3 and g.orders() == []
    cart = g.c.get("/api/cart").json()
    assert cart["totals"]["total"] == plan["totals"]["total"]  # the estimate is the bill
    g.say("yes")
    assert len(g.orders()) == 1


def test_impossible_budget_is_said_plainly_with_the_real_minimum(chat):
    g = chat()
    said = g.say(ASK.format(200))
    assert "lowest total" in said and g.cart() == {}
    assert "Shall I add this" in g.say("yes") and g.cart() == {}  # yes to the higher budget, not to an order


def test_account_rules_still_apply_to_everyone(chat):
    g = chat(diet="veg")
    g.say(ASK.format(900))
    plan = next(d["data"] for e, d in g.events if e == "card" and d["type"] == "plan")
    assert {p["diet_type"] for p in plan["people"]} <= {"veg", "jain"}


def test_asks_for_the_size_and_admits_what_menus_do_not_say(chat):
    g = chat()
    assert "How many people" in g.say("we are a few friends, one is vegetarian, budget 1000, halal")
    said = g.say("4")
    assert "for 4" in said and "halal" in said


def test_keeps_an_existing_cart_until_told(chat):
    g = chat()
    g.say("order fried rice")
    g.say(ASK.format(900))
    assert "Shall I replace it" in g.say("add it") and g.cart() == {"Fried Rice": 1}
    g.say("yes")
    assert sum(g.cart().values()) == 3 and "Fried Rice" not in g.cart()


def test_unknown_diet_is_never_given_to_a_vegetarian():
    d = dict(is_available=True, safe_for_you=True, price=100, rating=5, spice_level=3, category="Curry")
    menu = [{**d, "dish_id": "a", "name": "Unlabelled", "diet_type": None}]
    out = compose({"distance_km": 1}, menu, [{"label": "Person 1", "diet": "veg"}], None, None)
    assert not out["ok"] and out["reason"] == "nothing for Person 1"
