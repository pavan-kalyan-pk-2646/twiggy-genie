"""Demo kitchens, dish choices, browsing, favourites, reorder and meals made of several dishes."""
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app import clock
from app.db import session_scope
from app.models import CartItem, Dish, Order, Restaurant, User
from scripts.add_demo_menu import run as add_demo

from .conftest import code
from .test_agent import Chat


@pytest.fixture
def demo(world):
    with session_scope() as s:
        add_demo(s, ("Hyderabad",))


@pytest.fixture
def shopper(client, customer):
    """A normal customer. Evaluator accounts are kept away from demo kitchens."""
    def make(**kw):
        c = customer(**kw)
        with session_scope() as s:
            s.get(User, c.user_id).is_eval = False
        return c
    return make


BURGER, FRIES, LATTE = "DEMO-01-CLASSIC-CHICKEN-BURGER", "DEMO-01-GOLDEN-FRENCH-FRIES", "DEMO-03-ICED-LATTE"


# --- demo menu ---

def test_demo_menu_is_repeatable_labelled_and_unrated(demo):
    with session_scope() as s:
        n = s.scalar(select(func.count(Dish.id)).where(Dish.source == "demo"))
        add_demo(s, ("Hyderabad",))
        assert s.scalar(select(func.count(Dish.id)).where(Dish.source == "demo")) == n
        assert s.scalar(select(func.count(Dish.id)).where(Dish.source == "demo", Dish.rating.is_not(None))) == 0
        assert all("Demo Kitchen" in r for r in s.scalars(select(Restaurant.name).where(Restaurant.source == "demo")))


def test_demo_dishes_can_be_found_opened_and_ordered(demo, shopper):
    c = shopper()
    found = c.get("/api/dishes", params={"q": "chicken burger"}).json()["dishes"]
    assert BURGER in [d["dish_id"] for d in found] and all(d["is_demo"] and d["rating"] is None for d in found)
    assert c.get(f"/api/dishes/{BURGER}").json()["options"][0]["name"] == "Extras"
    assert c.add(BURGER).status_code == 200
    assert c.place(c.preview().json()["confirmation_id"]).status_code == 201


def test_evaluators_only_see_the_challenge_data(demo, customer):
    from app.config import get_settings
    with session_scope() as s:
        for r in s.scalars(select(Restaurant).where(Restaurant.source == "test")):
            r.source = "official"
    assert get_settings().show_demo_menu
    names = {r["name"] for r in customer().get("/api/restaurants").json()["restaurants"]}
    assert names and not any("Demo" in n for n in names)


# --- browsing ---

def test_sections_filters_and_suggestions(demo, shopper):
    c = shopper()
    sec = {x["key"]: x["dishes"] for x in c.get("/api/dishes").json()["sections"]}
    assert {"burgers", "chinese", "beverages", "desserts", "combos"} <= set(sec)
    get = lambda **q: c.get("/api/dishes", params=q).json()["dishes"]  # noqa: E731
    drinks = get(section="beverages", max_price=100)
    assert drinks and all(d["category"] == "Beverages" and d["price"] <= 100 for d in drinks)
    assert {d["diet_type"] for d in get(section="burgers", diet="veg")} == {"veg"}
    assert {d["diet_type"] for d in get(kind="nonveg")} <= {"nonveg", "egg"}
    assert all(d["spice_level"] == 3 for d in get(min_spice=3))
    prices = [d["price"] for d in get(section="chinese", sort="price")]
    assert prices == sorted(prices)
    assert [x["text"] for x in c.get("/api/suggest", params={"q": "mil"}).json() if x["type"] == "dish"][:1][0].endswith("Milkshake")
    assert c.get("/api/suggest", params={"q": "m"}).json() == []


def test_related_dishes_come_from_the_same_kitchen(demo, shopper):
    r = shopper().get(f"/api/dishes/{BURGER}/related").json()
    assert r["goes_with"] and r["more_like_this"] and {d["restaurant_id"] for d in r["goes_with"] + r["more_like_this"]} == {"DEMO-R01"}


# --- choices ---

def test_choices_change_the_price_and_stay_separate_lines(demo, shopper):
    c = shopper()
    c.add(BURGER)
    cart = c.add(BURGER, options=["extra:extra-cheese-slice", "extra:jalape-os"]).json()
    assert [(i["unit_price"], [o["name"] for o in i["options"]]) for i in cart["items"]] == [(169, []), (219, ["Extra cheese slice", "Jalapeños"])]
    assert cart["totals"]["subtotal"] == 388
    assert c.add(BURGER, 3, mode="set").json()["item_count"] == 4  # without options, that means the plain line
    c.delete(f"/api/cart/items/{BURGER}", params={"options": ["extra:extra-cheese-slice", "extra:jalape-os"]})
    assert [i["options"] for i in c.get("/api/cart").json()["items"]] == [[]]
    p = c.preview().json()
    o = c.place(p["confirmation_id"]).json()
    assert o["totals"] == p["cart"]["totals"]


def test_choices_are_kept_on_the_order(demo, shopper):
    c = shopper()
    c.add(LATTE, 2, options=["size:large"])
    o = c.place(c.preview().json()["confirmation_id"]).json()
    assert o["items"][0]["options"] == [{"code": "size:large", "name": "Large", "price": 45}] and o["items"][0]["unit_price"] == 184


def test_changing_a_choice_voids_the_bill(demo, shopper):
    c = shopper()
    c.add(LATTE)
    p = c.preview().json()
    c.add(LATTE, options=["size:large"])
    assert code(c.place(p["confirmation_id"])) == "CART_CHANGED"


@pytest.mark.parametrize("who,options,error", [({"allergens": ["dairy"]}, ["extra:extra-cheese-slice"], "ALLERGEN_VIOLATION"), ({"diet": "veg"}, ["extra:fried-egg"], None), ({}, ["extra:gold-leaf"], "BAD_OPTION"), ({}, ["spice:regular", "spice:extra-hot"], "BAD_OPTION")])
def test_choices_obey_the_same_rules_as_dishes(demo, shopper, who, options, error):
    r = shopper(**who).add(BURGER, options=options)
    assert code(r) == (error or "DIET_VIOLATION")


def test_an_egg_dip_is_refused_for_a_vegetarian(demo, shopper):
    c = shopper(diet="veg")
    assert c.add(FRIES).status_code == 200
    assert code(c.add(FRIES, options=["dip:garlic-mayo"])) == "DIET_VIOLATION"


# --- favourites, recent, reorder, best sellers ---

def test_favourites_and_recent_are_private(demo, shopper):
    a, b = shopper(), shopper()
    for _ in range(2):
        assert a.put(f"/api/me/favourites/{BURGER}").status_code == 204
    a.put(f"/api/me/recent/{LATTE}")
    a.put(f"/api/me/recent/{BURGER}")
    ids = lambda c, w: [d["dish_id"] for d in c.get(f"/api/me/{w}").json()]  # noqa: E731
    assert ids(a, "favourites") == [BURGER] and set(ids(a, "recent")) == {BURGER, LATTE}
    assert ids(b, "favourites") == ids(b, "recent") == []
    a.delete(f"/api/me/favourites/{BURGER}")
    assert ids(a, "favourites") == []


def test_favourite_restaurants_are_private(demo, shopper):
    a, b = shopper(), shopper()
    assert a.put("/api/me/favourite-restaurants/DEMO-R01").status_code == 204
    ids = lambda c: [r["restaurant_id"] for r in c.get("/api/me/favourite-restaurants").json()]  # noqa: E731
    assert ids(a) == ["DEMO-R01"] and ids(b) == []
    a.delete("/api/me/favourite-restaurants/DEMO-R01")
    assert ids(a) == [] and a.put("/api/me/favourite-restaurants/NOPE").status_code == 404


def test_recent_searches_keep_the_last_eight_and_are_private(shopper):
    a, b = shopper(), shopper()
    for i in [*range(10), 5]:
        clock.freeze(clock.now() + timedelta(seconds=1))
        assert a.put("/api/me/searches", json={"text": f"dish {i}"}).status_code == 204
    got = a.get("/api/me/searches").json()
    assert set(got) == {f"dish {i}" for i in range(2, 10)} and got[0] == "dish 5" and b.get("/api/me/searches").json() == []
    assert a.put("/api/me/searches", json={"text": " "}).status_code == 422
    a.delete("/api/me/searches")
    assert a.get("/api/me/searches").json() == []


def test_demo_ids_never_move_when_kitchens_are_added(demo, shopper):
    c = shopper()
    assert c.get("/api/restaurants/DEMO-R01/menu").json()["restaurant"]["name"] == "Burger Yard Demo Kitchen"
    assert c.get("/api/restaurants/DEMO-R25/menu").json()["restaurant"]["name"] == "Stone Oven Demo Kitchen"  # 6 cities x 4 kitchens come first
    assert {d["restaurant_id"] for d in c.get("/api/dishes", params={"section": "pizza"}).json()["dishes"]} == {"DEMO-R25"}


def test_dashboard_totals_match_the_database(demo, shopper, customer):
    c = shopper()
    customer()
    c.add(FRIES)
    c.place(c.preview().json()["confirmation_id"])
    t = c.get("/api/evaluation").json()["activity"]["totals"]
    assert (t["customers"], t["evaluator_accounts"], t["orders"], t["orders_by_status"]["PLACED"]) == (1, 1, 1, 1)


def test_home_in_one_request_agrees_with_the_separate_ones(demo, shopper):
    c = shopper(diet="veg")
    c.add(FRIES)
    c.place(c.preview().json()["confirmation_id"])
    h = c.get("/api/home").json()
    assert h["sections"] == c.get("/api/dishes").json()["sections"]
    assert h["picks"] == c.get("/api/recommendations").json()
    assert [d["dish_id"] for d in h["combos"]] == [d["dish_id"] for d in c.get("/api/dishes", params={"section": "combos", "limit": 10}).json()["dishes"]]
    assert len(h["active_orders"]) == 1 and all(d["diet_type"] in ("veg", "jain") for r in h["places"] for d in r["matching_dishes"])


def test_reorder_refills_the_cart_but_never_orders(demo, shopper):
    c = shopper()
    c.add(BURGER, 2, options=["extra:extra-patty"])
    c.add(FRIES)
    o = c.place(c.preview().json()["confirmation_id"]).json()
    with session_scope() as s:
        s.scalar(select(Dish).where(Dish.external_id == FRIES)).is_available = False
    r = c.post(f"/api/orders/{o['order_id']}/reorder").json()
    assert [(i["quantity"], i["unit_price"]) for i in r["cart"]["items"]] == [(2, 249)] and r["skipped"][0]["name"] == "Golden French Fries"
    assert len(c.get("/api/orders").json()) == 1
    assert code(c.post(f"/api/orders/{o['order_id']}/reorder")) == "CART_NOT_EMPTY"
    assert c.post(f"/api/orders/{o['order_id']}/reorder?replace=true").status_code == 200
    assert shopper().post(f"/api/orders/{o['order_id']}/reorder").status_code == 404


def test_best_sellers_need_real_sales(demo, shopper):
    c = shopper()
    c.add(FRIES, 4)
    c.place(c.preview().json()["confirmation_id"])
    assert c.get("/api/best-sellers").json() == []
    c.add(FRIES, 2)
    c.place(c.preview().json()["confirmation_id"])
    assert [(x["dish"]["dish_id"], x["sold"]) for x in c.get("/api/best-sellers").json()] == [(FRIES, 6)]


def test_recommendations_say_why_and_follow_history(demo, shopper):
    c = shopper(diet="veg")
    for reason in ("You’ve ordered Chinese & Asian before", "You often choose Chinese & Asian"):
        c.add("DEMO-02-STEAMED-VEG-MOMOS")
        c.place(c.preview().json()["confirmation_id"])
        assert c.get("/api/recommendations").json()[0]["reason"] == reason
    picks = c.get("/api/recommendations").json()
    assert picks[0]["reason"] == "You often choose Chinese & Asian" and all(p["reason"] and p["dish"]["diet_type"] in ("veg", "jain") for p in picks)


# --- Genie ---

@pytest.fixture
def chat(demo, shopper):
    return lambda **kw: Chat(shopper(**kw))


def test_meal_of_several_dishes_within_a_budget(chat):
    g = chat()
    said = g.say("I want a burger, fries and a cold coffee under ₹400.")
    plan = next(d["data"] for e, d in g.events if e == "card" and d["type"] == "plan")
    assert g.cart() == {} and "I chose it because" in said and plan["totals"]["total"] <= 400 and len(plan["items"]) == 3
    g.say("add it")
    cart = g.c.get("/api/cart").json()
    assert cart["item_count"] == 3 and cart["totals"] == {**plan["totals"], "currency": "INR"} and g.orders() == []


def test_impossible_meal_budget_gives_the_real_minimum(chat):
    g = chat()
    said = g.say("I want a burger, fries and a cold coffee under ₹250")
    assert "lowest total is" in said and g.cart() == {} and "Golden French Fries" in said and "Rice" not in said and "Momos" not in said


def test_drink_with_what_is_already_in_the_cart(chat):
    g = chat()
    g.c.add(BURGER)
    said = g.say("I want a drink with my burger")
    assert "to go with your order" in said and g.cart() == {"Classic Chicken Burger": 1}
    g.say("the first one")
    assert len(g.cart()) == 2


def test_describing_words_are_not_two_dishes(chat):
    g = chat()
    said = g.say("I want something crispy and cheesy")
    assert g.cart() == {} and "Shall I add the first one?" in said
    g.say("yes")
    with session_scope() as s:
        text = s.scalar(select(Dish.description).join(CartItem, CartItem.dish_id == Dish.id)).lower()
    assert "crisp" in text and "chees" in text


# --- the confirmation screen ---

@pytest.mark.parametrize("words", ["yes", "Place the order.", "checkout"])
def test_on_the_website_typing_opens_the_screen_and_only_the_button_orders(chat, words):
    from app.agent import orchestrator
    g = chat()
    g.say("order fried rice")
    events = list(orchestrator.run_turn(g.uid, words, g.cid, popup=True))
    review = next(d for e, d in events if e == "review")
    assert g.orders() == [] and "Nothing is ordered until you do" in next(d["text"] for e, d in events if e == "done")
    list(orchestrator.run_turn(g.uid, "", g.cid, confirm=review["confirmation_id"], popup=True))
    with session_scope() as s:
        assert s.scalar(select(Order.confirmation_id)) == review["confirmation_id"]


def test_popup_over_http(chat):
    g = chat()
    g.c.add(BURGER)
    r = g.c.post("/api/genie/chat", json={"message": "place the order", "popup": True})
    assert "event: review" in r.text and g.orders() == []
