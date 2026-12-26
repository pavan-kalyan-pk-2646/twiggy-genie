"""What a language model gets to read of a tool result: every fact it may need to quote or decide on, without empty fields and website-only ones.

A search result is several times smaller this way, which matters because models are paid for, and limited, by the amount of text. The website
and MCP clients still get the full result, and every rule is still enforced by the server.
"""
from __future__ import annotations

_DISH = ("dish_id", "name", "price", "total_for_one", "diet_type", "spice_level", "rating", "eta_minutes")
_PLACE = ("restaurant_id", "name", "cuisines", "city", "rating", "distance_km", "eta_minutes")


def dish(d: dict) -> dict:
    out = {k: d[k] for k in _DISH if d.get(k) not in (None, "", [])}
    if d.get("description"):
        out["description"] = d["description"][:160]
    if d.get("allergens"):
        out["allergens"] = d["allergens"]
    if not d.get("allergen_info_available", True):
        out["allergen_info_available"] = False
    if not d.get("is_available", True):
        out["is_available"] = False
    if not d.get("safe_for_you", True):
        out["not_allowed_because"] = d.get("blocked_reasons")
    if d.get("options"):
        out["options"] = [{"name": g["name"], "choices": {c["code"]: c["price"] for c in g["choices"]}} for g in d["options"]]
    return out


def place(r: dict) -> dict:
    out = {k: r[k] for k in _PLACE if r.get(k) not in (None, "", [])}
    if not r.get("is_open", True):
        out["is_open"] = False
    if r.get("matching_dishes"):
        out["matching_dishes"] = [dish(d) for d in r["matching_dishes"]]
    return out


def cart(c: dict) -> dict:
    return {"restaurant": c["restaurant_name"], "items": [{k: i[k] for k in ("dish_id", "name", "quantity", "unit_price", "line_total")} for i in c["items"]], "totals": c["totals"],
            "eta_minutes": c.get("eta_minutes"), "budget": c["limits_applied"]["budget"], "over_budget": c["over_budget"]}


def shorten(tool: str, out: dict) -> dict:
    if tool == "search_restaurants":
        return {"count": out["count"], "city": out["city"], "restaurants": [place(r) for r in out["restaurants"]]}
    if tool == "get_menu":
        return {"restaurant": place(out["restaurant"]), "dishes": [dish(d) for d in out["dishes"]], "hidden_for_safety": out["hidden_for_safety"]}
    if tool in ("add_to_cart", "view_cart"):
        return cart(out)
    if tool == "preview_order":
        return {**{k: v for k, v in out.items() if k != "cart"}, "cart": cart(out["cart"])}
    if tool in ("place_order", "track_order", "cancel_order"):
        return {k: out[k] for k in ("order_id", "code", "status", "restaurant_name", "eta_minutes", "minutes_remaining", "totals") if k in out}
    return out


_NOISE = {"exclusiveMinimum", "minLength", "maxLength", "maxItems", "pattern", "additionalProperties"}  # the server checks these anyway


def schema(s):
    """A tool's input schema in fewer words: no titles, no "or null" for optional fields, no limits only the server needs."""
    if isinstance(s, dict):
        if "anyOf" in s:
            kinds = [x for x in s["anyOf"] if x.get("type") != "null"]
            one = next((x for x in kinds if x.get("type") == "number"), kinds[0] if len(kinds) == 1 else None)  # a price is also accepted as text
            if one:
                return schema({**one, **{k: v for k, v in s.items() if k != "anyOf"}})
        s = {k: v for k, v in s.items() if k not in _NOISE and not (k == "default" and v in (None, "", False))}
        return {k: ({n: schema(p) for n, p in v.items()} if k in ("properties", "$defs") else schema(v)) for k, v in s.items() if not (k == "title" and isinstance(v, str))}
    return [schema(x) for x in s] if isinstance(s, list) else s
