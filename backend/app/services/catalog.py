"""Restaurant and menu discovery."""
from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from datetime import time
from decimal import Decimal

from sqlalchemy import and_, func, or_, select, true
from sqlalchemy.orm import Session, joinedload, selectinload, subqueryload

from ..clock import now_ist
from ..config import get_settings
from ..errors import DomainError
from ..models import PUBLIC_IDS, Address, Cuisine, Dish, Restaurant, RestaurantCuisine, User
from . import food, geo
from .guardrails import DIET_ALLOWS, Constraints, dish_violations, looks_like_injection
from .users import delivery_address, measured_from


def is_open(r: Restaurant) -> bool:
    if not r.accepting_orders:
        return False
    if not get_settings().enforce_opening_hours or r.opens_at is None or r.closes_at is None or r.opens_at == r.closes_at:
        return True  # hours not enforced, not published, or round the clock
    t: time = now_ist().time()
    if r.opens_at < r.closes_at:
        return r.opens_at <= t < r.closes_at
    return t >= r.opens_at or t < r.closes_at  # closes after midnight


def listed(s: Session, user: User | None = None):
    """Which catalogue is on show. Invented sample data steps aside once the official dataset is in; its rows stay for old orders."""
    want = get_settings().catalogue_source
    if want == "auto":
        want = "official" if s.scalar(select(Restaurant.id).where(Restaurant.source == "official").limit(1)) else "all"
    if want == "official" and get_settings().show_demo_menu and not (user and user.is_eval):
        return Restaurant.source.in_(("official", "demo"))
    return true() if want == "all" else Restaurant.source == want


def _by_ref(model, ref: uuid.UUID | str):
    try:
        return model.id == uuid.UUID(str(ref))
    except ValueError:
        return and_(model.source.in_(PUBLIC_IDS), model.external_id == str(ref).strip().upper())


def distance_km(r: Restaurant, address: Address | None) -> float:
    if r.latitude is not None and r.longitude is not None and address is not None and address.latitude is not None \
            and address.longitude is not None and address.city.lower() == r.city.lower():
        return geo.road_km((address.latitude, address.longitude), (r.latitude, r.longitude))
    if r.fixed_distance_km is not None:
        return round(r.fixed_distance_km, 1)
    return geo.DEFAULT_DISTANCE_KM


def prep_minutes(r: Restaurant, dishes: list[Dish] | None = None) -> int:
    """Dishes are cooked in parallel, so the slowest one decides."""
    if not dishes:
        return r.prep_minutes
    return max(d.prep_minutes if d.prep_minutes is not None else r.prep_minutes for d in dishes)


def eta_minutes(r: Restaurant, address: Address | None, dishes: list[Dish] | None = None) -> int:
    return prep_minutes(r, dishes) + geo.travel_minutes(distance_km(r, address))


@dataclass
class SearchFilters:
    query: str = ""
    cuisine: str | None = None
    city: str | None = None
    veg_only: bool = False
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    min_rating: float | None = None
    max_eta_minutes: int | None = None
    min_spice: int | None = None
    max_spice: int | None = None
    include_closed: bool = True
    require_dishes: bool = False   # drop restaurants with nothing this customer can eat
    sort: str = "relevance"
    limit: int = 20


@dataclass
class SearchHit:
    restaurant: Restaurant
    distance_km: float
    eta_minutes: int
    open: bool
    dishes: list[Dish]
    score: float
    named: bool = False  # the customer wrote this restaurant's name
    fit: int = 0         # how well its best dish answers the search


SIDE_CATEGORIES = {"beverage", "beverages", "bread", "breads", "dessert", "desserts", "soup", "drinks"}
_WORD = re.compile(r"[a-z0-9]+")


def tokens(text: str) -> list[str]:
    out = []
    for w in _WORD.findall(text.lower()):
        out.append(w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w)
    return out


def _like(tok: str) -> str:
    return f"%{tok}%"  # tokens are [a-z0-9] only, so no LIKE wildcards can be smuggled in


def _in(tok: str, text: str) -> bool:
    """Words match inside words ("noodle" in "noodles"); numbers must match whole, or "7" would find "Dosa Junction 97"."""
    return tok in text.split() if tok.isdigit() else tok in text


def rate(want: tuple[str, ...], rows, restaurants: dict[uuid.UUID, Restaurant]) -> tuple[dict[uuid.UUID, float], set[uuid.UUID]]:
    """Which dishes answer a search and how well, best first in number. `rows` need id, restaurant_id, name, category, diet_type and description.

    A restaurant's name counts when it is written in full ("Biryani Hub 34"), when it goes with a dish ("dosa at Spice House"), or when nothing on
    any menu matches. So "biryani" means the dish, even with a seafood place called Biryani Hub about.
    """
    fits: dict[uuid.UUID, float] = {}
    place = {rid: food.words(f"{r.name} {r.area}") for rid, r in restaurants.items()}
    kinds = {rid: " ".join(c.name for c in r.cuisines) for rid, r in restaurants.items()}
    whole = {rid for rid, r in restaurants.items() if want and set(food.words(r.name)) <= set(want)}
    for d in rows:
        text = "" if looks_like_injection(d.description or "") else d.description or ""
        n = food.fit(want, d.name, d.category, d.diet_type, kinds[d.restaurant_id], text)
        if not n and d.restaurant_id in whole:
            rest = tuple(w for w in want if w not in place[d.restaurant_id])
            n = food.fit(rest, d.name, d.category, d.diet_type, kinds[d.restaurant_id], text) if rest else 0.5
        if n:
            fits[d.id] = n + (food.closeness(want, d.name) * 0.9 if n >= food.NAME else 0)
    if not fits:
        for d in rows:
            here = place[d.restaurant_id]
            rest = tuple(w for w in want if not (w in here or not w.isdigit() and any(x.startswith(w) for x in here)))
            if not any(w not in rest and not food.known(w) for w in want):
                continue  # "egg biryani" is not an egg dish at Biryani Express
            if len(rest) < len(want) and (not rest or food.fit(rest, d.name, d.category, d.diet_type, kinds[d.restaurant_id]) >= food.KIND):
                fits[d.id] = 0.5 if not rest else 1
    return fits, whole


def search(s: Session, user: User | None, f: SearchFilters, constraints: Constraints) -> list[SearchHit]:
    """`user` is None for signed-out visitors, who have to name a city and get distances from its centre."""
    city = geo.canonical_city(f.city or (user.profile.city if user else ""))
    address = measured_from(user, city)
    q = select(Restaurant).where(func.lower(Restaurant.city) == city.lower(), listed(s, user)).options(selectinload(Restaurant.cuisines))
    if f.cuisine:
        want = tokens(f.cuisine)
        q = q.where(Restaurant.id.in_(select(RestaurantCuisine.restaurant_id).join(Cuisine)
                                      .where(or_(*[Cuisine.name.ilike(_like(t)) for t in want]))) if want else True)
    if f.veg_only:
        q = q.where(Restaurant.is_pure_veg.is_(True))
    if f.min_rating is not None:
        q = q.where(Restaurant.rating >= f.min_rating)
    restaurants = {r.id: r for r in s.scalars(q)}
    if not restaurants:
        return []

    allowed = DIET_ALLOWS[constraints.diet]
    dq = select(Dish).where(Dish.restaurant_id.in_(restaurants), Dish.is_available.is_(True))
    if constraints.diet != "nonveg":
        dq = dq.where(Dish.diet_type.in_(allowed))
    if f.max_price is not None:
        dq = dq.where(Dish.price <= f.max_price)
    if f.min_price is not None:
        dq = dq.where(Dish.price >= f.min_price)
    if f.min_spice is not None:
        dq = dq.where(Dish.spice_level >= f.min_spice)
    if f.max_spice is not None:
        dq = dq.where(Dish.spice_level <= f.max_spice)
    want, fits = (), {}
    r_text = {rid: f"{r.name} {' '.join(c.name for c in r.cuisines)} {r.area}".lower() for rid, r in restaurants.items()}
    whole: set[uuid.UUID] = set()  # restaurants the customer named in full: their whole menu is the answer
    if f.query.strip():
        rows = s.execute(dq.with_only_columns(Dish.id, Dish.restaurant_id, Dish.name, Dish.category, Dish.diet_type, Dish.description)).all()
        want = food.read(f.query, {*(food.base(x.name) for x in rows), *(r.name for r in restaurants.values()), *(r.area for r in restaurants.values() if r.area)})
        fits, whole = rate(want, rows, restaurants)
        dq = dq.where(Dish.id.in_(fits))

    matched: dict[uuid.UUID, list[tuple[float, Dish]]] = {}
    for d in s.scalars(dq.options(subqueryload(Dish.allergens))) if fits or not want else ():
        if not dish_violations(d, constraints):
            matched.setdefault(d.restaurant_id, []).append((fits[d.id] if want else 0, d))
    if want and matched:  # judged again without the dishes this customer can't have
        top = max(n for ps in matched.values() for n, _ in ps)
        if top >= food.NAME:
            matched = {rid: ps for rid, ps in ((rid, [p for p in ps if p[0] >= food.NAME or rid in whole]) for rid, ps in matched.items()) if ps}
    narrowed = bool(want or f.max_price is not None or f.min_price is not None or f.min_spice is not None or f.max_spice is not None)
    out: list[SearchHit] = []
    for rid, r in restaurants.items():
        pairs = matched.get(rid, [])
        name_match = rid in whole or bool(want) and not matched and all(_in(t, r_text[rid]) for t in want)
        if not pairs and (f.require_dishes or (narrowed and not name_match)):
            continue
        opened = is_open(r)
        if not f.include_closed and not opened:
            continue
        dist = distance_km(r, address)
        # When browsing, lead with a meal rather than a coffee.
        pairs.sort(key=lambda p: (-p[0], not want and p[1].category.lower() in SIDE_CATEGORIES, -(p[1].rating or 0), p[1].price))
        dishes = [d for _, d in pairs]
        eta = eta_minutes(r, address, None)
        if f.max_eta_minutes is not None:
            if narrowed or f.require_dishes:  # judge the actual dishes, which may be quicker or slower than average
                dishes = [d for d in dishes if eta_minutes(r, address, [d]) <= f.max_eta_minutes]
                if not dishes:
                    continue
                eta = min(eta_minutes(r, address, [d]) for d in dishes[:5])
            elif eta > f.max_eta_minutes:
                continue
        best = max((p[0] for p in pairs), default=0)
        score = float(r.rating or 0) * 2 - eta / 15 + (3 if opened else -20) + (4 if name_match else 0)
        out.append(SearchHit(r, dist, eta, opened, dishes, score, rid in whole, int(best)))
    keys = {
        "rating": lambda h: (-h.open, -float(h.restaurant.rating or 0)),
        "eta": lambda h: (-h.open, h.eta_minutes),
        "price": lambda h: (-h.open, min(d.price for d in h.dishes) if h.dishes else (h.restaurant.price_for_two or Decimal(99999)) / 2),
    }
    out.sort(key=keys.get(f.sort, lambda h: (-h.named, -h.fit, -h.open, -h.score)))  # the dish itself, then dishes like its name, then its kind
    return out[: f.limit]


def get_restaurant(s: Session, ref: uuid.UUID | str) -> Restaurant:
    """`ref` is a dataset id such as R001, or a UUID."""
    r = s.scalar(select(Restaurant).where(_by_ref(Restaurant, ref)).options(selectinload(Restaurant.cuisines)))
    if r is None:
        raise DomainError("NOT_FOUND", f"There is no restaurant with the id “{str(ref)[:64]}”. Use a restaurant_id from search_restaurants, such as R001.", 404)
    return r


def get_menu(s: Session, restaurant_id: uuid.UUID) -> list[Dish]:
    return list(s.scalars(select(Dish).where(Dish.restaurant_id == restaurant_id)
                          .options(selectinload(Dish.allergens), joinedload(Dish.restaurant)).order_by(Dish.category, Dish.name)))


def get_dish(s: Session, ref: uuid.UUID | str) -> Dish:
    """`ref` is a dataset id such as D0001, or a UUID."""
    d = s.scalar(select(Dish).where(_by_ref(Dish, ref))
                 .options(selectinload(Dish.allergens), joinedload(Dish.restaurant)).execution_options(populate_existing=True))
    if d is None:
        raise DomainError("NOT_FOUND", f"There is no dish with the id “{str(ref)[:64]}”. Use a dish_id from search_restaurants or get_menu, such as D0001.", 404)
    return d


def cuisines_in_city(s: Session, city: str, user: User | None = None) -> list[tuple[str, int]]:
    n = func.count(Restaurant.id)
    return [(name, c) for name, c in s.execute(
        select(Cuisine.name, n).join(RestaurantCuisine, RestaurantCuisine.cuisine_id == Cuisine.id)
        .join(Restaurant, Restaurant.id == RestaurantCuisine.restaurant_id)
        .where(func.lower(Restaurant.city) == geo.canonical_city(city).lower(), listed(s, user)).group_by(Cuisine.name).order_by(n.desc(), Cuisine.name))]


def cities(s: Session) -> list[str]:
    return list(s.scalars(select(Restaurant.city).where(listed(s)).distinct().order_by(Restaurant.city)))
