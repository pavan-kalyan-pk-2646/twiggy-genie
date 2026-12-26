"""The sentences people say to the microphone. Speech becomes text in the browser and arrives here as an ordinary message, so these run the one real agent."""
import re

import pytest

from .test_agent import Chat
from .test_food_commerce import demo, shopper  # noqa: F401


@pytest.fixture
def g(demo, shopper):  # noqa: F811
    return Chat(shopper())


def used(g):
    return [t["name"] for t in g.tools]


def test_a_whole_order_spoken_from_search_to_tracking(g):
    said = g.say("find classic chicken burger under 300 rupees")
    assert used(g)[:2] == ["search_restaurants", "get_menu"] and g.tools[0]["args"]["max_total"] == 300 and "Classic Chicken Burger" in said and g.cart() == {}
    said = g.say("add three classic chicken burgers and two golden french fries")
    assert g.cart() == {"Classic Chicken Burger": 3, "Golden French Fries": 2} and used(g)[-1] == "view_cart"
    said = g.say("remove one burger from my cart")
    assert g.cart()["Classic Chicken Burger"] == 2 and "2 are left" in said
    said = g.say("show my cart total")
    assert "view_cart" in used(g) and "₹" in said
    g.say("place my order")
    assert used(g) == ["preview_order"] and g.orders() == []      # the bill first: speech gets no shortcut past the confirmation
    g.say("yes")
    assert "place_order" in used(g) and len(g.orders()) == 1
    said = g.say("track my order")
    assert used(g) == ["track_order"] and "TG-" in said


def test_a_spoken_list_accounts_for_every_item(g):
    said = g.say("add two classic chicken burgers and one coke")
    assert g.cart() == {"Classic Chicken Burger": 2} and "Not added" in said and "coke" in said.lower()


def test_words_spelt_as_the_recogniser_hears_them(g):
    g.say("add two classic chiken burgers and one golden french fry")
    assert g.cart() == {"Classic Chicken Burger": 2, "Golden French Fries": 1}


def test_vegetarian_restaurants_near_the_delivery_address(g):
    g.say("show vegetarian restaurants near my delivery location")
    assert g.tools[0]["name"] == "search_restaurants" and g.tools[0]["ok"]


def test_removing_a_dish_without_a_number_removes_all_of_it(g):
    g.say("add three classic chicken burgers and one golden french fries")
    g.say("remove the burger")
    assert g.cart() == {"Golden French Fries": 1}


def test_a_dish_nobody_sells_is_said_so_and_nothing_is_added(g):
    said = g.say("find sushi")
    assert "couldn't find" in said and g.cart() == {}
    said = g.say("add mango milkshake to my cart")
    assert "couldn't find" in said and "similar" in said and "Would you like" in said and g.cart() == {} and "add_to_cart" not in used(g)
    offered = re.findall(r"\*\*([^*]+)\*\* from", said)
    assert offered[0] == "Mango Smoothie" or "Milkshake" in offered[0]
    assert not [o for o in offered if any(w in o for w in ("Burger", "Biryani", "Pizza", "Momos", "Combo"))]
