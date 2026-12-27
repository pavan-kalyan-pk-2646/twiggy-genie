"""Cart rules and pricing. The server is the only place a total is ever calculated."""
from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, joinedload, selectinload

from ..errors import DomainError
from ..models import Cart, CartItem, Dish, Restaurant, User
from . import catalog
from .guardrails import Constraints, cannot_check, cannot_check_message, dish_violations, effective_constraints, normalise_allergens, stricter_diet
from .options import key as option_key
from .options import unit_price, violations
from .users import delivery_address

GST = Decimal("0.05")
PACKAGING_PER_DISH = Decimal("5")
PACKAGING_CAP = Decimal("30")
DELIVERY_BASE, DELIVERY_PER_KM, DELIVERY_CAP = Decimal("15"), Decimal("4"), Decimal("60")
MAX_QTY = 20


def money(v: Decimal) -> Decimal:
    return v.quantize(Decimal("0.01"), ROUND_HALF_UP)


@dataclass
class Totals:
    subtotal: Decimal
    packaging_fee: Decimal
    delivery_fee: Decimal
    tax: Decimal
    total: Decimal


def price(lines: list[tuple[Decimal, int]], km: float) -> Totals:
    if not lines:
        z = Decimal("0.00")
        return Totals(z, z, z, z, z)
    sub = money(sum((p * q for p, q in lines), Decimal(0)))
    pack = money(min(PACKAGING_PER_DISH * sum(q for _, q in lines), PACKAGING_CAP))
    deliv = money(min(DELIVERY_BASE + DELIVERY_PER_KM * Decimal(str(km)), DELIVERY_CAP))
    tax = money(sub * GST)
    return Totals(sub, pack, deliv, tax, sub + pack + deliv + tax)


@dataclass
class Quote:
    cart: Cart
    totals: Totals
    distance_km: float
    prep_minutes: int
    eta_minutes: int
    constraints: Constraints

    @property
    def over_budget(self) -> bool:
        return self.constraints.budget is not None and self.totals.total > self.constraints.budget


def load_cart(s: Session, user: User, *, lock: bool = False) -> Cart:
    s.execute(insert(Cart).values(id=uuid.uuid4(), user_id=user.id, version=1).on_conflict_do_nothing(index_elements=["user_id"]))
    q = select(Cart).where(Cart.user_id == user.id).options(
        selectinload(Cart.items).joinedload(CartItem.dish).selectinload(Dish.allergens),
        selectinload(Cart.restaurant).selectinload(Restaurant.cuisines)).execution_options(populate_existing=True)
    return s.scalars(q.with_for_update(of=Cart) if lock else q).one()


def quote(user: User, cart: Cart) -> Quote:
    addr = delivery_address(user)
    dishes = [i.dish for i in cart.items]
    km = catalog.distance_km(cart.restaurant, addr) if cart.restaurant else 0.0
    return Quote(cart, price([(unit_price(i.dish, i.options), i.quantity) for i in cart.items], km), km,
                 catalog.prep_minutes(cart.restaurant, dishes) if cart.restaurant else 0,
                 catalog.eta_minutes(cart.restaurant, addr, dishes) if cart.restaurant else 0,
                 effective_constraints(user, cart))


def single_total(dish: Dish, km: float, qty: int = 1) -> Decimal:
    return price([(dish.price, qty)], km).total


def _touch(cart: Cart) -> None:
    cart.version += 1


def _reset(cart: Cart) -> None:
    cart.items.clear()
    cart.restaurant_id, cart.restaurant = None, None
    cart.session_diet, cart.session_allergens, cart.session_budget = None, [], None


def tighten(cart: Cart, *, diet: str | None, allergens: list[str] | None, budget: Decimal | None) -> None:
    """Remember limits stated for this order. Diet and allergens only ever get stricter."""
    before = (cart.session_diet, list(cart.session_allergens or []), cart.session_budget)
    if diet:
        cart.session_diet = stricter_diet(cart.session_diet, diet)
    if allergens:
        known = set(cart.session_allergens or []) | set(normalise_allergens(allergens))
        cart.session_allergens = sorted(known - set(cannot_check(sorted(known))))
    if budget is not None:
        cart.session_budget = budget
    if before != (cart.session_diet, list(cart.session_allergens or []), cart.session_budget):
        _touch(cart)


def assert_dish_allowed(dish: Dish, c: Constraints, codes: list[str] = ()) -> None:
    problems = dish_violations(dish, c) + violations(dish, list(codes), c)
    if problems:
        raise DomainError(problems[0]["code"], " ".join(p["message"] for p in problems), 422, dish=dish.name, violations=problems)


def check(s: Session, user: User, dish: Dish, codes: list[str]) -> None:
    """Could this customer order this dish, with these choices, right now?"""
    if not dish.is_available:
        raise DomainError("DISH_UNAVAILABLE", f"{dish.name} is not available right now.", 409, dish=dish.name)
    if not catalog.is_open(dish.restaurant):
        raise DomainError("RESTAURANT_CLOSED", f"{dish.restaurant.name} is closed right now.", 409, restaurant=dish.restaurant.name)
    assert_dish_allowed(dish, effective_constraints(user), codes)


def _line(cart: Cart, dish: Dish, codes: list[str] | None, mode: str) -> CartItem | None:
    """The cart line a request is about. Without choices: the plain one when adding; when changing, the only line of that dish."""
    lines = [i for i in cart.items if i.dish_id == dish.id]
    want = option_key(codes or [])
    exact = next((i for i in lines if i.options_key == want), None)
    if exact or codes is not None or mode == "add":
        return exact
    if len(lines) > 1:
        raise DomainError("WHICH_LINE", f"Your cart has {dish.name} with different choices. Say which one by sending its options.", 409)
    return lines[0] if lines else None


def set_item(s: Session, user: User, dish_ref: uuid.UUID | str, quantity: int, *, mode: str = "add", replace_cart: bool = False,
             diet: str | None = None, allergens: list[str] | None = None, budget: Decimal | None = None, options: list[str] | None = None,
             start_over: bool = False) -> Cart:
    """mode="add" increases the quantity; mode="set" makes it exactly `quantity` (0 removes the dish)."""
    if mode not in ("add", "set") or not (0 if mode == "set" else 1) <= quantity <= MAX_QTY:
        raise DomainError("BAD_QUANTITY", f"Quantity must be between {0 if mode == 'set' else 1} and {MAX_QTY}.", 422)
    if quantity and (unknown := cannot_check(normalise_allergens(allergens))):
        raise DomainError("ALLERGEN_CANNOT_BE_CHECKED", cannot_check_message(unknown), 422)
    cart = load_cart(s, user, lock=True)
    dish = catalog.get_dish(s, dish_ref)
    if start_over and cart.items:
        cart.items.clear()
        s.flush()
    existing = _line(cart, dish, options, mode)
    codes = list(existing.options) if existing else sorted(set(options or []))

    if mode == "set" and quantity == 0:
        if existing is None:
            raise DomainError("NOT_IN_CART", "That dish is not in your cart.", 404)
        cart.items.remove(existing)
        if not cart.items:
            _reset(cart)
        _touch(cart)
        s.flush()
        return cart

    r = dish.restaurant
    check(s, user, dish, codes)
    assert_dish_allowed(dish, effective_constraints(user, cart, diet=diet, allergens=allergens), codes)

    if cart.restaurant_id and cart.restaurant_id != r.id and cart.items:
        if not replace_cart:
            raise DomainError("DIFFERENT_RESTAURANT", f"Your cart has dishes from {cart.restaurant.name}. An order can come from one "
                              "restaurant only; replace the cart to switch.", 409, current_restaurant=cart.restaurant.name)
        cart.items.clear()
        s.flush()
        existing = None
    tighten(cart, diet=diet, allergens=allergens, budget=budget)
    new_qty = quantity + (existing.quantity if existing and mode == "add" else 0)
    if new_qty > MAX_QTY:
        raise DomainError("BAD_QUANTITY", f"You can order at most {MAX_QTY} of one dish.", 422)
    if existing:
        existing.quantity = new_qty
    else:
        cart.items.append(CartItem(cart_id=cart.id, dish_id=dish.id, dish=dish, quantity=new_qty, options=codes, options_key=option_key(codes)))
    cart.restaurant_id, cart.restaurant = r.id, r
    # Constraints may have just tightened: nothing already in the cart may break them.
    c = effective_constraints(user, cart)
    for item in cart.items:
        assert_dish_allowed(item.dish, c, item.options)
    _touch(cart)
    s.flush()
    return cart


def set_limits(s: Session, user: User, *, diet: str | None = None, allergens: list[str] | None = None,
               budget: Decimal | None = None) -> Cart:
    cart = load_cart(s, user, lock=True)
    tighten(cart, diet=diet, allergens=allergens, budget=budget)
    s.flush()
    return cart


def clear(s: Session, user: User) -> Cart:
    cart = load_cart(s, user, lock=True)
    _reset(cart)
    _touch(cart)
    s.flush()
    return cart
