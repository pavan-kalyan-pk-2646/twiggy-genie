"""Genie Food Intelligence: a meal for several people with different rules, within one budget.

Pure functions over menu data that the tools returned. There is no guessing here: a dish with unknown diet or allergen information is left
out, and every total uses the same fee rules as the cart.
"""
from __future__ import annotations

import re
from decimal import Decimal

from .cart import price
from .guardrails import DIET_ALLOWS

MAX_PEOPLE = 12
NOT_A_MEAL, LIGHT = {"dessert", "desserts", "beverage", "beverages"}, {"soup", "bread", "starter"}
DIET_WORD = {"veg": "vegetarian", "jain": "Jain", "eggetarian": "eggetarian", "nonveg": "eats everything"}


def base_name(name: str) -> str:
    return re.sub(r"\s*\([^)]*\)", "", name).strip()


def bill(picks: list[dict], km: float):
    return price([(Decimal(str(d["price"])), 1) for d in picks], km)


def _taste(d: dict, spice: str | None) -> float:
    v = float(d["rating"] or 3.5) - (3 if d["category"].lower() in NOT_A_MEAL else 1.2 if d["category"].lower() in LIGHT else 0)
    level = d["spice_level"]
    if spice == "spicy":
        v += {3: 1.2, 2: 0.6}.get(level, -0.6)
    elif spice == "mild":
        v += 0.6 if level is not None and level <= 1 else -0.8
    return v


def _score(picks: list[dict], spice: str | None) -> float:
    repeats = len(picks) - len({base_name(d["name"]) for d in picks})
    return sum(_taste(d, spice) for d in picks) - 0.7 * repeats


def compose(restaurant: dict, dishes: list[dict], members: list[dict], budget: float | None, spice: str | None) -> dict:
    """One dish per person from one kitchen. Returns the best combination, or why there is none and the cheapest total that would work."""
    km, eaters = restaurant["distance_km"], []
    for m in members:
        allowed = DIET_ALLOWS[m["diet"]]
        eaters.append([d for d in dishes if d["is_available"] and d["safe_for_you"] and (m["diet"] == "nonveg" or d["diet_type"] in allowed)])
    empty = next((m for m, e in zip(members, eaters) if not e), None)
    if empty is not None:
        return {"ok": False, "reason": f"nothing for {empty['label']}", "cheapest": None}
    picks = [min(e, key=lambda d: d["price"]) for e in eaters]
    cheapest = float(bill(picks, km).total)
    if budget is not None and cheapest > budget:
        return {"ok": False, "reason": "over budget", "cheapest": cheapest}
    best = _score(picks, spice)
    while True:  # swap one plate at a time for the biggest gain that still fits; stops when nothing improves
        step = None
        for n, options in enumerate(eaters):
            for d in options:
                trial = [*picks[:n], d, *picks[n + 1:]]
                v = _score(trial, spice)
                if v > best + 1e-9 and (step is None or v > step[0]) and (budget is None or float(bill(trial, km).total) <= budget):
                    step = (v, trial)
        if step is None:
            break
        best, picks = step
    t = bill(picks, km)
    return {"ok": True, "score": best / len(picks), "picks": picks, "totals": {k: float(v) for k, v in vars(t).items()}, "cheapest": cheapest}


def bundle(restaurant: dict, wanted: list[tuple[list[dict], int]], budget: float | None) -> dict:
    """One dish for each thing asked for ("a burger, fries and a cold coffee"), from one kitchen, within the budget when that is possible."""
    km = restaurant["distance_km"]
    total = lambda picks: float(price([(Decimal(str(d["price"])), n) for d, (_, n) in zip(picks, wanted)], km).total)  # noqa: E731
    worth = lambda d: float(d["rating"] or 3.9) - d["price"] / 150  # noqa: E731
    picks = [min(c, key=lambda d: d["price"]) for c, _ in wanted]
    cheapest = total(picks)
    if budget is not None and cheapest > budget:
        return {"ok": False, "cheapest": cheapest}
    for n, (options, _) in enumerate(wanted):
        for d in sorted(options, key=worth, reverse=True):
            trial = [*picks[:n], d, *picks[n + 1:]]
            if budget is None or total(trial) <= budget:
                picks = trial
                break
    t = price([(Decimal(str(d["price"])), n) for d, (_, n) in zip(picks, wanted)], km)
    return {"ok": True, "picks": picks, "totals": {k: float(v) for k, v in vars(t).items()}, "cheapest": cheapest, "score": sum(worth(d) for d in picks) / len(picks) - float(t.total) / 400}


def items_of(picks: list[dict]) -> list[dict]:
    """The same dish for two people is one cart line."""
    out: dict[str, dict] = {}
    for d in picks:
        out.setdefault(d["dish_id"], {"dish_id": d["dish_id"], "name": d["name"], "price": d["price"], "quantity": 0})["quantity"] += 1
    return list(out.values())


def why(d: dict, m: dict, avoid: list[str], spice: str | None) -> str:
    bits = []
    if m["diet"] != "nonveg":
        bits.append({"jain": "Jain-friendly", "veg": "vegetarian", "egg": "contains egg, no meat"}.get(d["diet_type"], ""))
    if avoid:
        bits.append("no listed " + " or ".join(a.replace("_", " ") for a in avoid))
    if spice == "spicy" and (d["spice_level"] or 0) >= 2:
        bits.append("hot" if d["spice_level"] == 3 else "medium spicy")
    elif spice == "spicy":
        bits.append("mild, because nothing hotter fitted")
    if d["rating"]:
        bits.append(f"rated {d['rating']:.1f}")
    return ", ".join(b for b in bits if b)
