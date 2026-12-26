"""Accounts, profiles and bearer tokens."""
from __future__ import annotations

import hashlib
import secrets
import uuid
from collections import Counter
from datetime import timedelta
from decimal import Decimal

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session, selectinload

from ..clock import now
from ..config import get_settings
from ..errors import DomainError, not_found
from ..models import AccessToken, Address, Allergen, DietaryPreference, User, UserProfile
from .geo import area_centre, canonical_city, city_centre
from .guardrails import allergen_label, cannot_check, cannot_check_message, normalise_allergens, stricter_diet

_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash(secrets.token_hex(16))


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue_token(s: Session, user: User, kind: str = "web") -> tuple[str, AccessToken]:
    """Opaque 256-bit token. Only its SHA-256 is stored, so a database leak exposes no usable token."""
    cfg = get_settings()
    hours = cfg.eval_token_ttl_hours if kind == "eval" else cfg.token_ttl_hours
    raw = f"tg_{kind}_{secrets.token_urlsafe(32)}"
    row = AccessToken(user_id=user.id, token_hash=_hash_token(raw), kind=kind, expires_at=now() + timedelta(hours=hours))
    s.add(row)
    s.flush()
    return raw, row


def resolve_token(s: Session, raw: str | None) -> tuple[User, AccessToken] | None:
    if not raw or len(raw) > 200:
        return None
    row = s.scalar(select(AccessToken).where(AccessToken.token_hash == _hash_token(raw)))
    if row is None or row.revoked_at is not None or row.expires_at <= now():
        return None
    return s.get(User, row.user_id), row


def revoke_token(s: Session, raw: str) -> None:
    s.execute(update(AccessToken).where(AccessToken.token_hash == _hash_token(raw), AccessToken.revoked_at.is_(None))
              .values(revoked_at=now()))


def get_allergens(s: Session, names: list[str]) -> list[Allergen]:
    codes = normalise_allergens(names)
    if not codes:
        return []
    s.execute(insert(Allergen).values([{"code": c, "name": allergen_label(c)} for c in codes])
              .on_conflict_do_nothing(index_elements=["code"]))
    return list(s.scalars(select(Allergen).where(Allergen.code.in_(codes)).order_by(Allergen.code)))


def create_user(s: Session, *, email: str, password: str | None, full_name: str = "", city: str = "Hyderabad",
                diet: str = "nonveg", allergens: list[str] | None = None, budget: Decimal | None = None,
                is_eval: bool = False) -> User:
    email = email.strip().lower()
    if s.scalar(select(User.id).where(User.email == email)):
        raise DomainError("EMAIL_TAKEN", "An account with this email already exists.", 409)
    city = canonical_city(city)
    user = User(email=email, password_hash=_hasher.hash(password) if password else None, is_eval=is_eval,
                profile=UserProfile(full_name=full_name.strip(), city=city, default_budget=budget),
                dietary=DietaryPreference(diet=diet), allergens=get_allergens(s, allergens or []))
    centre = city_centre(city)
    user.addresses.append(Address(label="Starting point", line1="City centre", area="", city=city,
                                  latitude=centre[0] if centre else None, longitude=centre[1] if centre else None,
                                  is_default=True))
    s.add(user)
    s.flush()
    return user


def create_eval_user(s: Session, *, diet: str, allergens: list[str], city: str, budget: Decimal | None) -> tuple[User, str]:
    user = create_user(s, email=f"eval-{uuid.uuid4().hex}@eval.twiggy.invalid", password=None, full_name="Evaluator",
                       city=city, diet=diet, allergens=allergens, budget=budget, is_eval=True)
    return user, issue_token(s, user, "eval")[0]


def authenticate(s: Session, email: str, password: str) -> User:
    user = s.scalar(select(User).where(User.email == email.strip().lower()))
    stored = user.password_hash if user and user.password_hash else _DUMMY_HASH  # same work either way
    try:
        _hasher.verify(stored, password)
    except (VerifyMismatchError, InvalidHashError):
        raise DomainError("BAD_CREDENTIALS", "That email and password do not match.", 401) from None
    if not user or not user.password_hash:
        raise DomainError("BAD_CREDENTIALS", "That email and password do not match.", 401)
    if _hasher.check_needs_rehash(stored):
        user.password_hash = _hasher.hash(password)
    return user


def update_profile(s: Session, user: User, data: dict) -> User:
    p = user.profile
    for key in ("full_name", "phone"):
        if key in data:
            setattr(p, key, data[key] or ("" if key == "full_name" else None))
    if "default_budget" in data:
        p.default_budget = data["default_budget"]
    if data.get("city"):
        p.city = canonical_city(data["city"])
        # Keep a delivery point in the new city so distance and ETA stay meaningful.
        match = next((a for a in user.addresses if a.city.lower() == p.city.lower()), None)
        if match is None:
            c = city_centre(p.city)
            match = Address(user_id=user.id, label="Starting point", line1="City centre", area="",
                            city=p.city, latitude=c[0] if c else None, longitude=c[1] if c else None)
            user.addresses.append(match)
        make_default(s, user, match)
    s.flush()
    return user


def update_preferences(s: Session, user: User, data: dict) -> User:
    if data.get("diet"):
        user.dietary.diet = data["diet"]
    if "spice_preference" in data:
        user.dietary.spice_preference = data["spice_preference"]
    if data.get("allergens") is not None:
        if unknown := cannot_check(normalise_allergens(data["allergens"])):  # said now, rather than leaving someone to think they are covered
            raise DomainError("ALLERGEN_CANNOT_BE_CHECKED", f"{cannot_check_message(unknown)} Remove it to save, and ask the restaurant before you order.", 422)
        user.allergens = get_allergens(s, data["allergens"])
    if "default_budget" in data:
        user.profile.default_budget = data["default_budget"]
    s.flush()
    return user


def taste(s: Session, user: User) -> dict:
    """What this customer's own orders say about them. Read live from the orders table, so there is nothing extra to store or go stale."""
    from ..models import Order, OrderItem, Restaurant
    rows = list(s.scalars(select(Order).where(Order.user_id == user.id, Order.status != "CANCELLED").order_by(Order.placed_at.desc()).limit(20)
                          .options(selectinload(Order.items).selectinload(OrderItem.dish), selectinload(Order.restaurant).selectinload(Restaurant.cuisines))))
    cuisines, dishes = Counter(c.name for o in rows for c in o.restaurant.cuisines), Counter(i.dish_name for o in rows for i in o.items)
    last = rows[0] if rows and all(i.dish for i in rows[0].items) else None
    return {"spice": user.dietary.spice_preference, "orders": len(rows), "cuisines": [c for c, n in cuisines.most_common(3) if n >= 2], "dishes": [d for d, _ in dishes.most_common(3)],
            "last_order": {"restaurant_id": last.restaurant.public_id, "restaurant": last.restaurant.name,
                           "items": [{"dish_id": i.dish.public_id, "name": i.dish_name, "quantity": i.quantity, "options": [o["code"] for o in i.options or []]} for i in last.items]} if last else None}


def remember(s: Session, user: User, *, diet: str | None, allergens: list[str], budget: Decimal | None, spice: str | None) -> list[str]:
    """Save what the customer asked Genie to remember. Diet and allergies only get stricter here; loosening them takes the Preferences page."""
    saved = []
    if diet and stricter_diet(user.dietary.diet, diet) != user.dietary.diet:
        user.dietary.diet = stricter_diet(user.dietary.diet, diet)
        saved.append({"veg": "vegetarian", "jain": "Jain", "eggetarian": "eggetarian"}[user.dietary.diet])
    have = {a.code for a in user.allergens}
    if new := sorted(set(allergens) - have - set(cannot_check(allergens))):
        user.allergens = get_allergens(s, sorted(have | set(new)))
        saved.append("no " + " or ".join(allergen_label(a).lower() for a in new))
    if budget:
        user.profile.default_budget = budget
        saved.append(f"usual budget ₹{budget:g}")
    if spice:
        user.dietary.spice_preference = {"mild": 1, "medium": 2, "spicy": 3}[spice]
        saved.append(f"likes it {spice}")
    s.flush()
    return saved


def make_default(s: Session, user: User, address: Address) -> None:
    for a in user.addresses:
        a.is_default = False
    s.flush()  # clear first: a partial unique index allows only one default
    address.is_default = True
    s.flush()


def _position(city: str, area: str) -> tuple[float | None, float | None]:
    """The best honest starting point when no position was shared: the area if we know it, else the city centre."""
    return area_centre(city, area) or city_centre(city) or (None, None)


def add_address(s: Session, user: User, data: dict) -> Address:
    default = data.pop("is_default", False)
    data["city"] = canonical_city(data["city"])
    if data.get("latitude") is None or data.get("longitude") is None:
        data["latitude"], data["longitude"] = _position(data["city"], data.get("area", ""))
    a = Address(user_id=user.id, is_default=False, **data)
    user.addresses.append(a)
    s.flush()
    if default or len(user.addresses) == 1:
        make_default(s, user, a)
        user.profile.city = a.city
    return a


def edit_address(s: Session, user: User, a: Address, data: dict) -> Address:
    default = data.pop("is_default", False)
    data["city"] = canonical_city(data["city"])
    if data.get("latitude") is None or data.get("longitude") is None:
        if (data["city"], data["area"]) == (a.city, a.area):
            data["latitude"], data["longitude"] = a.latitude, a.longitude  # only the wording changed
        else:
            data["latitude"], data["longitude"] = _position(data["city"], data["area"])
    for k, v in data.items():
        setattr(a, k, v)
    s.flush()
    if default and not a.is_default:
        make_default(s, user, a)
    if a.is_default:
        user.profile.city = a.city
    return a


def get_address(user: User, address_id: uuid.UUID) -> Address:
    a = next((a for a in user.addresses if a.id == address_id), None)
    if a is None:
        raise not_found("Address")
    return a


def delete_address(s: Session, user: User, address_id: uuid.UUID) -> None:
    a = get_address(user, address_id)
    if a.is_default:
        raise DomainError("DEFAULT_ADDRESS", "Choose another default address before deleting this one.", 409)
    user.addresses.remove(a)


def delivery_address(user: User) -> Address | None:
    return next((a for a in user.addresses if a.is_default), None) or (user.addresses[0] if user.addresses else None)


def measured_from(user: User | None, city: str) -> Address | None:
    """Where distance and time are measured from. A visitor has no address yet, so it is the city's centre, and the pages say so. Never saved."""
    if user:
        a = delivery_address(user)
        if a is None or not city or a.city.lower() == canonical_city(city).lower():
            return a  # looking at another city: their own address says nothing about distances there
    c = city_centre(city)
    return Address(label="", line1="City centre", area="", city=canonical_city(city), latitude=c[0], longitude=c[1]) if c else None
