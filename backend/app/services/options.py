"""Choices a dish offers, such as size and extras. Prices and allergens of a choice are checked here, on the server, like the dish itself."""
from __future__ import annotations

from decimal import Decimal

from ..errors import DomainError
from ..models import Dish
from .guardrails import DIET_ALLOWS, Constraints, allergen_label


def key(codes: list[str]) -> str:
    return ",".join(sorted(codes))


def chosen(dish: Dish, codes: list[str]) -> list[dict]:
    """The full choice for each code, in menu order. Refuses codes this dish does not offer, and two answers to a pick-one question."""
    out, left = [], set(codes)
    for g in dish.options or []:
        hit = [c for c in g["choices"] if c["code"] in left]
        if g["type"] == "one" and len(hit) > 1:
            raise DomainError("BAD_OPTION", f"Choose one {g['name'].lower()} for {dish.name}.", 422)
        out += hit
        left -= {c["code"] for c in hit}
    if left:
        raise DomainError("BAD_OPTION", f"{dish.name} does not offer {', '.join(sorted(left))}.", 422)
    return out


def unit_price(dish: Dish, codes: list[str]) -> Decimal:
    return dish.price + sum((Decimal(str(c["price"])) for c in chosen(dish, codes)), Decimal(0))


def violations(dish: Dish, codes: list[str], c: Constraints) -> list[dict]:
    """A safe dish can stop being safe: extra cheese is dairy, a fried egg is not vegetarian."""
    out = []
    for x in chosen(dish, codes):
        hit = sorted(set(x.get("allergens", [])) & set(c.allergens))
        if hit:
            out.append({"code": "ALLERGEN_VIOLATION", "allergens": hit, "message": f"{x['name']} contains {', '.join(allergen_label(h).lower() for h in hit)}."})
        if c.diet != "nonveg" and x.get("diet_type") and x["diet_type"] not in DIET_ALLOWS[c.diet]:
            out.append({"code": "DIET_VIOLATION", "message": f"{x['name']} is {x['diet_type']}, which is not {c.diet}."})
    return out
