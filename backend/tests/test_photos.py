"""One dish, one photo, by id, on every page."""
import csv
import re
from collections import defaultdict
from pathlib import Path

from app.services import photos

from .test_food_commerce import BURGER, FRIES, demo, shopper  # noqa: F401

DATA = Path(__file__).resolve().parents[2] / "dataset" / "dishes.csv"


def rows():
    with DATA.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def key(row, *names):
    return next(row[n] for n in names if n in row)


def test_every_dish_in_the_dataset_has_exactly_one_photo_of_its_own_name():
    by, seen = photos.by_dish(), defaultdict(set)
    data = rows()
    assert len(data) == 3000
    for r in data:
        own = by[key(r, "id", "dish_id").upper()]
        assert len(own) == 1
        seen[own[0]].add(re.sub(r"\s*\([^)]*\)", "", key(r, "name", "dish_name")))
    assert all(len(names) == 1 for names in seen.values())  # no photo stands for two different dishes
    for photo, names in seen.items():
        assert photo.rsplit("/", 1)[1] == re.sub(r"[^a-z]+", "-", next(iter(names)).lower()) + ".webp"


def test_the_same_photo_follows_a_dish_from_search_to_order_history(demo, shopper):  # noqa: F811
    c = shopper()
    want = photos.by_dish()[BURGER]
    found = next(d for d in c.get("/api/dishes", params={"q": "classic chicken burger"}).json()["dishes"] if d["dish_id"] == BURGER)
    menu = next(d for d in c.get(f"/api/restaurants/{found['restaurant_id']}/menu").json()["dishes"] if d["dish_id"] == BURGER)
    cart = c.post("/api/cart/items", json={"dish_id": BURGER, "quantity": 1}).json()
    bill = c.post("/api/orders/preview").json()
    order = c.post("/api/orders", json={"confirmation_id": bill["confirmation_id"]}).json()
    past = c.get("/api/orders").json()[0]
    assert want and [found["photos"], menu["photos"], cart["items"][0]["photos"], bill["cart"]["items"][0]["photos"], order["items"][0]["photos"], past["items"][0]["photos"]] == [want] * 6


def test_a_dish_without_a_photo_gets_none_rather_than_a_similar_one(world, customer):
    d = customer().get("/api/dishes").json()["dishes"][0]
    assert d["photos"] == []  # made-up test kitchens are not in the map, even when a name is close
