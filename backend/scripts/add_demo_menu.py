"""Adds labelled demo kitchens for food the challenge dataset does not have: burgers, momos, drinks, more desserts and combos.

    python -m scripts.add_demo_menu            # add or update; safe to run again
    python -m scripts.add_demo_menu --hide     # take them off show (nothing is deleted)

Everything here is invented and stored with source "demo", so the app can say so. No ratings are given, because there are none.
Official restaurants are not touched, and evaluator accounts never see these kitchens.
"""
from __future__ import annotations

import argparse
import re

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.db import session_scope
from app.models import Cuisine, Dish, DishAllergen, Restaurant, RestaurantCuisine
from app.services.geo import CITY_CENTRES
from app.services.users import get_allergens
from scripts.import_dataset import upsert

CITIES = ("Hyderabad", "Bengaluru", "Mumbai", "Delhi", "Chennai", "Pune")
D, G, E, S, N = "dairy", "gluten", "eggs", "soy", "tree_nuts"


def one(code, name, *choices):
    return {"code": code, "name": name, "type": "one", "choices": [_choice(code, c) for c in choices]}


def many(code, name, *choices):
    return {"code": code, "name": name, "type": "many", "choices": [_choice(code, c) for c in choices]}


def _choice(group, c):
    name, price, *rest = c
    out = {"code": f"{group}:{re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')}", "name": name, "price": price}
    if rest and rest[0]:
        out["allergens"] = rest[0]
    if len(rest) > 1:
        out["diet_type"] = rest[1]
    return out


BURGER = [many("extra", "Extras", ("Extra cheese slice", 30, [D]), ("Extra patty", 80), ("Jalapeños", 20), ("Fried egg", 25, [E], "egg")), one("spice", "Heat", ("Regular", 0), ("Extra hot", 0))]
VEG_BURGER = [many("extra", "Extras", ("Extra cheese slice", 30, [D]), ("Extra veg patty", 60), ("Jalapeños", 20)), one("spice", "Heat", ("Regular", 0), ("Extra hot", 0))]
SIZE = [one("size", "Size", ("Regular", 0), ("Large", 50))]
DIP = [*SIZE, many("dip", "Dips", ("Cheese dip", 30, [D]), ("Peri peri dip", 20), ("Garlic mayo", 25, [E], "egg"))]
WOK = [one("portion", "Portion", ("Half", 0), ("Full", 90)), one("spice", "Heat", ("Regular", 0), ("Extra hot", 0))]
MOMO = [one("count", "Pieces", ("6 pieces", 0), ("10 pieces", 60)), many("dip", "Dips", ("Extra red chilli chutney", 10), ("Garlic mayo", 25, [E], "egg"))]
SHAKE = [one("size", "Size", ("Regular", 0), ("Large", 45)), many("extra", "Extras", ("Ice cream scoop", 40, [D]), ("Whipped cream", 25, [D]))]
JUICE = [one("size", "Size", ("Regular", 0), ("Large", 35)), one("sugar", "Sugar", ("Normal", 0), ("No added sugar", 0))]
SWEET = [many("extra", "Extras", ("Vanilla ice cream scoop", 40, [D]), ("Hot chocolate sauce", 25, [D]))]

# name, category, price, diet, spice (0-3), allergens, minutes, description, options
BURGERS = [
    ("Classic Chicken Burger", "Burgers", 169, "nonveg", 1, [G, E], 14, "Grilled chicken patty, lettuce, tomato and house sauce in a toasted bun.", BURGER),
    ("Crispy Chicken Burger", "Burgers", 189, "nonveg", 1, [G, E], 15, "Crunchy, crispy fried chicken fillet with slaw and mayo.", BURGER),
    ("Double Cheese Burger", "Burgers", 239, "nonveg", 1, [G, D, E], 16, "Two chicken patties, two slices of cheese. Rich and cheesy.", BURGER),
    ("Veggie Burger", "Burgers", 129, "veg", 1, [G], 13, "Potato, pea and carrot patty with onion and tomato.", VEG_BURGER),
    ("Paneer Burger", "Burgers", 159, "veg", 2, [G, D], 14, "Crispy spiced paneer slab with mint sauce.", VEG_BURGER),
    ("Peri Peri Burger", "Burgers", 199, "nonveg", 3, [G, E], 15, "Chicken fillet in hot peri peri glaze with crisp lettuce.", BURGER),
    ("Golden French Fries", "Fries and Sides", 89, "veg", 0, [], 8, "Crispy salted potato fries.", DIP),
    ("Peri Peri French Fries", "Fries and Sides", 119, "veg", 2, [], 8, "Crispy fries tossed in peri peri seasoning.", DIP),
    ("Loaded Cheese Fries", "Fries and Sides", 159, "veg", 1, [D], 10, "Crispy fries under melted cheese sauce and spring onion. Very cheesy.", DIP),
    ("Chicken Nuggets", "Fries and Sides", 149, "nonveg", 1, [G], 10, "Eight crispy bites of breaded chicken.", DIP),
    ("Crispy Chicken Wings", "Fries and Sides", 199, "nonveg", 2, [G], 15, "Crispy double-fried wings with chilli glaze.", DIP),
    ("Grilled Sandwich", "Sandwiches and Wraps", 119, "veg", 1, [G, D], 9, "Vegetables and melted cheese in grilled bread. Crisp and cheesy.", []),
    ("Paneer Tikka Wrap", "Sandwiches and Wraps", 149, "veg", 2, [G, D], 11, "Smoky paneer, onion and mint chutney in a soft wrap.", []),
    ("Chicken Wrap", "Sandwiches and Wraps", 169, "nonveg", 2, [G, E], 12, "Grilled chicken, crunchy vegetables and garlic mayo in a wrap.", []),
    ("Veg Burger Combo", "Combo Meal", 229, "veg", 1, [G], 15, "Veggie Burger, Golden French Fries and Iced Tea.", []),
    ("Chicken Burger Combo", "Combo Meal", 289, "nonveg", 1, [G, E], 16, "Classic Chicken Burger, Golden French Fries and Iced Tea.", []),
    ("Crispy Burger, Fries and Cold Coffee Combo", "Combo Meal", 349, "nonveg", 1, [G, E, D], 17, "Crispy Chicken Burger, Golden French Fries and Classic Cold Coffee.", []),
]
CHINESE = [
    ("Chicken Hakka Noodles", "Noodles", 189, "nonveg", 2, [G, S], 14, "Wok-tossed noodles with chicken strips and vegetables.", WOK),
    ("Schezwan Noodles", "Noodles", 169, "veg", 3, [G, S], 14, "Noodles in hot Schezwan sauce with crunchy vegetables.", WOK),
    ("Veg Fried Rice", "Rice", 149, "veg", 1, [S], 12, "Rice, carrot, beans and spring onion from the wok.", WOK),
    ("Chicken Fried Rice", "Rice", 179, "nonveg", 1, [S], 13, "Wok-fried rice with chicken pieces.", WOK),
    ("Gobi Manchurian", "Starter", 169, "veg", 2, [G, S], 14, "Crispy cauliflower florets in tangy Manchurian sauce.", WOK),
    ("Chicken Manchurian", "Starter", 209, "nonveg", 2, [G, S], 15, "Chicken pieces in dark, garlicky Manchurian sauce.", WOK),
    ("Chilli Chicken", "Starter", 219, "nonveg", 3, [G, S], 15, "Crispy chicken with peppers, onion and green chilli.", WOK),
    ("Vegetable Spring Rolls", "Starter", 149, "veg", 1, [G, S], 12, "Crispy rolls filled with shredded vegetables.", []),
    ("Steamed Veg Momos", "Momos", 119, "veg", 1, [G, S], 12, "Soft dumplings with cabbage and carrot, red chilli chutney.", MOMO),
    ("Chicken Momos", "Momos", 149, "nonveg", 1, [G, S], 13, "Steamed dumplings with minced chicken.", MOMO),
    ("Pan-Fried Momos", "Momos", 159, "veg", 2, [G, S], 14, "Vegetable dumplings fried until the base is crispy.", MOMO),
    ("Chinese Meal Combo", "Combo Meal", 299, "veg", 2, [G, S], 17, "Veg Fried Rice, Gobi Manchurian and Fresh Lime Soda.", []),
    ("Noodles and Manchurian Combo", "Combo Meal", 279, "veg", 3, [G, S], 17, "Schezwan Noodles with Gobi Manchurian.", []),
]
DRINKS = [
    ("Classic Cold Coffee", "Beverages", 119, "veg", 0, [D], 5, "Chilled milk coffee, frothy on top.", SHAKE),
    ("Iced Latte", "Beverages", 139, "veg", 0, [D], 5, "Espresso over cold milk and ice.", SHAKE),
    ("Chocolate Milkshake", "Beverages", 149, "veg", 0, [D], 6, "Thick chocolate shake.", SHAKE),
    ("Oreo Milkshake", "Beverages", 169, "veg", 0, [D, G, S], 6, "Vanilla shake blended with Oreo cookies.", SHAKE),
    ("Strawberry Milkshake", "Beverages", 149, "veg", 0, [D], 6, "Strawberries and cold milk.", SHAKE),
    ("Mango Smoothie", "Beverages", 149, "veg", 0, [D], 5, "Ripe mango blended with yoghurt.", JUICE),
    ("Fresh Lime Soda", "Beverages", 69, "veg", 0, [], 4, "Lime, soda, sweet or salted.", JUICE),
    ("Mint Mojito", "Beverages", 119, "veg", 0, [], 5, "Alcohol-free mint, lime and soda.", JUICE),
    ("Blue Lagoon", "Beverages", 129, "veg", 0, [], 5, "Alcohol-free blue curaçao syrup, lemon and soda.", JUICE),
    ("Watermelon Juice", "Beverages", 99, "veg", 0, [], 5, "Pressed to order.", JUICE),
    ("Fresh Orange Juice", "Beverages", 119, "veg", 0, [], 5, "Pressed to order.", JUICE),
    ("Iced Tea", "Beverages", 89, "veg", 0, [], 4, "Lemon black tea over ice.", JUICE),
]
SWEETS = [
    ("Chocolate Lava Cake", "Dessert", 149, "egg", 0, [G, D, E], 12, "Warm cake with a molten centre.", SWEET),
    ("Cheesecake", "Dessert", 199, "egg", 0, [G, D, E], 5, "Baked vanilla cheesecake on a biscuit base.", SWEET),
    ("Ice Cream", "Dessert", 99, "veg", 0, [D], 3, "Two scoops.", [one("flavour", "Flavour", ("Vanilla", 0), ("Chocolate", 0), ("Strawberry", 0))]),
    ("Garlic Bread", "Snacks", 129, "veg", 0, [G, D], 9, "Crisp baguette, garlic butter and herbs.", [many("extra", "Extras", ("Melted cheese", 40, [D]))]),
    ("Cheese Balls", "Snacks", 149, "veg", 1, [G, D], 10, "Crispy outside, molten and cheesy inside.", []),
    ("Loaded Nachos", "Snacks", 179, "veg", 2, [D], 9, "Crisp corn chips with cheese sauce, beans and salsa. Very cheesy.", []),
]
HANDI = [
    ("Chicken Biryani and Cold Drink Combo", "Combo Meal", 299, "nonveg", 2, [D], 20, "A portion of chicken biryani with raita and a Fresh Lime Soda.", []),
    ("Veg Biryani and Cold Drink Combo", "Combo Meal", 239, "veg", 2, [D], 18, "A portion of vegetable biryani with raita and a Fresh Lime Soda.", []),
    ("Chicken Dum Biryani", "Biryani", 249, "nonveg", 2, [D], 20, "Rice and chicken cooked together in a sealed pot.", [one("portion", "Portion", ("Single", 0), ("Family", 280)), many("extra", "Extras", ("Raita", 30, [D]), ("Boiled egg", 20, [E], "egg"))]),
    ("Paneer Dum Biryani", "Biryani", 229, "veg", 2, [D], 18, "Rice and paneer cooked together in a sealed pot.", [one("portion", "Portion", ("Single", 0), ("Family", 260)), many("extra", "Extras", ("Raita", 30, [D]))]),
]
PIZZA_SIZE = [one("size", "Size", ("Regular", 0), ("Medium", 110), ("Large", 210)), many("extra", "Toppings", ("Extra cheese", 50, [D]), ("Olives", 30), ("Jalapeños", 30))]
PIZZAS = [
    ("Margherita Pizza", "Pizza", 199, "veg", 0, [G, D], 16, "Tomato, mozzarella and basil on a stone-baked base. Cheesy.", PIZZA_SIZE),
    ("Farmhouse Pizza", "Pizza", 249, "veg", 1, [G, D], 17, "Capsicum, onion, mushroom, sweetcorn and mozzarella.", PIZZA_SIZE),
    ("Paneer Tikka Pizza", "Pizza", 279, "veg", 2, [G, D], 18, "Tandoori paneer, onion, capsicum and mint drizzle.", PIZZA_SIZE),
    ("Chicken Tikka Pizza", "Pizza", 309, "nonveg", 2, [G, D], 18, "Tandoori chicken, onion and green chilli.", PIZZA_SIZE),
]
by = {d[0]: d for d in DRINKS}
SOFT = [by[n] for n in ("Fresh Lime Soda", "Iced Tea", "Mint Mojito")]
KITCHENS = [
    ("Burger Yard Demo Kitchen", ["Fast Food"], 2, 0.011, 0.009, [*BURGERS, *[by[n] for n in ("Classic Cold Coffee", "Iced Tea", "Fresh Lime Soda", "Chocolate Milkshake", "Oreo Milkshake")], SWEETS[0]]),
    ("Wok and Steam Demo Kitchen", ["Chinese"], 2, -0.012, 0.008, [*CHINESE, *SOFT]),
    ("Sweet and Sip Demo Kitchen", ["Beverages", "Desserts"], 2, 0.007, -0.013, [*DRINKS, *SWEETS]),
    ("Handi House Demo Kitchen", ["Biryani"], 2, -0.009, -0.01, [*HANDI, *SOFT, by["Mango Smoothie"]]),
]

PIZZERIA = ("Stone Oven Demo Kitchen", ["Italian"], 2, 0.013, -0.004, [*PIZZAS, SWEETS[3], *SOFT, by["Classic Cold Coffee"]])


def run(s, cities=CITIES) -> tuple[int, int]:
    made = k = 0
    seen = []
    # (number, city, kitchen). Later kitchens count on from the end, so an id never comes to mean something else.
    first = [(1 + c * len(KITCHENS) + i, city, x) for c, city in enumerate(CITIES) for i, x in enumerate(KITCHENS)]
    later = [(1 + len(first) + c, city, PIZZERIA) for c, city in enumerate(CITIES)]
    for n, city, (name, cuisines, band, dy, dx, menu) in first + later:
        if city in cities:
            lat, lng = CITY_CENTRES[city.lower()]
            made += 1
            rid = upsert(s, Restaurant, dict(source="demo", external_id=f"DEMO-R{n:02d}", name=name, description="An invented kitchen for this demo. Not a real restaurant and not part of the challenge dataset.",
                                             city=city, area="", latitude=lat + dy, longitude=lng + dx, rating=None, rating_count=0, price_band=band, is_pure_veg=False, accepting_orders=True, prep_minutes=15),
                         ("source", "external_id"))
            s.execute(delete(RestaurantCuisine).where(RestaurantCuisine.restaurant_id == rid))
            for c in cuisines:
                slug = c.lower().replace(" ", "-")
                s.execute(insert(Cuisine).values(slug=slug, name=c).on_conflict_do_nothing(index_elements=["slug"]))
                s.execute(insert(RestaurantCuisine).values(restaurant_id=rid, cuisine_id=s.scalar(select(Cuisine.id).where(Cuisine.slug == slug))))
            for title, category, price, diet, spice, allergens, prep, text, options in menu:
                k += 1
                ext = f"DEMO-{n:02d}-" + re.sub(r"[^A-Z0-9]+", "-", title.upper()).strip("-")[:50]
                seen.append(ext)
                did = upsert(s, Dish, dict(source="demo", external_id=ext, restaurant_id=rid, name=title, description=text, category=category, price=price, diet_type=diet, spice_level=spice,
                                           prep_minutes=prep, rating=None, is_available=True, allergens_known=True, options=options), ("source", "external_id"))
                s.execute(delete(DishAllergen).where(DishAllergen.dish_id == did))
                if allergens:
                    s.execute(insert(DishAllergen).values([{"dish_id": did, "allergen_id": a.id} for a in get_allergens(s, allergens)]))
    for d in s.scalars(select(Dish).where(Dish.source == "demo", Dish.external_id.not_in(seen))):
        d.is_available = False
    return made, k


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--hide", action="store_true")
    a = ap.parse_args()
    with session_scope() as s:
        if a.hide:
            rows = s.scalars(select(Restaurant).where(Restaurant.source == "demo")).all()
            for r in rows:
                r.accepting_orders = False
            print(f"Closed {len(rows)} demo kitchens. To take them off the site as well, set SHOW_DEMO_MENU=false.")
            return
        n, k = run(s)
        official = s.scalar(select(func.count(Dish.id)).where(Dish.source == "official"))
    print(f"{n} demo kitchens and {k} demo dishes are in place. Official dishes: {official}, unchanged.")


if __name__ == "__main__":
    main()
