"""The eight commerce tools. MCP exposes them and the in-app Genie calls them: one implementation, one set of rules."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.orm import Session

from .models import User
from .schemas import (AllergenName, CartOut, Diet, In, LimitsOut, MenuOut, OrderOut, PreviewOut, RestaurantOut, Rupees, SearchOut, DishOut)
from .services import cart as cart_svc
from .services import catalog, geo, orders
from .errors import DomainError
from .services.guardrails import Constraints, cannot_check, cannot_check_message, dish_violations, effective_constraints, unlisted_warning
from .services.users import measured_from


Ref = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]


class LimitArgs(In):
    diet: Diet | None = Field(None, description="Stricter diet for this order. It can tighten the saved profile, never loosen it.")
    exclude_allergens: Annotated[list[AllergenName], Field(max_length=30)] = Field(
        default_factory=list, description="Extra allergens to avoid, on top of the saved profile.")


class SearchRestaurantsIn(LimitArgs):
    query: str = Field("", max_length=120, description="Dish, craving or restaurant name, such as 'paneer biryani'. Leave empty to browse.")
    cuisine: str | None = Field(None, max_length=60)
    city: str | None = Field(None, max_length=80, description="Defaults to the customer's city.")
    pure_veg_only: bool = Field(False, description="Only restaurants that serve no meat at all. Leave false for vegetarian customers unless they ask for a pure-veg place: their diet is always applied to dishes.")
    max_price: Rupees | None = Field(None, description="Maximum price of a single dish in rupees.")
    max_total: Rupees | None = Field(None, description="Maximum payable total for one portion, including fees.")
    min_rating: float | None = Field(None, ge=0, le=5)
    max_eta_minutes: int | None = Field(None, ge=5, le=240)
    spice: Literal["mild", "medium", "spicy"] | None = None
    include_closed: bool = False
    sort: Literal["relevance", "rating", "eta", "price"] = "relevance"
    limit: int = Field(6, ge=1, le=20)


class GetMenuIn(LimitArgs):
    restaurant_id: Ref = Field(description="From search_restaurants, such as R001.")
    category: str | None = Field(None, max_length=80)
    include_unsafe: bool = Field(False, description="Also list dishes that break the customer's limits, with reasons. They still cannot be ordered.")


class AddToCartIn(LimitArgs):
    dish_id: Ref = Field(description="From search_restaurants or get_menu, such as D0001.")
    quantity: int = Field(1, ge=0, le=20)
    options: Annotated[list[Annotated[str, StringConstraints(max_length=60)]], Field(max_length=12)] | None = Field(
        None, description="Choice codes from the dish's options, such as size or extras. Leave out for the plain dish.")
    mode: Literal["add", "set"] = Field("add", description="'add' increases the quantity. 'set' makes it exactly this number; 'set' with 0 removes the dish.")
    replace_cart: bool = Field(False, description="Empty a cart from another restaurant first. Ask the customer before using this.")
    budget: Rupees | None = Field(None, description="Total budget the customer stated for this order.")


class NoArgs(In):
    pass


class PlaceOrderIn(In):
    confirmation_id: str = Field(min_length=8, max_length=64, description="From preview_order.")
    approve_over_budget: bool = Field(False, description="True only if the customer explicitly approved exceeding their budget.")
    acknowledge_high_value: bool = Field(False, description="True only if the customer explicitly approved an order above ₹2,000.")


class OrderRefIn(In):
    order_id: str | None = Field(None, max_length=64, description="Order id or code such as TG-AB12CD. Defaults to the latest order.")


class CancelOrderIn(OrderRefIn):
    reason: str = Field("", max_length=300)


def _limits(c) -> LimitsOut:
    return LimitsOut(**c.as_dict())


def _notices(c: Constraints) -> list[str]:
    return [w for w in (unlisted_warning(c.allergens),) if w]


SPICE = {"mild": (None, 1), "medium": (1, 2), "spicy": (3, None)}


def _checkable(c: Constraints) -> Constraints:
    """An allergy no menu lists would hide every dish without a word. Say why instead."""
    if unknown := cannot_check(c.allergens):
        raise DomainError("ALLERGEN_CANNOT_BE_CHECKED", cannot_check_message(unknown), 422)
    return c


def search_restaurants(s: Session, u: User, a: SearchRestaurantsIn) -> SearchOut:
    c = _checkable(effective_constraints(u, cart_svc.load_cart(s, u), diet=a.diet, allergens=a.exclude_allergens))
    lo, hi = SPICE.get(a.spice, (None, None))
    hits = catalog.search(s, u, catalog.SearchFilters(
        query=a.query, cuisine=a.cuisine, city=a.city, veg_only=a.pure_veg_only, max_price=a.max_price or a.max_total, min_rating=a.min_rating,
        max_eta_minutes=a.max_eta_minutes, min_spice=lo, max_spice=hi, include_closed=a.include_closed, require_dishes=True, sort=a.sort, limit=60), c)
    if a.max_total is not None:
        for h in hits:
            h.dishes = [d for d in h.dishes if cart_svc.single_total(d, h.distance_km) <= a.max_total]
        hits = [h for h in hits if h.dishes]
    addr = measured_from(u, a.city or u.profile.city)
    return SearchOut(count=len(hits), city=geo.canonical_city(a.city or u.profile.city),
                     restaurants=[RestaurantOut.of(h.restaurant, addr, h, c, 4) for h in hits[: a.limit]], limits_applied=_limits(c), notices=_notices(c))


def get_menu(s: Session, u: User, a: GetMenuIn) -> MenuOut:
    c = _checkable(effective_constraints(u, cart_svc.load_cart(s, u), diet=a.diet, allergens=a.exclude_allergens))
    r = catalog.get_restaurant(s, a.restaurant_id)
    addr = measured_from(u, r.city)
    dishes = [d for d in catalog.get_menu(s, r.id) if not a.category or a.category.lower() in d.category.lower()]
    safe = [d for d in dishes if not dish_violations(d, c)]
    shown = dishes if a.include_unsafe else safe
    return MenuOut(restaurant=RestaurantOut.of(r, addr), dishes=[DishOut.of(d, r, addr, c) for d in shown],
                   hidden_for_safety=len(dishes) - len(shown), limits_applied=_limits(c), notices=_notices(c))


def add_to_cart(s: Session, u: User, a: AddToCartIn) -> CartOut:
    cart = cart_svc.set_item(s, u, a.dish_id, a.quantity, mode=a.mode, replace_cart=a.replace_cart, diet=a.diet,
                             allergens=a.exclude_allergens, budget=a.budget, options=a.options)
    return CartOut.of(cart_svc.quote(u, cart))


def view_cart(s: Session, u: User, a: NoArgs) -> CartOut:
    return CartOut.of(cart_svc.quote(u, cart_svc.load_cart(s, u)))


def preview_order(s: Session, u: User, a: NoArgs) -> PreviewOut:
    return PreviewOut.of(orders.preview_order(s, u), u)


def place_order(s: Session, u: User, a: PlaceOrderIn) -> OrderOut:
    return OrderOut.of(orders.tracking(orders.place_order(
        s, u, a.confirmation_id, approve_over_budget=a.approve_over_budget, acknowledge_high_value=a.acknowledge_high_value)))


def track_order(s: Session, u: User, a: OrderRefIn) -> OrderOut:
    return OrderOut.of(orders.track_order(s, u, a.order_id))


def cancel_order(s: Session, u: User, a: CancelOrderIn) -> OrderOut:
    return OrderOut.of(orders.cancel_order(s, u, a.order_id, a.reason))


@dataclass(frozen=True)
class Tool:
    name: str
    title: str
    description: str
    input: type[BaseModel]
    output: type[BaseModel]
    run: Callable[[Session, User, BaseModel], BaseModel]
    read_only: bool = False
    destructive: bool = False


_T = [
    Tool("search_restaurants", "Search restaurants", "Find open restaurants in the customer's city with dishes that fit their saved diet and "
         "allergies, plus any craving, cuisine, price, spice, rating or delivery-time limit. Each result lists up to four matching dishes with ids.",
         SearchRestaurantsIn, SearchOut, search_restaurants, read_only=True),
    Tool("get_menu", "Get menu", "List a restaurant's dishes with prices, diet type, spice level and allergens. Dishes the customer cannot safely "
         "have are hidden unless include_unsafe is true.", GetMenuIn, MenuOut, get_menu, read_only=True),
    Tool("add_to_cart", "Add to cart", "Add a dish, change its quantity (mode='set'), or remove it (mode='set', quantity=0). The server refuses "
         "dishes that break the customer's diet or allergies.", AddToCartIn, CartOut, add_to_cart),
    Tool("view_cart", "View cart", "Show the cart with server-calculated totals.", NoArgs, CartOut, view_cart, read_only=True),
    Tool("preview_order", "Preview order", "Re-check the whole cart and return the final bill with a short-lived confirmation_id. Show this to the "
         "customer and wait for their explicit yes. This does not place an order.", NoArgs, PreviewOut, preview_order),
    Tool("place_order", "Place order", "Place the previewed order. Requires a valid confirmation_id and the customer's explicit approval of that "
         "exact preview. Fails if anything changed since.", PlaceOrderIn, OrderOut, place_order, destructive=True),
    Tool("track_order", "Track order", "Get status, simulated progress and time remaining. Defaults to the latest order.", OrderRefIn, OrderOut,
         track_order, read_only=True),
    Tool("cancel_order", "Cancel order", "Cancel an order that the kitchen has not started preparing.", CancelOrderIn, OrderOut, cancel_order,
         destructive=True),
]
TOOLS: dict[str, Tool] = {t.name: t for t in _T}
