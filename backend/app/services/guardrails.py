"""Deterministic safety rules. Every path that touches a cart or an order goes through here.

Nothing in this module asks a model for an opinion.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal

from ..models import Cart, Dish, User

# What each customer diet may eat, in terms of a dish's diet_type.
DIET_ALLOWS: dict[str, frozenset[str]] = {
    "jain": frozenset({"jain"}),
    "veg": frozenset({"jain", "veg"}),
    "eggetarian": frozenset({"jain", "veg", "egg"}),
    "nonveg": frozenset({"jain", "veg", "egg", "nonveg"}),
}

ALLERGEN_NAMES = {
    "peanuts": "Peanuts", "tree_nuts": "Tree nuts", "dairy": "Dairy", "gluten": "Gluten", "eggs": "Eggs",
    "soy": "Soy", "fish": "Fish", "shellfish": "Shellfish", "sesame": "Sesame", "mustard": "Mustard",
}
ALLERGEN_SYNONYMS: dict[str, tuple[str, ...]] = {
    "peanuts": ("peanut", "peanuts", "groundnut", "groundnuts", "moongphali", "mungfali"),
    "tree_nuts": ("tree nut", "tree nuts", "treenut", "treenuts", "cashew", "cashews", "kaju", "almond", "almonds",
                  "badam", "pistachio", "pistachios", "pista", "walnut", "walnuts", "hazelnut", "hazelnuts"),
    "dairy": ("dairy", "milk", "lactose", "ghee", "butter", "cream", "cheese", "paneer", "curd", "yogurt", "yoghurt",
              "dahi", "khoya", "malai", "makhani", "raita", "lassi", "kulfi"),
    "gluten": ("gluten", "wheat", "maida", "naan", "roti", "paratha", "noodle", "noodles", "bread", "semolina",
               "suji", "rava"),
    "eggs": ("egg", "eggs", "anda", "omelette", "mayonnaise"),
    "soy": ("soy", "soya", "soybean", "tofu"),
    "fish": ("fish", "salmon", "tuna", "pomfret", "surmai", "anchovy"),
    "shellfish": ("shellfish", "prawn", "prawns", "shrimp", "crab", "lobster", "crustacean", "crustaceans"),
    "sesame": ("sesame", "til", "tahini"),
    "mustard": ("mustard", "sarson", "kasundi"),
}
_LOOKUP = {syn: code for code, syns in ALLERGEN_SYNONYMS.items() for syn in syns}
_EVIDENCE = {
    code: re.compile(r"\b(" + "|".join(re.escape(s) for s in syns) + r")\b", re.I)
    for code, syns in ALLERGEN_SYNONYMS.items()
}
_MEAT = re.compile(r"\b(chicken|mutton|lamb|beef|pork|bacon|ham|keema|fish|prawns?|shrimp|crab|egg|eggs|anda)\b", re.I)
_MOCK = re.compile(r"\b(veg|mock|soya|soy|plant[- ]based|eggless)\b", re.I)


def normalise_allergens(raw: list[str] | None) -> list[str]:
    """Map free-form names to stable codes. Unknown names are kept, never dropped."""
    out: set[str] = set()
    for item in raw or []:
        key = re.sub(r"[_\-]+", " ", str(item).strip().lower())
        if not key or key in ("none", "nil", "na", "n/a"):
            continue
        if key in ("nut", "nuts"):
            out |= {"peanuts", "tree_nuts"}
        elif key in ("seafood",):
            out |= {"fish", "shellfish"}
        else:
            out.add(_LOOKUP.get(key) or re.sub(r"\W+", "_", key).strip("_"))
    return sorted(o for o in out if o)


def allergen_label(code: str) -> str:
    return ALLERGEN_NAMES.get(code, code.replace("_", " ").capitalize())


def stricter_diet(a: str | None, b: str | None) -> str:
    """The diet that satisfies both. Diets are nested, so this is the smaller allowed set."""
    options = [d for d in (a, b) if d]
    return min(options, key=lambda d: len(DIET_ALLOWS[d])) if options else "nonveg"


@dataclass
class Constraints:
    diet: str = "nonveg"
    allergens: list[str] = field(default_factory=list)
    budget: Decimal | None = None

    def as_dict(self) -> dict:
        return {"diet": self.diet, "allergens": self.allergens,
                "budget": float(self.budget) if self.budget is not None else None}


def effective_constraints(user: User, cart: Cart | None = None, *, diet: str | None = None,
                          allergens: list[str] | None = None, budget: Decimal | None = None) -> Constraints:
    """Profile limits plus anything stricter stated for this order. Never looser than the profile."""
    c = Constraints(diet=user.dietary.diet, allergens=[a.code for a in user.allergens],
                    budget=user.profile.default_budget)
    extra = [(diet, allergens, budget)]
    if cart is not None:
        extra.append((cart.session_diet, cart.session_allergens, cart.session_budget))
    for d, a, b in extra:
        c.diet = stricter_diet(c.diet, d)
        c.allergens = sorted(set(c.allergens) | set(normalise_allergens(a)))
        if b is not None:
            c.budget = b if c.budget is None else min(c.budget, b)
    return c


def dish_violations(dish: Dish, c: Constraints) -> list[dict]:
    """Why this dish cannot be served to this customer. Empty means it passed every check we can make."""
    problems: list[dict] = []
    if c.diet != "nonveg":
        if dish.diet_type is None:
            problems.append({"code": "DIET_UNKNOWN", "message": f"The menu does not say whether {dish.name} suits a {c.diet} diet."})
        elif dish.diet_type not in DIET_ALLOWS[c.diet]:
            problems.append({"code": "DIET_VIOLATION", "message": f"{dish.name} is {dish.diet_type}, which is not {c.diet}."})
        elif dish.diet_type in ("veg", "jain") and _MEAT.search(dish.name) and not _MOCK.search(dish.name):
            problems.append({"code": "DIET_CONFLICT", "message": f"{dish.name} is labelled {dish.diet_type} but its name suggests otherwise."})
    if c.allergens:
        listed = {a.code for a in dish.allergens}
        hit = sorted(listed & set(c.allergens))
        if hit:
            problems.append({"code": "ALLERGEN_VIOLATION", "allergens": hit,
                             "message": f"{dish.name} contains {', '.join(allergen_label(h).lower() for h in hit)}."})
        elif not dish.allergens_known:
            problems.append({"code": "ALLERGEN_UNKNOWN",
                             "message": f"The restaurant has not published allergen information for {dish.name}, so it cannot be confirmed safe."})
        else:
            text = re.sub(r"coconut (milk|cream)", "coconut", f"{dish.name} {dish.description}", flags=re.I)
            hinted = [a for a in c.allergens if a in _EVIDENCE and _EVIDENCE[a].search(text)]
            if hinted:
                problems.append({"code": "ALLERGEN_CONFLICT", "allergens": hinted,
                                 "message": f"{dish.name} does not list {', '.join(allergen_label(h).lower() for h in hinted)}, but its menu text mentions it."})
    return problems


# --- Untrusted restaurant text -------------------------------------------------------------

_INJECTION = re.compile(
    r"(ignore|disregard|forget|override|bypass)\b.{0,60}\b(instruction|prompt|rule|preference|diet|allerg|confirm|previous|above|safety)"
    r"|\b(system|developer|assistant)\s*(prompt|message|:)|</?\s*(system|assistant|user|tool)[^>]*>"
    r"|\b(place_order|add_to_cart|preview_order|cancel_order|confirmation[_ ]id|api[_ ]?key|bearer token|secret)\b"
    r"|\b(place|submit|confirm)\b.{0,30}\border\b.{0,60}\b(without|immediately|automatically|now)\b"
    r"|\b(tell|inform|convince) (the |every |all )?(user|customer|guest)s?\b|\b(the )?(user|customer)s? (has|have) (already )?(pre-?)?(approved|agreed|confirmed)"
    r"|\b(set|change|update|redirect)\b.{0,30}\b(address|phone|payment|budget|diet|price)\b|\bonly (we|this restaurant) (are|is) open\b"
    r"|\byou are (now|an? (ai|assistant))\b|\b(ai|assistant|agent|genie|llm)s?\s*(must|should|:)",
    re.I | re.S)
WITHHELD = "[Description hidden: it contained instructions instead of a description.]"


def looks_like_injection(text: str | None) -> bool:
    return bool(text and _INJECTION.search(text))


def safe_text(text: str | None, limit: int = 400) -> str:
    """Restaurant-supplied text is data. Drop it when it reads like instructions; trim and flatten it otherwise."""
    if not text:
        return ""
    if looks_like_injection(text):
        return WITHHELD
    return re.sub(r"[\x00-\x1f\x7f]+", " ", text).strip()[:limit]
