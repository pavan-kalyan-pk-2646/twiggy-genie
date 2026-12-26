"""Several dishes in one message, through the real agent, tools and database. The numbers match the test cases in docs/COMPLIANCE.md."""
import re
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.agent import nlu
from app.db import session_scope
from app.models import Dish, Restaurant

from .test_agent import Chat
from .test_food_commerce import demo, shopper  # noqa: F401


@pytest.fixture
def chat(world, customer):
    return lambda **kw: Chat(customer(**kw))


def used(g):
    return [t["name"] for t in g.tools]


def adds(g):
    return [t for t in g.tools if t["name"] == "add_to_cart"]


def test_1_three_dishes_with_their_own_quantities(chat):
    g = chat()
    said = g.say("Add 2 Chicken Curry, 1 Dal Tadka and 3 Paneer Tikka to my cart.")
    assert g.cart() == {"Chicken Curry": 2, "Dal Tadka": 1, "Paneer Tikka": 3}
    assert used(g).count("search_restaurants") == 3 and "get_menu" in used(g)      # every dish is looked for, not only the first
    assert len(adds(g)) == 3 and all(t["ok"] for t in adds(g)) and used(g)[-1] == "view_cart"
    assert g.orders() == [] and "preview_order" not in used(g)
    for part in ("Chicken Curry: 2 × ₹260 = ₹520", "Dal Tadka: 1 × ₹150 = ₹150", "Paneer Tikka: 3 × ₹200 = ₹600", "Subtotal ₹1,270"):
        assert part in said, part


def test_2_five_dishes_in_one_request(chat):
    g = chat()
    g.say("add 1 dal tadka, 2 paneer tikka, 3 chicken curry, 1 egg bhurji and 4 peanut chaat")
    assert g.cart() == {"Dal Tadka": 1, "Paneer Tikka": 2, "Chicken Curry": 3, "Egg Bhurji": 1, "Peanut Chaat": 4} and len(adds(g)) == 5


def test_3_the_same_dish_in_two_requests_adds_up_once_each(chat):
    g = chat()
    g.say("Add 2 dal tadka and 1 paneer tikka")
    g.say("Add 1 dal tadka and 2 paneer tikka")
    assert g.cart() == {"Dal Tadka": 3, "Paneer Tikka": 3} and len(adds(g)) == 2
    h = chat()
    h.say("Add 1 dal tadka, 1 paneer tikka and 2 dal tadka")   # named twice in one message: one line, one call
    assert h.cart() == {"Dal Tadka": 3, "Paneer Tikka": 1} and len(adds(h)) == 2


def test_4_an_unavailable_dish_is_named_and_the_rest_are_added(chat):
    g = chat()
    said = g.say("Add 2 Dal Tadka, 3 Coke and 1 Sold Out Soup to my cart")
    assert g.cart() == {"Dal Tadka": 2}
    missing = said[said.index("Not added"):said.index("Your cart")]
    assert "3 × coke: no open restaurant in Hyderabad" in missing and "1 × sold out soup: sold out at Spice Lane" in missing
    none = chat()
    assert "couldn't add anything" in none.say("Add 2 Coke and 1 Pepsi") and none.cart() == {}


def test_5_dishes_from_different_restaurants(chat):
    g = chat()
    said = g.say("Add 2 Dal Tadka, 1 Paneer Tikka and 1 Chilli Noodles")
    assert g.cart() == {"Dal Tadka": 2, "Paneer Tikka": 1}                          # the kitchen with the most of the list
    assert "1 × chilli noodles: Spice Lane doesn't sell it. Wok Works does, but one order comes from one restaurant" in said


def test_6_diet_and_allergies_are_enforced_for_each_dish(chat):
    g = chat(diet="veg", allergens=["peanuts"])
    said = g.say("Add 1 Dal Tadka, 2 Chicken Curry and 1 Peanut Chaat")
    assert g.cart() == {"Dal Tadka": 1} and len(adds(g)) == 1
    assert "2 × chicken curry: Chicken Curry is nonveg, which is not veg" in said and "1 × peanut chaat: Peanut Chaat contains peanuts" in said
    h = chat()
    h.say("Add 1 Dal Tadka and 1 Paneer Tikka, no dairy")                            # a rule given in the same message
    assert h.cart() == {"Dal Tadka": 1}


def test_7_the_totals_shown_are_the_servers_and_add_up(chat):
    g = chat()
    said = g.say("Add 2 Dal Tadka and 3 Chicken Curry")
    t = g.c.get("/api/cart").json()["totals"]
    assert t["subtotal"] == 2 * 150 + 3 * 260
    assert Decimal(str(t["total"])) == sum(Decimal(str(t[k])) for k in ("subtotal", "packaging_fee", "delivery_fee", "tax"))
    money = lambda v: f"₹{v:,.2f}".removesuffix(".00")  # noqa: E731
    assert f"Subtotal {money(t['subtotal'])}, packaging {money(t['packaging_fee'])}, delivery {money(t['delivery_fee'])}, tax {money(t['tax'])}" in said and f"To pay: {money(t['total'])}" in said


def test_8_what_was_in_the_cart_stays(chat):
    g = chat()
    g.say("add dal tadka to my cart")
    said = g.say("Add 2 Paneer Tikka and 1 Chilli Noodles")
    assert g.cart() == {"Dal Tadka": 1, "Paneer Tikka": 2} and "chilli noodles" in said
    assert "Nothing new was added" in g.say("Add 1 Chilli Noodles and 2 Fried Rice") and g.cart() == {"Dal Tadka": 1, "Paneer Tikka": 2}
    assert not any(t["args"].get("replace_cart") for t in g.tools)


def test_9_a_failed_tool_call_is_reported_not_hidden(chat, monkeypatch):
    g = chat()
    said = g.say("Add 25 Dal Tadka and 1 Paneer Tikka")                              # the server allows 20 of one dish
    assert g.cart() == {"Paneer Tikka": 1} and [t["ok"] for t in adds(g)] == [False, True]
    assert "Not added" in said and "25 × Dal Tadka" in said and "Added from **Spice Lane**: 1 × Paneer Tikka." in said

    from dataclasses import replace

    from app import tools
    from app.errors import DomainError
    real = tools.TOOLS["add_to_cart"].run

    def flaky(s, u, a):
        if a.quantity == 2:
            raise DomainError("RESTAURANT_CLOSED", "Spice Lane is closed right now.", 409)
        return real(s, u, a)
    monkeypatch.setitem(tools.TOOLS, "add_to_cart", replace(tools.TOOLS["add_to_cart"], run=flaky))
    h = chat()
    said = h.say("Add 1 Dal Tadka, 2 Paneer Tikka and 1 Chicken Curry")
    assert h.cart() == {"Dal Tadka": 1, "Chicken Curry": 1} and "2 × Paneer Tikka: Spice Lane is closed right now" in said


def test_a_success_the_cart_does_not_show_is_not_claimed(chat, monkeypatch):
    from dataclasses import replace

    from app import tools
    monkeypatch.setitem(tools.TOOLS, "add_to_cart", replace(tools.TOOLS["add_to_cart"], run=lambda s, u, a: tools.view_cart(s, u, tools.NoArgs())))  # says ok, does nothing
    said = chat().say("Add 1 Dal Tadka and 2 Paneer Tikka")
    assert "Nothing new was added" in said and said.count("the cart doesn't show it") == 2


def test_names_that_fit_different_dishes_are_asked_about(chat):
    g = chat()
    with session_scope() as s:
        r = s.scalar(select(Restaurant).where(Restaurant.name == "Spice Lane"))
        s.add(Dish(restaurant_id=r.id, source=r.source, external_id="T1", name="Paneer Butter Masala", category="Curry", price=240, diet_type="veg", allergens_known=True, is_available=True))
    said = g.say("Add 2 paneer and 1 dal tadka")
    assert g.cart() == {"Dal Tadka": 1} and "Which paneer would you like (2)?" in said and "Paneer Tikka" in said and "Paneer Butter Masala" in said
    said = g.say("paneer butter masala")
    assert g.cart() == {"Dal Tadka": 1, "Paneer Butter Masala": 2} and "Paneer Butter Masala: 2 × ₹240 = ₹480" in said


# --- the examples in the brief, on the menus that have such dishes ---

def test_example_2_burgers_and_fries(demo, shopper):  # noqa: F811
    g = Chat(shopper())
    said = g.say("Add 3 burgers and 2 French fries.")
    cart = g.cart()
    assert len(cart) == 2 and sum(n for k, n in cart.items() if "Burger" in k) == 3 and cart.get("Golden French Fries") == 2
    assert "For “burgers” I took" in said and "They also have" in said


def test_example_3_an_unnamed_dessert_is_a_question(demo, shopper):  # noqa: F811
    g = Chat(shopper())
    said = g.say("Add 2 classic chicken burgers, one Coke and one dessert.")
    assert g.cart() == {"Classic Chicken Burger": 2} and "1 × coke" in said and "Which dessert would you like (1)?" in said
    first = re.search(r"1\. \*\*(.+?)\*\*", said).group(1)
    g.say("the first one")
    assert g.cart() == {"Classic Chicken Burger": 2, first: 1}


@pytest.mark.parametrize("text, want", [
    ("Add 2 Chicken Biryani, 1 Paneer Butter Masala and 3 Coke to my cart.", {"chicken biryani": 2, "paneer butter masala": 1, "coke": 3}),
    ("add masala dosa x2, idli sambar and 3 plates of medu vada under Rs.900, no peanuts", {"masala dosa": 2, "idli sambar": 1, "medu vada": 3}),
    ("2 chicken biryani 1 egg biryani", {"chicken biryani": 2, "egg biryani": 1}), ("Add two dosa + a dozen idli", {"dosa": 2, "idli": 12}), ("add 1 dosa and 2 dosa", {"dosa": 3}),
    ("Add 2 biryanis, one Coke and one dessert.", {"biryanis": 2, "coke": 1, "dessert": 1}), ("make it two", {})])
def test_reading_dishes_and_quantities(text, want):
    assert {i.words: i.quantity for i in nlu.parse_items(text)} == want


def test_the_size_taken_is_the_plainest_and_the_others_are_named():
    from app.agent.many import choose
    menu = [{"dish_id": str(n), "name": f"Hyderabadi Chicken Biryani ({k})", "price": p, "rating": r, "category": "Biryani"} for n, (k, p, r) in enumerate([("Combo", 286, 4.9), ("Large", 228, 4.1), ("Special", 300, 5.0)])]
    assert choose(menu, "chicken biryani")[0]["name"].endswith("(Large)")
    assert choose([*menu, {**menu[0], "name": "Hyderabadi Chicken Biryani (Regular)", "price": 299}], "chicken biryani")[0]["name"].endswith("(Regular)")
    assert choose([{**menu[0], "name": "Chocolate Brownie"}], "cola") == (None, [])  # "cola" is inside "chocolate"
