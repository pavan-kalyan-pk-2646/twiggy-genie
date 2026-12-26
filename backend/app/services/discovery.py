"""Browsing dishes across restaurants: sections, suggestions, favourites, recently viewed and recommendations."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from decimal import Decimal
from functools import lru_cache

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload, selectinload, subqueryload

from ..clock import now
from ..errors import DomainError
from ..models import Dish, DishView, Favourite, FavouriteRestaurant, Order, OrderItem, RecentSearch, Restaurant, User
from . import catalog, food, geo
from .guardrails import DIET_ALLOWS, Constraints, dish_violations

SECTIONS = {"burgers": "Burgers & Fast Food", "pizza": "Pizza", "chinese": "Chinese & Asian", "biryani": "Biryani", "north-indian": "North Indian", "south-indian": "South Indian", "street-food": "Street Food",
            "healthy": "Healthy", "seafood": "Seafood", "beverages": "Beverages", "desserts": "Desserts & Snacks", "combos": "Combos & Meal Deals"}
_RULES = [("combos", r"\bcombo meal\b|\bmeal deal\b"), ("beverages", r"\bbeverages?\b"), ("desserts", r"\bdesserts?\b|\bsnacks\b"), ("burgers", r"\bburgers?\b|fries|sandwich|\bwraps?\b|nuggets|wings"),
          ("pizza", r"\bpizza"), ("chinese", r"noodle|manchurian|schezwan|chilli (paneer|chicken)|kung pao|momo|spring roll|(egg|veg|chicken) fried rice"), ("biryani", r"biryani"), ("seafood", r"prawn|crab|fish|seafood"),
          ("south-indian", r"dosa|idli|vada\b(?! pav)|upma|lemon rice|chettinad"), ("healthy", r"salad|bowl|khichdi|sprouts"), ("street-food", r"street food|puri|chaat|pav|dabeli|roll")]
BEST_SELLER_MINIMUM = 5  # portions really ordered here before anything may be called a best seller


def section_of(d: Dish) -> str:
    return _section(d.name, d.category)


@lru_cache(maxsize=8192)
def _section(name: str, category: str) -> str:
    text = f"{name} {category}".lower()
    return next((k for k, p in _RULES if re.search(p, text)), "north-indian")


base_name = food.base


@dataclass
class Browse:
    section: str | None = None
    q: str = ""
    diet: str | None = None
    kind: str | None = None  # "nonveg": only dishes with meat, fish or egg
    max_price: Decimal | None = None
    min_spice: int | None = None
    sort: str = "popular"
    limit: int = 48
    max_eta: int | None = None


def _pool(s: Session, user: User | None, city: str) -> list[Dish]:
    """Dishes that can be ordered right now in this city."""
    q = select(Dish).join(Restaurant).where(func.lower(Restaurant.city) == geo.canonical_city(city).lower(), catalog.listed(s, user), Restaurant.accepting_orders.is_(True), Dish.is_available.is_(True))
    return [d for d in s.scalars(q.options(subqueryload(Dish.allergens), joinedload(Dish.restaurant).selectinload(Restaurant.cuisines))) if catalog.is_open(d.restaurant)]


def _suits(d: Dish, c: Constraints) -> bool:
    return not dish_violations(d, c)


def _strength(d: Dish) -> tuple:
    return (-(float(d.rating) if d.rating is not None else 3.9), float(d.price), d.name)


def browse(s: Session, user: User | None, city: str, c: Constraints, f: Browse, pool: list[Dish] | None = None) -> tuple[list[Dish], list[dict]]:
    """Matching dishes, best first, and how many each section holds. One size per dish per kitchen, so a page isn't four of the same dosa."""
    if pool is None:
        pool = [d for d in _pool(s, user, city) if _suits(d, c)]
    fits: dict = {}
    if f.q.strip():
        fits = matching(pool, f.q)
        if not fits and (plain := understood(f.q)):  # "spicy paneer under 300": the limits come out, the dish stays
            pool = [d for d in pool if plain.allows(d)]
            if f.sort == "popular" and plain.cheap:
                f = replace(f, sort="price")
            if plain.food:
                fits = matching(pool, plain.food)
                pool = pool if fits else []
        else:
            pool = pool if fits else []
        if fits:
            pool = [d for d in pool if d.id in fits]
    if f.kind == "nonveg":
        pool = [d for d in pool if d.diet_type in ("nonveg", "egg")]
    if f.max_price is not None:
        pool = [d for d in pool if d.price <= f.max_price]
    if f.min_spice is not None:
        pool = [d for d in pool if (d.spice_level or 0) >= f.min_spice]
    if f.max_eta is not None:
        addr = catalog.measured_from(user, city)
        pool = [d for d in pool if catalog.eta_minutes(d.restaurant, addr, [d]) <= f.max_eta]
    order = {"price": lambda d: (d.price, *_strength(d)), "price_desc": lambda d: (-d.price, *_strength(d)), "spice": lambda d: (-(d.spice_level or 0), *_strength(d))}.get(f.sort, lambda d: (-fits.get(d.id, 0), *_strength(d)))
    seen, unique = set(), []
    for d in sorted(pool, key=order):
        k = (d.restaurant_id, base_name(d.name))
        if k not in seen:
            seen.add(k)
            unique.append(d)
    counts = Counter(section_of(d) for d in unique)
    sections = [{"key": k, "name": n, "dishes": counts[k]} for k, n in SECTIONS.items() if counts[k]]
    if f.section:
        unique = [d for d in unique if section_of(d) == f.section]
    if f.sort == "popular" and not fits:  # spread it out: at most three kitchens' versions of one dish near the top
        times: Counter[str] = Counter()
        first, rest = [], []
        for d in unique:
            times[base_name(d.name)] += 1
            (first if times[base_name(d.name)] <= 3 else rest).append(d)
        unique = first + rest
    return unique[: f.limit], sections


def matching(pool: list[Dish], text: str) -> dict:
    """Dish id to how well it answers the search. Once some dish has every word in its name, dishes that only share a category step aside."""
    places = {d.restaurant_id: d.restaurant for d in pool}
    want = food.read(text, {*(base_name(d.name) for d in pool), *(r.name for r in places.values())})
    fits, whole = catalog.rate(want, pool, places)
    if fits and max(fits.values()) >= food.NAME:
        fits = {d.id: fits[d.id] for d in pool if fits.get(d.id, 0) >= food.NAME or d.restaurant_id in whole and d.id in fits}
    return fits


@dataclass
class Understood:
    food: str
    rules: Constraints
    price: Decimal | None
    spice: str | None
    cheap: bool

    def allows(self, d: Dish) -> bool:
        level = d.spice_level
        return _suits(d, self.rules) and (self.price is None or d.price <= self.price) and (self.spice is None or level is not None and (level >= 2 if self.spice != "mild" else level <= 1))


def understood(text: str) -> Understood | None:
    """A search written as a sentence, read by the same code that reads messages to Genie. None when it holds no limit and no small talk."""
    from ..agent import nlu
    said, words = nlu.read_limits(text), nlu.food_words(text)
    cheap = bool(re.search(r"\b(cheap\w*|sast\w+|affordable)\b", text.lower()))
    if not (said.budget or said.spice or said.diet or said.allergens or cheap) and (not words or words == " ".join(text.lower().split())):
        return None
    return Understood(words, Constraints(diet=said.diet or "nonveg", allergens=said.allergens), Decimal(said.budget) if said.budget else None, said.spice, cheap)


def similar(s: Session, user: User | None, city: str, c: Constraints, text: str, n: int = 8) -> list[Dish]:
    """For a dish nobody here sells: dishes of the same kind or main ingredient, most alike first. Empty when nothing is really alike."""
    pool = [d for d in _pool(s, user, city) if _suits(d, c)]
    plain = understood(text)
    asked = " ".join(food.read(plain.food if plain and plain.food else text, {base_name(d.name) for d in pool}))
    pool = [d for d in pool if not plain or plain.allows(d)]
    alike, seen, out = food.closest(asked, {(d.name, d.diet_type) for d in pool}), set(), []
    for d in sorted((d for d in pool if (d.name, d.diet_type) in alike), key=lambda d: (-alike[d.name, d.diet_type], *_strength(d))):
        if base_name(d.name) not in seen:
            seen.add(base_name(d.name))
            out.append(d)
    return out[:n]


def suggest(s: Session, user: User | None, city: str, q: str) -> list[dict]:
    """As the customer types: dish names first, then sections and restaurants."""
    t = " ".join(q.lower().split())
    if len(t) < 2:
        return []
    pool = _pool(s, user, city)
    want = food.read(t, {base_name(d.name) for d in pool})
    fit = {n: food.fit(want, n) for n in {base_name(d.name) for d in pool}}
    names = Counter(base_name(d.name) for d in pool if fit[base_name(d.name)] >= food.NAME)
    out = [{"type": "dish", "text": n, "count": k} for n, k in sorted(names.items(), key=lambda p: (-fit[p[0]], not p[0].lower().startswith(t), -p[1], p[0]))[:6]]
    out += [{"type": "section", "text": n, "key": k} for k, n in SECTIONS.items() if t in n.lower()][:2]
    places = {d.restaurant.public_id: d.restaurant.name for d in pool if t in d.restaurant.name.lower()}
    return out + [{"type": "restaurant", "text": n, "restaurant_id": i} for i, n in sorted(places.items(), key=lambda p: p[1])[:3]]


def related(s: Session, user: User | None, d: Dish, c: Constraints, n: int = 6) -> tuple[list[Dish], list[Dish]]:
    """(goes with it, more like it), all from the same kitchen, because one order comes from one kitchen."""
    menu = [x for x in catalog.get_menu(s, d.restaurant_id) if x.is_available and x.id != d.id and _suits(x, c)]
    mine, seen, unique = section_of(d), {base_name(d.name)}, []
    for x in sorted(menu, key=_strength):
        if base_name(x.name) not in seen:
            seen.add(base_name(x.name))
            unique.append(x)
    side = lambda x: section_of(x) in ("beverages", "desserts", "combos") or x.category in ("Fries and Sides", "Bread")  # noqa: E731
    goes = [x for x in unique if side(x) and section_of(x) != mine] if mine not in ("beverages", "desserts") else [x for x in unique if section_of(x) != mine]
    goes.sort(key=lambda x: (section_of(x) != "combos", *_strength(x)))
    return goes[:n], [x for x in unique if section_of(x) == mine and x not in goes[:n]][:n]


# --- favourites and history ---

def favourites(s: Session, user: User) -> list[Dish]:
    return list(s.scalars(select(Dish).join(Favourite, Favourite.dish_id == Dish.id).where(Favourite.user_id == user.id).order_by(Favourite.created_at.desc())
                          .options(selectinload(Dish.allergens), joinedload(Dish.restaurant))))


def set_favourite(s: Session, user: User, dish: Dish, on: bool) -> None:
    if on:
        s.execute(insert(Favourite).values(user_id=user.id, dish_id=dish.id).on_conflict_do_nothing())
    else:
        s.execute(delete(Favourite).where(Favourite.user_id == user.id, Favourite.dish_id == dish.id))


def favourite_places(s: Session, user: User) -> list[Restaurant]:
    return list(s.scalars(select(Restaurant).join(FavouriteRestaurant, FavouriteRestaurant.restaurant_id == Restaurant.id).where(FavouriteRestaurant.user_id == user.id)
                          .order_by(FavouriteRestaurant.created_at.desc()).options(selectinload(Restaurant.cuisines))))


def set_favourite_place(s: Session, user: User, r: Restaurant, on: bool) -> None:
    if on:
        s.execute(insert(FavouriteRestaurant).values(user_id=user.id, restaurant_id=r.id).on_conflict_do_nothing())
    else:
        s.execute(delete(FavouriteRestaurant).where(FavouriteRestaurant.user_id == user.id, FavouriteRestaurant.restaurant_id == r.id))


KEEP_SEARCHES = 8


def searches(s: Session, user: User) -> list[str]:
    return list(s.scalars(select(RecentSearch.text).where(RecentSearch.user_id == user.id).order_by(RecentSearch.searched_at.desc()).limit(KEEP_SEARCHES)))


def searched(s: Session, user: User, text: str) -> None:
    """Keeps the last few, newest first. Older ones are dropped, so this never becomes a history of everything typed."""
    t = now()
    s.execute(insert(RecentSearch).values(user_id=user.id, text=text, searched_at=t).on_conflict_do_update(index_elements=["user_id", "text"], set_={"searched_at": t}))
    keep = select(RecentSearch.text).where(RecentSearch.user_id == user.id).order_by(RecentSearch.searched_at.desc()).limit(KEEP_SEARCHES)
    s.execute(delete(RecentSearch).where(RecentSearch.user_id == user.id, RecentSearch.text.not_in(keep.scalar_subquery())))


def forget_searches(s: Session, user: User) -> None:
    s.execute(delete(RecentSearch).where(RecentSearch.user_id == user.id))


def viewed(s: Session, user: User, dish: Dish) -> None:
    t = now()
    s.execute(insert(DishView).values(user_id=user.id, dish_id=dish.id, viewed_at=t).on_conflict_do_update(index_elements=["user_id", "dish_id"], set_={"viewed_at": t}))


def recent(s: Session, user: User, n: int = 12) -> list[Dish]:
    return list(s.scalars(select(Dish).join(DishView, DishView.dish_id == Dish.id).where(DishView.user_id == user.id).order_by(DishView.viewed_at.desc()).limit(n)
                          .options(selectinload(Dish.allergens), joinedload(Dish.restaurant))))


def best_sellers(s: Session, city: str, user: User, c: Constraints, n: int = 8) -> list[tuple[Dish, int]]:
    """Counted from orders placed here and not cancelled. Empty until something has really sold enough."""
    sold = func.sum(OrderItem.quantity)
    rows = s.execute(select(OrderItem.dish_id, sold).join(Order).join(Restaurant, Restaurant.id == Order.restaurant_id)
                     .where(Order.status != "CANCELLED", OrderItem.dish_id.is_not(None), func.lower(Restaurant.city) == geo.canonical_city(city).lower(), catalog.listed(s, user))
                     .group_by(OrderItem.dish_id).having(sold >= BEST_SELLER_MINIMUM).order_by(sold.desc()).limit(n * 2)).all()
    by = {d.id: d for d in s.scalars(select(Dish).where(Dish.id.in_([i for i, _ in rows])).options(selectinload(Dish.allergens), joinedload(Dish.restaurant)))}
    return [(by[i], int(k)) for i, k in rows if i in by and by[i].is_available and _suits(by[i], c)][:n]


def recommend(s: Session, user: User, c: Constraints, taste: dict, n: int = 10, pool: list[Dish] | None = None) -> list[tuple[Dish, str]]:
    """Dishes with the reason for each, taken from this customer's own orders, favourites and spice setting. Without any history, simply the best rated."""
    if pool is None:
        pool = [d for d in _pool(s, user, user.profile.city) if _suits(d, c)]
    had = {base_name(x) for x in s.scalars(select(OrderItem.dish_name).join(Order).where(Order.user_id == user.id))}
    liked, orders_with = Counter(section_of(d) for d in favourites(s, user)), defaultdict(set)
    for row in s.scalars(select(OrderItem).join(Order).where(Order.user_id == user.id, Order.status != "CANCELLED").options(joinedload(OrderItem.dish)).limit(60)):
        if row.dish:
            liked[section_of(row.dish)] += row.quantity
            orders_with[section_of(row.dish)].add(row.order_id)
    top = {k for k, _ in liked.most_common(2)}
    scored = []
    for d in pool:
        sec, v, why = section_of(d), float(d.rating or 3.9), ""
        if sec in ("beverages",) and sec not in top:
            continue
        if sec in top:
            times = len(orders_with[sec])  # one order is not a habit, however many portions it had
            v, why = v + 1, f"You often choose {SECTIONS[sec]}" if times > 1 else f"You’ve ordered {SECTIONS[sec]} before" if times else f"You saved {SECTIONS[sec]}"
        if taste["spice"] is not None and d.spice_level is not None and d.spice_level == taste["spice"] and taste["spice"] > 0:
            v, why = v + 0.5, why or ("Hot, the way you like it" if taste["spice"] == 3 else "Your usual spice level")
        if base_name(d.name) in had:
            v -= 0.8  # they know that one already
        scored.append((v, d, why or (f"Rated {d.rating:.1f}" if d.rating else "New to you")))
    out, names, kitchens = [], set(), defaultdict(int)
    for v, d, why in sorted(scored, key=lambda p: (-p[0], p[1].price, p[1].name)):
        if base_name(d.name) in names or kitchens[d.restaurant_id] >= 2:
            continue
        names.add(base_name(d.name))
        kitchens[d.restaurant_id] += 1
        out.append((d, why))
        if len(out) == n:
            break
    return out


def home(s: Session, user: User, c: Constraints, taste: dict) -> dict:
    """Everything the first page needs, from one reading of the city's menus."""
    pool = [d for d in _pool(s, user, user.profile.city) if _suits(d, c)]
    _, sections = browse(s, user, user.profile.city, c, Browse(limit=1), pool)
    combos, _ = browse(s, user, user.profile.city, c, Browse(section="combos", limit=10), pool)
    by: dict = defaultdict(list)
    for d in sorted(pool, key=_strength):
        by[d.restaurant].append(d)
    addr = catalog.delivery_address(user)
    hits = [catalog.SearchHit(r, catalog.distance_km(r, addr), catalog.eta_minutes(r, addr), True, by[r], 0) for r in by]
    near = sorted(hits, key=lambda h: (h.distance_km, h.restaurant.name))[:6]
    places = sorted((h for h in hits if h.restaurant.rating is not None), key=lambda h: (-h.restaurant.rating, h.restaurant.name))[:6]
    picks = recommend(s, user, c, taste, pool=pool)
    shown = {base_name(d.name) for d, _ in picks}  # one kitchen's version of each dish, and nothing the row above already shows
    popular = []
    for d in sorted(pool, key=_strength):
        if len(popular) < 10 and d.rating is not None and base_name(d.name) not in shown:
            shown.add(base_name(d.name))
            popular.append(d)
    return {"sections": sections, "combos": combos, "places": places, "near": near, "popular": popular, "picks": picks, "best": best_sellers(s, user.profile.city, user, c), "recent": recent(s, user)}


def reorder(s: Session, user: User, order: Order, replace: bool) -> dict:
    """Puts an old order back in the cart at today's prices. Anything that can't be added is named with its reason, never dropped quietly."""
    from . import cart as cart_svc
    cart = cart_svc.load_cart(s, user, lock=True)
    if cart.items and not replace:
        raise DomainError("CART_NOT_EMPTY", f"Your cart has dishes from {cart.restaurant.name}. Replace them with this order?", 409)
    ready, skipped = [], []
    for i in order.items:
        try:
            if i.dish is None:
                raise DomainError("GONE", f"{i.dish_name} is no longer on the menu.", 409)
            cart_svc.check(s, user, i.dish, [o["code"] for o in i.options or []])
            ready.append(i)
        except DomainError as e:
            skipped.append({"name": i.dish_name, "reason": e.message})
    if not ready:
        raise DomainError("NOTHING_TO_REORDER", " ".join(x["reason"] for x in skipped) or "Nothing from that order is available now.", 409)
    for n, i in enumerate(ready):
        cart = cart_svc.set_item(s, user, i.dish_id, i.quantity, options=[o["code"] for o in i.options or []], start_over=n == 0)
    return {"cart": cart, "skipped": skipped}

