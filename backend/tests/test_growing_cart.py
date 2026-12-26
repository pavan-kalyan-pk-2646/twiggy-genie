"""Dishes asked for one at a time, or together, all end up in one cart. An order still needs its own yes. Payment is a demo."""
import pytest

from .test_agent import Chat
from .test_food_commerce import demo, shopper  # noqa: F401


@pytest.fixture
def g(demo, shopper):  # noqa: F811
    return Chat(shopper())


def test_dishes_asked_for_one_by_one_all_stay_in_the_cart(g):
    g.say("add classic chicken burger to my cart")
    g.say("add golden french fries")
    g.say("also add 2 iced tea")
    said = g.say("add one more burger and 1 fresh lime soda")
    assert g.cart()["Golden French Fries"] == 1 and g.cart()["Iced Tea"] == 2 and g.cart()["Fresh Lime Soda"] == 1 and g.cart()["Classic Chicken Burger"] >= 1, said
    assert g.orders() == []
    g.say("place my order")
    assert g.orders() == []
    g.say("yes")
    assert len(g.orders()) == 1


def test_a_restaurant_with_and_in_its_name_is_one_place(g):
    g.say("find chilli chicken")
    said = g.say("Add the Chilli Chicken from Wok and Steam Demo Kitchen")
    assert g.cart() == {"Chilli Chicken": 1}, said


def test_a_dish_from_elsewhere_asks_before_emptying_the_cart(g):
    g.say("add classic chicken burger to my cart")
    g.say("find chilli chicken")
    said = g.say("Add the Chilli Chicken from Wok and Steam Demo Kitchen")
    assert g.cart() == {"Classic Chicken Burger": 1} and "one order comes from one restaurant" in said
    g.say("yes")
    assert g.cart() == {"Chilli Chicken": 1}


def placed(c):
    dish = next(d for d in c.get("/api/dishes", params={"q": "iced tea"}).json()["dishes"])["dish_id"]
    c.post("/api/cart/items", json={"dish_id": dish, "quantity": 1})
    bill = c.post("/api/orders/preview").json()
    return c.post("/api/orders", json={"confirmation_id": bill["confirmation_id"]}).json()


def test_the_demo_payment_is_recorded_once_and_only_by_its_owner(demo, shopper):  # noqa: F811
    c, other = shopper(), shopper()
    o = placed(c)
    assert o["payment"] == "Cash on delivery (simulated)" and o["paid_online"] is False
    at = f"/api/orders/{o['order_id']}/payment"
    assert other.post(at, json={"method": "upi"}).status_code == 404
    assert c.post(at, json={"method": "bitcoin"}).status_code == 422
    paid = c.post(at, json={"method": "card"}).json()
    assert paid["payment"] == "Card (simulated)" and paid["paid_online"] is True
    assert c.post(at, json={"method": "upi"}).json()["error"]["code"] == "ALREADY_PAID"
    assert c.get(f"/api/orders/{o['order_id']}").json()["payment"] == "Card (simulated)"


def test_a_cancelled_order_is_not_paid_for(demo, shopper):  # noqa: F811
    c = shopper()
    o = placed(c)
    c.post(f"/api/orders/{o['order_id']}/cancel")
    assert c.post(f"/api/orders/{o['order_id']}/payment", json={"method": "upi"}).json()["error"]["code"] == "ORDER_CANCELLED"
