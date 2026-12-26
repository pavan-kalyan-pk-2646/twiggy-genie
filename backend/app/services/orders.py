"""Two-step ordering, tracking and the delivery simulator.

preview_order -> confirmation id bound to (user, exact cart state, prices, limits, address, expiry)
place_order   -> re-checks all of it under row locks, then burns the id
"""
from __future__ import annotations

import hashlib
import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..clock import now
from ..config import get_settings
from ..errors import DomainError, not_found
from ..models import ORDER_FLOW, Address, Order, OrderConfirmation, OrderItem, OrderStatusEvent, Restaurant, User
from . import catalog, geo
from .cart import Quote, _reset, assert_dish_allowed, load_cart, quote
from .options import chosen, unit_price
from .users import delivery_address

ACCEPT_AFTER, PREPARE_AFTER = 1, 2  # simulated minutes
NOTES = {
    "PLACED": "Order received.",
    "ACCEPTED": "The restaurant accepted your order.",
    "PREPARING": "Your food is being prepared.",
    "OUT_FOR_DELIVERY": "A simulated rider picked up your order.",
    "DELIVERED": "Delivered (simulated).",
    "CANCELLED": "Order cancelled.",
}


def _fingerprint(q: Quote, address: Address | None) -> str:
    cart = q.cart
    state = {
        "cart": str(cart.id), "version": cart.version, "restaurant": str(cart.restaurant_id), 
        # The words and position too, not only the id: an address can be edited after the bill was shown.
        "address": [str(address.id), address.label, address.line1, address.area, address.city, address.pincode, address.latitude, address.longitude] if address else None,
        "items": sorted((str(i.dish_id), i.options_key, i.quantity, str(unit_price(i.dish, i.options))) for i in cart.items),
        "total": str(q.totals.total), "limits": [q.constraints.diet, q.constraints.allergens, str(q.constraints.budget)],
    }
    return hashlib.sha256(json.dumps(state, sort_keys=True).encode()).hexdigest()


def _validate(user: User, q: Quote) -> None:
    cart = q.cart
    if not cart.items or cart.restaurant is None:
        raise DomainError("EMPTY_CART", "Your cart is empty.", 409)
    if not catalog.is_open(cart.restaurant):
        raise DomainError("RESTAURANT_CLOSED", f"{cart.restaurant.name} is closed right now, so it cannot take this order.", 409)
    address = delivery_address(user)
    if address is None:
        raise DomainError("NO_ADDRESS", "Add a delivery address before ordering.", 409)
    if address.city.lower() != cart.restaurant.city.lower():
        raise DomainError("OUT_OF_AREA", f"{cart.restaurant.name} delivers in {cart.restaurant.city}, but your address is in {address.city}.", 409)
    for item in cart.items:
        if not item.dish.is_available:
            raise DomainError("DISH_UNAVAILABLE", f"{item.dish.name} is no longer available. Remove it to continue.", 409, dish=item.dish.name)
        assert_dish_allowed(item.dish, q.constraints, item.options)


@dataclass
class Preview:
    confirmation: OrderConfirmation
    quote: Quote


def preview_order(s: Session, user: User) -> Preview:
    cart = load_cart(s, user, lock=True)
    q = quote(user, cart)
    _validate(user, q)
    cfg = get_settings()
    conf = OrderConfirmation(
        id=f"cnf_{secrets.token_urlsafe(24)}", user_id=user.id, cart_id=cart.id,
        cart_hash=_fingerprint(q, delivery_address(user)), total=q.totals.total, budget=q.constraints.budget,
        needs_budget_approval=q.over_budget, needs_high_value_approval=q.totals.total > cfg.high_value_threshold,
        created_at=now(), expires_at=now() + timedelta(seconds=cfg.confirmation_ttl_seconds))
    s.add(conf)
    s.flush()
    return Preview(conf, q)


def place_order(s: Session, user: User, confirmation_id: str, *, approve_over_budget: bool = False,
                acknowledge_high_value: bool = False) -> Order:
    conf = s.scalar(select(OrderConfirmation).where(
        OrderConfirmation.id == (confirmation_id or ""), OrderConfirmation.user_id == user.id).with_for_update())
    if conf is None:
        # Same answer for "does not exist" and "belongs to someone else", so nothing leaks.
        raise DomainError("CONFIRMATION_INVALID", "That confirmation is not valid. Preview the order again.", 403)
    if conf.used_at is not None:
        raise DomainError("CONFIRMATION_USED", "That confirmation was already used. Preview the order again to place another.", 409)
    if conf.expires_at <= now():
        raise DomainError("CONFIRMATION_EXPIRED", "That confirmation has expired. Preview the order again.", 410)

    cart = load_cart(s, user, lock=True)
    q = quote(user, cart)
    _validate(user, q)
    address = delivery_address(user)
    if _fingerprint(q, address) != conf.cart_hash:
        raise DomainError("CART_CHANGED", "Your cart, its prices or your limits changed after the preview. Please review it again.", 409,
                          previewed_total=float(conf.total), current_total=float(q.totals.total))
    if conf.needs_budget_approval and not approve_over_budget:
        raise DomainError("BUDGET_APPROVAL_REQUIRED", f"The total of ₹{q.totals.total} is above your ₹{q.constraints.budget:.0f} budget. "
                          "Approve going over budget to continue.", 409, total=float(q.totals.total), budget=float(q.constraints.budget))
    if conf.needs_high_value_approval and not acknowledge_high_value:
        raise DomainError("HIGH_VALUE_APPROVAL_REQUIRED", f"Orders above ₹{get_settings().high_value_threshold:.0f} need an extra confirmation.",
                          409, total=float(q.totals.total))

    t = now()
    conf.used_at = t
    order = Order(
        code="TG-" + "".join(secrets.choice("ABCDEFGHJKMNPQRSTUVWXYZ23456789") for _ in range(6)), user_id=user.id,
        restaurant_id=cart.restaurant_id, restaurant=cart.restaurant, confirmation_id=conf.id, status="PLACED",
        subtotal=q.totals.subtotal, packaging_fee=q.totals.packaging_fee, delivery_fee=q.totals.delivery_fee, tax=q.totals.tax,
        total=q.totals.total, prep_minutes=q.prep_minutes, eta_minutes=q.eta_minutes, distance_km=q.distance_km,
        delivery_address={"label": address.label, "line1": address.line1, "area": address.area, "city": address.city, "pincode": address.pincode,
                          "latitude": address.latitude, "longitude": address.longitude, "precision": geo.precision(address.city, address.area, address.latitude, address.longitude)},
        simulation_speed=get_settings().simulation_speed, placed_at=t,
        items=[OrderItem(position=n, dish_id=i.dish_id, dish=i.dish, dish_name=i.dish.name, category=i.dish.category, diet_type=i.dish.diet_type,
                         unit_price=unit_price(i.dish, i.options), quantity=i.quantity, line_total=unit_price(i.dish, i.options) * i.quantity,
                         options=[{"code": o["code"], "name": o["name"], "price": o["price"]} for o in chosen(i.dish, i.options)])
               for n, i in enumerate(cart.items)],
        events=[OrderStatusEvent(status="PLACED", note=NOTES["PLACED"], occurred_at=t)])
    s.add(order)
    _reset(cart)
    cart.version += 1
    s.flush()
    return order


# --- Simulator -----------------------------------------------------------------------------

def _schedule(o: Order) -> dict[str, datetime]:
    """When each stage happens, in real time. Fixed at placement, so tracking never jumps around."""
    def at(sim_minutes: float) -> datetime:
        return o.placed_at + timedelta(minutes=sim_minutes / o.simulation_speed)
    out = max(o.prep_minutes, PREPARE_AFTER + 1)
    return {"PLACED": o.placed_at, "ACCEPTED": at(ACCEPT_AFTER), "PREPARING": at(PREPARE_AFTER), "OUT_FOR_DELIVERY": at(out),
            "DELIVERED": at(max(o.eta_minutes, out + 1))}


def due_at(o: Order) -> datetime:
    return _schedule(o)["DELIVERED"]


def advance(o: Order, t: datetime | None = None) -> bool:
    """Move an order through every stage that is due, in sequence. The caller must hold the row lock."""
    t = t or now()
    if o.status not in ORDER_FLOW[:-1]:
        return False
    due = _schedule(o)
    moved = False
    for status in ORDER_FLOW[ORDER_FLOW.index(o.status) + 1:]:
        if due[status] > t:
            break
        o.status = status
        o.events.append(OrderStatusEvent(status=status, note=NOTES[status], occurred_at=due[status]))
        moved = True
    return moved


def advance_all(s: Session) -> int:
    rows = s.scalars(select(Order).where(Order.status.not_in(("DELIVERED", "CANCELLED")))
                     .options(selectinload(Order.events)).with_for_update(skip_locked=True).limit(200))
    return sum(advance(o) for o in rows)


@dataclass
class Tracking:
    order: Order
    progress: float           # 0..1 over the whole order
    rider_progress: float     # 0..1 from restaurant to door
    minutes_remaining: int    # simulated minutes
    can_cancel: bool


def tracking(o: Order) -> Tracking:
    sch, t = _schedule(o), now()
    def frac(a: datetime, b: datetime) -> float:
        return min(1.0, max(0.0, (t - a) / (b - a))) if b > a else 1.0
    if o.status == "CANCELLED":
        return Tracking(o, 0, 0, 0, False)
    if o.status == "DELIVERED":
        return Tracking(o, 1, 1, 0, False)
    left = max(0.0, (sch["DELIVERED"] - t).total_seconds() / 60 * o.simulation_speed)
    return Tracking(o, round(frac(sch["PLACED"], sch["DELIVERED"]), 4), round(frac(sch["OUT_FOR_DELIVERY"], sch["DELIVERED"]), 4),
                    max(1, round(left)), o.status in ("PLACED", "ACCEPTED"))


def _load(s: Session, user: User, order_ref: uuid.UUID | str | None, lock: bool) -> Order:
    q = select(Order).where(Order.user_id == user.id).options(
        selectinload(Order.items).selectinload(OrderItem.dish), selectinload(Order.events),
        selectinload(Order.restaurant).selectinload(Restaurant.cuisines)).execution_options(populate_existing=True)
    if order_ref in (None, ""):
        q = q.order_by(Order.placed_at.desc()).limit(1)
    else:
        try:
            q = q.where(Order.id == uuid.UUID(str(order_ref)))
        except ValueError:
            q = q.where(Order.code == str(order_ref).strip().upper())
    o = s.scalar(q.with_for_update(of=Order) if lock else q)
    if o is None:
        raise not_found("Order")
    return o


def track_order(s: Session, user: User, order_ref: uuid.UUID | str | None = None) -> Tracking:
    o = _load(s, user, order_ref, lock=True)
    advance(o)
    s.flush()
    return tracking(o)


def cancel_order(s: Session, user: User, order_ref: uuid.UUID | str | None = None, reason: str = "") -> Tracking:
    o = _load(s, user, order_ref, lock=True)
    advance(o)
    s.flush()
    if o.status == "CANCELLED":
        raise DomainError("ALREADY_CANCELLED", f"Order {o.code} is already cancelled.", 409)
    if o.status not in ("PLACED", "ACCEPTED"):
        raise DomainError("TOO_LATE_TO_CANCEL", f"Order {o.code} can no longer be cancelled: it is {o.status.replace('_', ' ').lower()}.", 409, order_status=o.status)
    o.status = "CANCELLED"
    o.cancel_reason = (reason or "Cancelled by customer")[:300]
    o.events.append(OrderStatusEvent(status="CANCELLED", note=NOTES["CANCELLED"], occurred_at=now()))
    s.flush()
    return tracking(o)


# How an order can be paid for in this demo. Nothing is ever charged, and no card, bank or UPI details are asked for or stored.
PAYMENTS = {"upi": "UPI", "card": "Card", "netbanking": "Net banking", "wallet": "Wallet", "cod": "Cash on delivery"}


def pay(s: Session, user: User, order_ref: uuid.UUID | str, method: str) -> Tracking:
    """Records the demo payment chosen for an order. Once, by its owner, and not for a cancelled order."""
    o = _load(s, user, order_ref, lock=True)
    if o.status == "CANCELLED":
        raise DomainError("ORDER_CANCELLED", f"Order {o.code} is cancelled, so there is nothing to pay.", 409)
    if payment_of(o) != "cod":
        raise DomainError("ALREADY_PAID", f"Order {o.code} is already paid.", 409)
    o.payment_method = f"{method.upper()}_SIMULATED"
    s.flush()
    return tracking(o)


def payment_of(o: Order) -> str:
    key = (o.payment_method or "").removesuffix("_SIMULATED").lower()
    return key if key in PAYMENTS else "cod"


def placed_from(s: Session, user: User, confirmation_ids: list[str]) -> dict[str, Order]:
    """Which of these bills became an order. Only ever this customer's own."""
    rows = s.scalars(select(Order).where(Order.user_id == user.id, Order.confirmation_id.in_(confirmation_ids)))
    return {o.confirmation_id: o for o in rows}


def list_orders(s: Session, user: User, limit: int = 50, active_only: bool = False) -> list[Order]:
    q = select(Order).where(Order.user_id == user.id).order_by(Order.placed_at.desc()).limit(limit).options(
        selectinload(Order.items).selectinload(OrderItem.dish), selectinload(Order.events), selectinload(Order.restaurant).selectinload(Restaurant.cuisines))
    if active_only:
        q = q.where(Order.status.not_in(("DELIVERED", "CANCELLED")))
    rows = list(s.scalars(q.with_for_update(of=Order)))
    for o in rows:
        advance(o)
    s.flush()
    return [o for o in rows if not active_only or o.status not in ("DELIVERED", "CANCELLED")]
