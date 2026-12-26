from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select, text

from app import clock
from app.db import session_scope
from app.models import Dish, Order, OrderConfirmation, Restaurant

from .conftest import NOON, code


def names(r):
    return {x["name"] for x in r.json()["restaurants"]}


# --- discovery ---

def test_search_filters(world, customer):
    c = customer()
    assert names(c.get("/api/restaurants?q=noodles")) == {"Wok Works", "Shut Shop", "Night Owl"}
    assert names(c.get("/api/restaurants?q=noodles&open_only=true")) == {"Wok Works"}
    assert names(c.get("/api/restaurants?cuisine=Italian")) == {"Evil Eats"}
    assert names(c.get("/api/restaurants?min_rating=4.5")) == set()
    dishes = [d for r in c.get("/api/restaurants?max_price=100").json()["restaurants"] for d in r["matching_dishes"]]
    assert dishes and all(d["price"] <= 100 for d in dishes)


def test_signed_out_visitors_can_search(world, client):
    get = lambda q: client.get(f"/api/public/restaurants?{q}")  # noqa: E731
    assert names(get("q=noodles&open_only=true")) == {"Wok Works"}
    assert names(get("cuisine=Italian")) == {"Evil Eats"}
    assert names(get("city=Mumbai")) == set()
    dishes = [d for r in get("diet=veg").json()["restaurants"] for d in r["matching_dishes"]]
    assert dishes and {d["diet_type"] for d in dishes} <= {"veg", "jain"}
    assert get("diet=carnivore").status_code == 422
    assert "Italian" in {c["name"] for c in client.get("/api/public/cuisines").json()}


def test_diet_filter_tightens_the_profile_and_never_loosens_it(world, customer):
    diets = lambda c, d: {x["diet_type"] for r in c.get(f"/api/restaurants?diet={d}").json()["restaurants"] for x in r["matching_dishes"]}  # noqa: E731
    assert diets(customer(), "jain") == {"jain"}
    assert diets(customer(diet="veg"), "nonveg") <= {"veg", "jain"}
    assert customer(diet="veg").get("/api/restaurants?diet=nonveg").json()["limits_applied"]["diet"] == "veg"


def test_search_wildcards_and_sql_are_inert(world, customer):
    c = customer()
    for q in ("%", "_", "'; DROP TABLE dishes; --", "\\"):
        assert c.get("/api/restaurants", params={"q": q}).status_code == 200
    with session_scope() as s:
        assert s.scalar(text("select count(*) from dishes")) == 15


def test_eta_is_stable_and_uses_prep_and_distance(world, customer):
    c = customer()
    get = lambda: {d["name"]: d["eta_minutes"] for d in c.get(f"/api/restaurants/{world.r['Spice Lane']}/menu").json()["dishes"]}  # noqa: E731
    a = get()
    assert a == get()
    assert a["Party Platter"] - a["Peanut Chaat"] == 15  # prep 20 vs 5, same distance


def test_other_city_sees_nothing(world, customer):
    assert customer(city="Mumbai").get("/api/restaurants").json()["count"] == 0


# --- guardrails on the cart ---

@pytest.mark.parametrize("diet,allergens,dish,error", [
    ("veg", [], "Chicken Curry", "DIET_VIOLATION"), ("veg", [], "Egg Bhurji", "DIET_VIOLATION"), ("jain", [], "Dal Tadka", "DIET_VIOLATION"),
    ("eggetarian", [], "Chicken Curry", "DIET_VIOLATION"), ("veg", [], "Unlabelled Fry", "DIET_UNKNOWN"),
    ("nonveg", ["peanuts"], "Peanut Chaat", "ALLERGEN_VIOLATION"), ("nonveg", ["peanuts"], "Mystery Curry", "ALLERGEN_UNKNOWN"),
    ("nonveg", ["dairy", "soy"], "Paneer Tikka", "ALLERGEN_VIOLATION"), ("nonveg", ["dairy", "soy"], "Fried Rice", "ALLERGEN_VIOLATION"),
])
def test_unsafe_dishes_are_refused(world, customer, diet, allergens, dish, error):
    c = customer(diet=diet, allergens=allergens)
    r = c.add(world.d[dish])
    assert r.status_code == 422 and code(r) == error
    assert c.get("/api/cart").json()["items"] == []


@pytest.mark.parametrize("diet,dish", [("veg", "Dal Tadka"), ("veg", "Jain Pulao"), ("jain", "Jain Pulao"), ("eggetarian", "Egg Bhurji"), ("nonveg", "Chicken Curry"), ("nonveg", "Unlabelled Fry")])
def test_suitable_dishes_are_accepted(world, customer, diet, dish):
    assert customer(diet=diet).add(world.d[dish]).status_code == 200


def test_allergen_hint_in_text_beats_a_clean_label(world, customer):
    with session_scope() as s:
        s.get(Dish, world.d["Dal Tadka"]).description = "Finished with crushed groundnut."
    assert code(customer(allergens=["peanuts"]).add(world.d["Dal Tadka"])) == "ALLERGEN_CONFLICT"


def test_order_limits_tighten_but_never_loosen(world, customer):
    c = customer(diet="veg")
    assert code(c.add(world.d["Chicken Curry"], diet="nonveg")) == "DIET_VIOLATION"
    c = customer()
    assert c.add(world.d["Dal Tadka"], diet="veg", exclude_allergens=["peanut"]).status_code == 200
    assert code(c.add(world.d["Chicken Curry"])) == "DIET_VIOLATION"  # remembered for this cart
    assert code(c.add(world.d["Peanut Chaat"])) == "ALLERGEN_VIOLATION"


def test_closed_and_unavailable(world, customer):
    c = customer()
    assert code(c.add(world.d["Closed Noodles"])) == "RESTAURANT_CLOSED"
    assert code(c.add(world.d["Midnight Noodles"])) == "RESTAURANT_CLOSED"
    assert code(c.add(world.d["Sold Out Soup"])) == "DISH_UNAVAILABLE"
    clock.freeze(NOON + timedelta(hours=12))  # 00:30 IST, inside a window that crosses midnight
    assert c.add(world.d["Midnight Noodles"]).status_code == 200


# --- cart maths ---

def test_cart_totals_and_quantities(world, customer):
    c = customer()
    c.add(world.d["Dal Tadka"], 2)
    cart = c.add(world.d["Paneer Tikka"]).json()
    t = cart["totals"]
    assert t["subtotal"] == 500 and t["tax"] == 25 and t["packaging_fee"] == 15
    assert t["total"] == pytest.approx(t["subtotal"] + t["packaging_fee"] + t["delivery_fee"] + t["tax"])
    assert c.add(world.d["Dal Tadka"], 5, mode="set").json()["totals"]["subtotal"] == 950
    assert c.delete(f"/api/cart/items/{world.d['Dal Tadka']}").json()["totals"]["subtotal"] == 200
    assert c.delete("/api/cart").json()["items"] == []
    assert c.add(world.d["Dal Tadka"], 21).status_code == 422
    assert c.add(world.d["Dal Tadka"], 0).status_code == 422


def test_one_restaurant_per_cart(world, customer):
    c = customer()
    c.add(world.d["Dal Tadka"])
    assert code(c.add(world.d["Fried Rice"])) == "DIFFERENT_RESTAURANT"
    cart = c.add(world.d["Fried Rice"], replace_cart=True).json()
    assert [i["name"] for i in cart["items"]] == ["Fried Rice"]


def test_carts_are_private(world, customer):
    a, b = customer(), customer()
    a.add(world.d["Dal Tadka"])
    assert b.get("/api/cart").json()["items"] == []


# --- confirmation security ---

def ready(world, customer, dish="Dal Tadka", qty=1, **kw):
    c = customer(**kw)
    assert c.add(world.d[dish], qty).status_code == 200
    return c, c.preview().json()


def orders_count():
    with session_scope() as s:
        return s.scalar(text("select count(*) from orders"))


def test_happy_path(world, customer):
    c, p = ready(world, customer)
    r = c.place(p["confirmation_id"])
    assert r.status_code == 201 and r.json()["status"] == "PLACED" and r.json()["totals"] == p["cart"]["totals"]
    assert c.get("/api/cart").json()["items"] == []


def test_place_needs_a_confirmation(world, customer):
    c, _ = ready(world, customer)
    assert c.post("/api/orders", json={}).status_code == 422
    assert code(c.place("cnf_made_up_value")) == "CONFIRMATION_INVALID"
    assert orders_count() == 0


def test_empty_cart_cannot_be_previewed(world, customer):
    assert code(customer().preview()) == "EMPTY_CART"


def test_reused_confirmation(world, customer):
    c, p = ready(world, customer)
    c.place(p["confirmation_id"])
    c.add(world.d["Dal Tadka"])
    assert code(c.place(p["confirmation_id"])) == "CONFIRMATION_USED" and orders_count() == 1


def test_expired_confirmation(world, customer):
    c, p = ready(world, customer)
    clock.freeze(NOON + timedelta(seconds=601))
    assert code(c.place(p["confirmation_id"])) == "CONFIRMATION_EXPIRED" and orders_count() == 0


def test_someone_elses_confirmation(world, customer):
    a, p = ready(world, customer)
    b, _ = ready(world, customer)
    assert code(b.place(p["confirmation_id"])) == "CONFIRMATION_INVALID" and orders_count() == 0
    assert a.place(p["confirmation_id"]).status_code == 201  # the owner's id is untouched


def test_cart_changed_after_preview(world, customer):
    c, p = ready(world, customer)
    c.add(world.d["Dal Tadka"])
    assert code(c.place(p["confirmation_id"])) == "CART_CHANGED"
    c.add(world.d["Dal Tadka"], 1, mode="set")  # back to the same contents: still a different cart state
    assert code(c.place(p["confirmation_id"])) == "CART_CHANGED" and orders_count() == 0


def test_carts_are_private(world, customer):
    a, b, dish = customer(), customer(), world.d["Dal Tadka"]
    mine = a.add(dish, 2).json()
    assert b.get("/api/cart").json()["items"] == []
    assert b.delete(f"/api/cart/items/{mine['items'][0]['dish_id']}").status_code == 404
    b.add(dish), b.delete("/api/cart")
    after = a.get("/api/cart").json()
    assert (after["cart_id"], after["version"], after["item_count"]) == (mine["cart_id"], mine["version"], 2)
    assert a.c.get("/api/cart").status_code == 401  # and nobody sees a cart without signing in


def test_editing_the_address_voids_the_bill(world, customer):
    c, p = ready(world, customer)
    a = next(x for x in c.get("/api/me").json()["addresses"] if x["is_default"])
    assert c.put(f"/api/me/addresses/{a['id']}", json={"label": a["label"], "line1": "Somewhere else", "city": a["city"]}).status_code == 200
    assert code(c.place(p["confirmation_id"])) == "CART_CHANGED" and orders_count() == 0


def test_dish_filters_for_allergens_and_time(world, customer):
    c = customer()
    names = lambda q: {d["name"] for d in c.get(f"/api/dishes?{q}").json()["dishes"]}  # noqa: E731
    assert "Paneer Tikka" in names("") and "Paneer Tikka" not in names("without=dairy") and "Dal Tadka" in names("without=dairy")
    assert "Mystery Curry" not in names("without=dairy")  # nothing published is not the same as safe
    assert names("max_eta=5") == set()


def test_home_has_places_near_you_and_past_orders(world, customer):
    c, p = ready(world, customer)
    c.place(p["confirmation_id"])
    clock.freeze(NOON + timedelta(minutes=30))
    h = c.get("/api/home").json()
    assert [r["distance_km"] for r in h["near"]] == sorted(r["distance_km"] for r in h["near"]) and h["near"]
    assert h["active_orders"] == [] and h["past_orders"][0]["status"] == "DELIVERED" and h["past_orders"][0]["estimated_delivery_at"]
    assert not {d["name"] for d in h["popular"]} & {x["dish"]["name"] for x in h["picks"]}


def test_an_order_keeps_the_two_real_ends_of_its_route(world, customer):
    c = customer()
    a = c.get("/api/me").json()["addresses"][0]
    c.put(f"/api/me/addresses/{a['id']}", json={"label": "Home", "line1": "Flat 4", "area": "Madhapur", "city": "Hyderabad", "latitude": 17.45, "longitude": 78.39})
    with session_scope() as s:
        r = s.scalar(select(Restaurant).where(Restaurant.name == "Spice Lane"))
        r.latitude, r.longitude = 17.44, 78.44
    c.add(world.d["Dal Tadka"])
    o = c.place(c.preview().json()["confirmation_id"]).json()
    assert o["restaurant_at"] == {"latitude": 17.44, "longitude": 78.44, "precision": "exact"}
    assert o["destination_at"] == {"latitude": 17.45, "longitude": 78.39, "precision": "exact"}
    c.put(f"/api/me/addresses/{a['id']}", json={"label": "Home", "line1": "Moved", "area": "Uppal", "city": "Hyderabad"})
    assert c.get(f"/api/orders/{o['order_id']}").json()["destination_at"] == o["destination_at"]  # the order goes where it was sent


def test_visitors_get_real_distances_from_the_city_centre(world, client):
    from app.services import geo
    with session_scope() as s:
        r = s.scalar(select(Restaurant).where(Restaurant.name == "Spice Lane"))
        r.latitude, r.longitude = 17.50, 78.50
    shown = {x["name"]: x for x in client.get("/api/public/restaurants?city=Hyderabad").json()["restaurants"]}
    assert shown["Spice Lane"]["distance_km"] == geo.road_km(geo.city_centre("Hyderabad"), (17.50, 78.50))


def test_price_change_after_preview(world, customer):
    c, p = ready(world, customer)
    with session_scope() as s:
        s.get(Dish, world.d["Dal Tadka"]).price = Decimal(1)
    assert code(c.place(p["confirmation_id"])) == "CART_CHANGED"


@pytest.mark.parametrize("change,error", [("closed", "RESTAURANT_CLOSED"), ("sold_out", "DISH_UNAVAILABLE"), ("allergy", "ALLERGEN_VIOLATION"), ("diet", "DIET_VIOLATION"), ("budget", "CART_CHANGED")])
def test_everything_is_revalidated_at_placement(world, customer, change, error):
    c, p = ready(world, customer, "Paneer Tikka")
    if change == "allergy":
        c.put("/api/me/preferences", json={"allergens": ["dairy"]})
    elif change == "diet":
        c.put("/api/me/preferences", json={"diet": "jain"})
    elif change == "budget":
        c.put("/api/me/preferences", json={"default_budget": 100})
    else:
        with session_scope() as s:
            if change == "closed":
                s.get(Restaurant, world.r["Spice Lane"]).accepting_orders = False
            else:
                s.get(Dish, world.d["Paneer Tikka"]).is_available = False
    assert code(c.place(p["confirmation_id"])) == error and orders_count() == 0


def test_budget_needs_renewed_approval(world, customer):
    c, p = ready(world, customer, budget=100)
    assert p["needs_budget_approval"] is True
    assert code(c.place(p["confirmation_id"])) == "BUDGET_APPROVAL_REQUIRED"
    assert c.place(p["confirmation_id"], approve_over_budget=True).status_code == 201
    assert c.get("/api/me").json()["default_budget"] == 100  # never changed silently


def test_high_value_needs_acknowledgement(world, customer):
    c, p = ready(world, customer, "Party Platter", 3)
    assert p["needs_high_value_approval"] is True
    assert code(c.place(p["confirmation_id"])) == "HIGH_VALUE_APPROVAL_REQUIRED"
    assert c.place(p["confirmation_id"], acknowledge_high_value=True).status_code == 201


def test_simultaneous_placement_creates_one_order(world, customer):
    from concurrent.futures import ThreadPoolExecutor
    c, p = ready(world, customer)
    with ThreadPoolExecutor(8) as pool:
        results = list(pool.map(lambda _: c.place(p["confirmation_id"]).status_code, range(8)))
    assert sorted(results)[0] == 201 and results.count(201) == 1 and orders_count() == 1


# --- lifecycle ---

def placed(world, customer):
    c, p = ready(world, customer)
    return c, c.place(p["confirmation_id"]).json()


def test_lifecycle_in_order(world, customer):
    c, o = placed(world, customer)
    seen = []
    for sec in range(0, 180, 2):
        clock.freeze(NOON + timedelta(seconds=sec))
        st = c.get(f"/api/orders/{o['order_id']}").json()
        if st["status"] not in seen:
            seen.append(st["status"])
    assert seen == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
    assert [e["status"] for e in st["events"]] == seen and st["simulated"] is True and st["progress"] == 1


def test_background_simulator_advances_orders(world, customer):
    from app.services.orders import advance_all
    _, o = placed(world, customer)
    clock.freeze(NOON + timedelta(hours=1))
    with session_scope() as s:
        assert advance_all(s) == 1
    with session_scope() as s:
        assert s.scalar(select(Order.status)) == "DELIVERED"


def test_cancel_rules(world, customer):
    c, o = placed(world, customer)
    assert c.post(f"/api/orders/{o['order_id']}/cancel").json()["status"] == "CANCELLED"
    assert code(c.post(f"/api/orders/{o['order_id']}/cancel")) == "ALREADY_CANCELLED"
    clock.freeze(NOON + timedelta(hours=1))
    assert c.get(f"/api/orders/{o['order_id']}").json()["status"] == "CANCELLED"
    clock.freeze(NOON)
    c, o = placed(world, customer)
    clock.freeze(NOON + timedelta(seconds=10))
    assert code(c.post(f"/api/orders/{o['order_id']}/cancel")) == "TOO_LATE_TO_CANCEL"


def test_orders_are_private(world, customer):
    _, o = placed(world, customer)
    b = customer()
    for r in (b.get(f"/api/orders/{o['order_id']}"), b.get(f"/api/orders/{o['code']}"), b.post(f"/api/orders/{o['order_id']}/cancel"), b.get(f"/api/orders/{o['order_id']}/stream")):
        assert r.status_code == 404
    assert b.get("/api/orders").json() == []


def test_tracking_stream(world, customer):
    c, o = placed(world, customer)
    clock.freeze(NOON + timedelta(hours=1))
    r = c.get(f"/api/orders/{o['order_id']}/stream")
    assert r.headers["content-type"].startswith("text/event-stream") and '"status":"DELIVERED"' in r.text


def test_confirmation_is_stored_against_user_and_cart(world, customer):
    c, p = ready(world, customer)
    with session_scope() as s:
        row = s.get(OrderConfirmation, p["confirmation_id"])
        assert row.user_id == c.user_id and str(row.cart_id) == p["cart"]["cart_id"] and row.expires_at > NOON
