"""Search: the right dish first, whatever the spelling, and never an unrelated dish in place of one that isn't sold."""
import pytest
from .test_food_commerce import demo, shopper  # noqa: F401  (demo kitchens: burgers, fries, drinks)

from app.services import food


@pytest.mark.parametrize("asked, dish", [
    ("Paneer Butter Masala", "Paneer Butter Masala (Large)"), ("chicken dum biryani", "Hyderabadi Chicken Biryani"), ("masla dosa", "Masala Dosa"), ("golgappa", "Pani Puri"), ("idly sambhar", "Idli Sambar"),
    ("fish fry", "Fish Fry (Combo)"), ("chicken makhani", "Butter Chicken"), ("veg biryani", "Veg Dum Biryani"), ("szechuan fried rice", "Schezwan Fried Rice"), ("panner buter masala", "Paneer Butter Masala"), ("kung pao chicken", "Kung Pao Chicken")])
def test_names_spellings_and_aliases_mean_the_dish(asked, dish):
    assert food.fit(food.read(asked), dish) == food.EXACT


@pytest.mark.parametrize("asked, dish", [("egg", "Veggie Burger"), ("coke", "Chocolate Lava Cake"), ("paneer butter masala", "Masala Dosa"), ("masala dosa", "Crab Masala"), ("cola", "Chocolate Brownie"), ("paneer butter masala", "Fish Fry"), ("vada pav", "Medu Vada"), ("fries", "Veg Fried Rice"), ("french fries", "Pan-Fried Momos"), ("fries", "Fish Fry")])
def test_letters_inside_other_words_do_not_count(asked, dish):
    assert food.fit(food.read(asked), dish) == food.NONE


def test_fries_are_still_found():
    assert food.fit(food.read("fries"), "Peri Peri French Fries") == food.NAME and food.fit(food.read("french fries"), "Golden French Fries") == food.EXACT


def test_a_partial_name_finds_the_dish_but_the_exact_one_comes_first():
    want = food.read("masala dosa")
    assert food.fit(want, "Masala Dosa") > food.fit(want, "Mysore Masala Dosa") > food.NONE
    assert food.fit(food.read("birya"), "Egg Biryani") == food.NAME


def test_veg_is_a_fact_about_the_dish_not_only_a_word_in_its_name():
    assert food.fit(food.read("veg fried rice"), "Schezwan Fried Rice", "Rice", "veg") == food.NAME
    assert food.fit(food.read("veg fried rice"), "Egg Fried Rice", "Rice", "egg") == food.NONE


@pytest.mark.parametrize("asked, dish, diet, alike", [
    ("paneer butter masala", "Kadai Paneer", "veg", True), ("paneer butter masala", "Paneer Biryani", "veg", True), ("paneer butter masala", "Masala Dosa", "veg", False), ("paneer butter masala", "Fish Fry", "nonveg", False),
    ("paneer butter masala", "Hyderabadi Chicken Biryani", "nonveg", False), ("paneer butter masala", "Butter Chicken", "nonveg", False), ("fish fry", "Prawn Curry", "nonveg", True), ("fish fry", "Butter Chicken", "nonveg", False),
    ("butter chicken", "Prawn Curry", "nonveg", False), ("gulab jamun", "Rasmalai", "jain", True), ("sushi", "Fish Fry", "nonveg", False), ("chicken burger", "Butter Chicken", "nonveg", False)])
def test_what_counts_as_similar(asked, dish, diet, alike):
    assert bool(food.likeness(asked, dish, diet)) is alike


def names(c, q, **more):
    return [d["name"] for d in c.get("/api/dishes", params={"q": q, **more}).json()["dishes"]]


def test_the_website_finds_dishes_by_name_part_spelling_restaurant_and_kind(demo, shopper):  # noqa: F811
    c = shopper()
    assert names(c, "veg fried rice")[0] == "Veg Fried Rice"
    assert names(c, "margarita piza")[0] == "Margherita Pizza" or names(c, "margherita piza")[0] == "Margherita Pizza"
    assert all("Burger" in n for n in names(c, "burger"))
    assert names(c, "beverages") and not [n for n in names(c, "egg") if n == "Veggie Burger"]
    place = c.get("/api/dishes", params={"q": "veg fried rice"}).json()["dishes"][0]["restaurant_name"]
    assert {d["restaurant_name"] for d in c.get("/api/dishes", params={"q": place}).json()["dishes"]} == {place}


def test_a_sentence_in_the_search_box_keeps_its_limits(demo, shopper):  # noqa: F811
    found = shopper().get("/api/dishes", params={"q": "show me vegetarian burgers under 200 rupees"}).json()["dishes"]
    assert found and all("Burger" in d["name"] and d["price"] <= 200 and d["diet_type"] in ("veg", "jain") for d in found)


def test_limits_of_the_customer_hold_in_every_search(demo, shopper):  # noqa: F811
    c = shopper(diet="veg")
    r = c.get("/api/dishes", params={"q": "chicken burger"}).json()
    assert r["dishes"] == [] and all(d["diet_type"] in ("veg", "jain") for d in r["similar"])
    milk = shopper(allergens=["dairy"])
    assert all("dairy" not in d["allergens"] for d in milk.get("/api/dishes", params={"q": "burger"}).json()["dishes"])


def test_a_dish_nobody_sells_is_not_replaced_on_the_quiet(demo, shopper):  # noqa: F811
    c = shopper()
    r = c.get("/api/dishes", params={"q": "sushi"}).json()
    assert r["dishes"] == [] and r["similar"] == []
    r = c.get("/api/dishes", params={"q": "mango milkshake"}).json()
    assert r["dishes"] == [] and all("shake" in d["name"].lower() or "smoothie" in d["name"].lower() or d["category"] == "Beverages" for d in r["similar"]) and r["similar"]
