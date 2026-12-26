from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field, StringConstraints

from ..models import User
from ..schemas import CartOut, Diet, DishOut, OrderOut, RestaurantOut
from ..services import cart as cart_svc
from ..services import catalog, discovery, geo, orders, users
from ..services.guardrails import Constraints, effective_constraints, normalise_allergens
from ..services.users import delivery_address, measured_from
from .deps import CurrentUser, Db

router = APIRouter(prefix="/api", tags=["discovery"])


class SectionOut(BaseModel):
    key: str
    name: str
    dishes: int


class BrowseOut(BaseModel):
    city: str
    dishes: list[DishOut]
    sections: list[SectionOut]
    similar: list[DishOut] = Field(default_factory=list, description="Only when no dish matches the search: dishes of the same kind or main ingredient. They are not what was asked for.")


class PickOut(BaseModel):
    dish: DishOut
    reason: str


class BestOut(BaseModel):
    dish: DishOut
    sold: int = Field(description="Portions ordered in this app, cancelled orders left out.")


class RelatedOut(BaseModel):
    goes_with: list[DishOut]
    more_like_this: list[DishOut]


class DishQuery(BaseModel):
    section: str | None = Field(None, max_length=40)
    q: str = Field("", max_length=80)
    diet: Diet | None = None
    kind: Literal["nonveg"] | None = None
    max_price: Decimal | None = Field(None, gt=0, le=100000)
    min_spice: int | None = Field(None, ge=1, le=3)
    without: str = Field("", max_length=200, description="Allergens to leave out, comma separated. Added to the profile's.")
    max_eta: int | None = Field(None, ge=5, le=240)
    sort: Literal["popular", "price", "price_desc", "spice"] = "popular"
    limit: int = Field(48, ge=1, le=120)


class PublicDishQuery(DishQuery):
    city: str = Field("Hyderabad", max_length=80)


def _split(names: str) -> list[str]:
    return [n for n in names.split(",") if n.strip()]


def _out(rows, user: User | None, c: Constraints, city: str = "") -> list[DishOut]:
    addr = measured_from(user, city)
    return [DishOut.of(d, d.restaurant, addr, c) for d in rows]


def _browse(db, user, city, c, f: DishQuery) -> BrowseOut:
    dishes, sections = discovery.browse(db, user, city, c, discovery.Browse(f.section, f.q, f.diet, f.kind, f.max_price, f.min_spice, f.sort, f.limit, f.max_eta))
    alike = discovery.similar(db, user, city, c, f.q) if f.q.strip() and not dishes else []
    return BrowseOut(city=city, dishes=_out(dishes, user, c, city), sections=sections, similar=_out(alike, user, c, city))


@router.get("/areas")
def areas(q: Annotated[str, Query(max_length=60)] = "", city: Annotated[str | None, Query(max_length=80)] = None) -> list[dict]:
    """Localities a customer can pick by hand."""
    return geo.find_areas(q, city)


class LocateIn(BaseModel):
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)


@router.post("/locate")
def locate(body: LocateIn) -> dict:
    """Which served city and area a shared position falls in. Nothing is stored here."""
    return geo.locate(body.latitude, body.longitude)


@router.get("/dishes")
def dishes(f: Annotated[DishQuery, Query()], user: CurrentUser, db: Db) -> BrowseOut:
    """Every dish this customer can have, across open restaurants in their city, with a count for each section."""
    return _browse(db, user, user.profile.city, effective_constraints(user, diet=f.diet, allergens=_split(f.without)), f)


@router.get("/public/dishes")
def public_dishes(f: Annotated[PublicDishQuery, Query()], db: Db) -> BrowseOut:
    return _browse(db, None, geo.canonical_city(f.city), Constraints(diet=f.diet or "nonveg", allergens=normalise_allergens(_split(f.without))), f)


@router.get("/suggest")
def suggest(user: CurrentUser, db: Db, q: Annotated[str, Query(max_length=60)] = "") -> list[dict]:
    return discovery.suggest(db, user, user.profile.city, q)


@router.get("/dishes/{dish_id}/related")
def related(dish_id: str, user: CurrentUser, db: Db) -> RelatedOut:
    c = effective_constraints(user)
    goes, more = discovery.related(db, user, catalog.get_dish(db, dish_id), c)
    return RelatedOut(goes_with=_out(goes, user, c), more_like_this=_out(more, user, c))


class HomeOut(BaseModel):
    sections: list[SectionOut]
    picks: list[PickOut]
    best: list[BestOut]
    combos: list[DishOut]
    recent: list[DishOut]
    popular: list[DishOut]
    places: list[RestaurantOut]
    near: list[RestaurantOut]
    past_orders: list[OrderOut] = Field(description="Latest finished orders, for ordering again.")
    active_orders: list[OrderOut]


@router.get("/home")
def home(user: CurrentUser, db: Db) -> HomeOut:
    """The first page in one request, so the menus are read once instead of once per section."""
    c, addr = effective_constraints(user), delivery_address(user)
    history = orders.list_orders(db, user, limit=20)
    h, one = discovery.home(db, user, c, users.taste(db, user)), lambda d: DishOut.of(d, d.restaurant, addr, c)
    return HomeOut(sections=h["sections"], picks=[PickOut(dish=one(d), reason=why) for d, why in h["picks"]], best=[BestOut(dish=one(d), sold=n) for d, n in h["best"]],
                   combos=[one(d) for d in h["combos"]], recent=[one(d) for d in h["recent"]], popular=[one(d) for d in h["popular"]], places=[RestaurantOut.of(x.restaurant, addr, x, c, 3) for x in h["places"]], near=[RestaurantOut.of(x.restaurant, addr, x, c, 3) for x in h["near"]],
                   past_orders=[OrderOut.of(orders.tracking(o)) for o in [o for o in history if o.status == "DELIVERED"][:3]],
                   active_orders=[OrderOut.of(orders.tracking(o)) for o in history if o.status not in ("DELIVERED", "CANCELLED")])


@router.get("/recommendations")
def recommendations(user: CurrentUser, db: Db) -> list[PickOut]:
    c = effective_constraints(user)
    addr = delivery_address(user)
    return [PickOut(dish=DishOut.of(d, d.restaurant, addr, c), reason=why) for d, why in discovery.recommend(db, user, c, users.taste(db, user))]


@router.get("/best-sellers")
def best_sellers(user: CurrentUser, db: Db) -> list[BestOut]:
    c, addr = effective_constraints(user), delivery_address(user)
    return [BestOut(dish=DishOut.of(d, d.restaurant, addr, c), sold=n) for d, n in discovery.best_sellers(db, user.profile.city, user, c)]


@router.get("/me/favourites")
def favourites(user: CurrentUser, db: Db) -> list[DishOut]:
    return _out(discovery.favourites(db, user), user, effective_constraints(user))


@router.put("/me/favourites/{dish_id}", status_code=204)
def add_favourite(dish_id: str, user: CurrentUser, db: Db):
    discovery.set_favourite(db, user, catalog.get_dish(db, dish_id), True)


@router.delete("/me/favourites/{dish_id}", status_code=204)
def drop_favourite(dish_id: str, user: CurrentUser, db: Db):
    discovery.set_favourite(db, user, catalog.get_dish(db, dish_id), False)


@router.get("/me/favourite-restaurants")
def favourite_restaurants(user: CurrentUser, db: Db) -> list[RestaurantOut]:
    addr = delivery_address(user)
    return [RestaurantOut.of(r, addr) for r in discovery.favourite_places(db, user)]


@router.put("/me/favourite-restaurants/{restaurant_id}", status_code=204)
def add_favourite_restaurant(restaurant_id: str, user: CurrentUser, db: Db):
    discovery.set_favourite_place(db, user, catalog.get_restaurant(db, restaurant_id), True)


@router.delete("/me/favourite-restaurants/{restaurant_id}", status_code=204)
def drop_favourite_restaurant(restaurant_id: str, user: CurrentUser, db: Db):
    discovery.set_favourite_place(db, user, catalog.get_restaurant(db, restaurant_id), False)


@router.get("/me/searches")
def recent_searches(user: CurrentUser, db: Db) -> list[str]:
    return discovery.searches(db, user)


class SearchedIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]


@router.put("/me/searches", status_code=204)
def save_search(body: SearchedIn, user: CurrentUser, db: Db):
    discovery.searched(db, user, body.text)


@router.delete("/me/searches", status_code=204)
def clear_searches(user: CurrentUser, db: Db):
    discovery.forget_searches(db, user)


@router.get("/me/recent")
def recent(user: CurrentUser, db: Db) -> list[DishOut]:
    return _out(discovery.recent(db, user), user, effective_constraints(user))


@router.put("/me/recent/{dish_id}", status_code=204)
def saw(dish_id: str, user: CurrentUser, db: Db):
    discovery.viewed(db, user, catalog.get_dish(db, dish_id))


class ReorderOut(BaseModel):
    cart: CartOut
    skipped: list[dict]


@router.post("/orders/{order_id}/reorder")
def reorder(order_id: str, user: CurrentUser, db: Db, replace: bool = False) -> ReorderOut:
    """Refills the cart. It does not place anything: the customer still sees and confirms a new bill."""
    out = discovery.reorder(db, user, orders.track_order(db, user, order_id).order, replace)
    return ReorderOut(cart=CartOut.of(cart_svc.quote(user, out["cart"])), skipped=out["skipped"])
