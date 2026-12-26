"""Several dishes in one message: "Add 2 chicken biryani, 1 paneer butter masala and 3 Coke".

Every dish named is accounted for: added and read back from the cart, or listed with the reason it was not. Nothing is replaced, guessed or
dropped quietly. One order comes from one restaurant, so the kitchen that has the most of the list is used, or the one already in the cart.
"""
from __future__ import annotations

import re
from collections.abc import Generator

from ..services import food
from . import nlu
from .providers.base import Phase, ToolCall

Plan = Generator[ToolCall, dict, str]
KITCHENS = 3  # menus read when no cart decides the restaurant
COLA = {"coke", "cola", "pepsi", "sprite", "fanta", "thums", "limca"}


def rs(v: float) -> str:
    return f"₹{v:,.2f}".removesuffix(".00")


def plain(name: str) -> str:
    return re.sub(r"\s*\([^)]*\)", "", name).strip()


def named(dishes: list[dict], words: str) -> list[dict]:
    """Dishes whose name has every word asked for, whatever the spelling. Whole words, so "cola" is not found inside "chocolate"."""
    want = food.read(words, {plain(d["name"]) for d in dishes})
    return [d for d in dishes if food.fit(want, d["name"], diet=d.get("diet_type")) >= food.NAME and (d["category"] != "Combo Meal" or "combo" in words)]


def choose(dishes: list[dict], words: str) -> tuple[dict | None, list[str]]:
    """The dish meant by `words`, and other names it could have been.

    (dish, []) when it is clear. (dish, others) when all are the same sort of thing, such as six burgers: one is taken and the rest are named.
    (None, names) when they are different things, such as "paneer": the customer has to say.
    """
    hits = named(dishes, words)
    names = list(dict.fromkeys(plain(d["name"]) for d in hits))
    if not names:
        return None, []
    want = food.read(words, names)
    exact = [n for n in names if food.fit(want, n) == food.EXACT]
    heads = {food.words(n)[-1] for n in names}
    if not exact and len(names) > 1 and heads != {want[-1]}:
        return None, names
    # First the dish: the shortest name, then the best rated. Then its size: plain, regular, or the cheapest.
    name = min(exact or names, key=lambda n: (len(food.words(n)), -max(d["rating"] or 0 for d in hits if plain(d["name"]) == n), min(d["price"] for d in hits if plain(d["name"]) == n)))
    size = lambda d: 0 if d["name"] == name else 1 if "(regular)" in d["name"].lower() else 2  # noqa: E731
    best = min((d for d in hits if plain(d["name"]) == name), key=lambda d: (size(d), d["price"]))
    return best, [n for n in names if n != plain(best["name"])] if not exact else []


class ManyItems:
    """Mixed into the planner's Turn, which supplies call(), show(), bullet(), cart, ctx and city."""

    def add_many(self, items: list[nlu.Item]) -> Plan:
        before = {i["dish_id"]: i["quantity"] for i in self.cart["items"]}
        clear, vague = [i for i in items if not i.kind], [i for i in items if i.kind]
        yield Phase("split_request", ", ".join(f"{i.quantity} × {i.words}" for i in items))
        self.ctx["checking"] = True  # these menus are for us, not for a card
        elsewhere: dict[str, str] = {}
        if before:
            place = {"restaurant_id": self.cart["restaurant_id"], "name": self.cart["restaurant_name"]}
            menu = yield from self._menu(place["restaurant_id"])
        else:
            place, menu, elsewhere = yield from self._kitchen(clear)
        if menu is None:
            self.ctx["checking"] = False
            missing = "\n".join(f"- {i.quantity} × {i.label or i.words}: no open restaurant in {self.ctx['city'] or self.city} has it for you" for i in clear)
            extra = f"\nTell me a dish first and I'll look for the {vague[0].words} at the same restaurant." if vague and clear else ""
            return f"I couldn't add anything.\n{missing}{extra}" if clear else self._start_with(vague[0])

        safe = [d for d in menu if d["safe_for_you"] and d["is_available"]]
        wanted: dict[str, list] = {}  # dish id -> [dish, quantity]; two phrases for one dish become one line
        left, notes, asks = [], [], []
        for i in clear:
            dish, others = choose(safe, i.words)
            if dish:
                wanted.setdefault(dish["dish_id"], [dish, 0])[1] += i.quantity
                sizes = {re.search(r"\(([^)]*)\)$", d["name"]).group(1): d["price"] for d in sorted(safe, key=lambda d: -d["price"]) if plain(d["name"]) == plain(dish["name"]) and d["name"].endswith(")") and d["name"] != dish["name"]}
                if sizes and not re.search(r"\b(large|regular|small|combo|special|medium)\b", i.label):
                    notes.append(f"{dish['name']} is {rs(dish['price'])}. It also comes as {', '.join(f'{k} ({rs(v)})' for k, v in sizes.items())}.")
                if others:
                    notes.append(f"For “{i.words}” I took {plain(dish['name'])}. They also have {', '.join(others[:4])}.")
            elif others:
                asks.append({"words": i.words, "quantity": i.quantity, "ids": [d["dish_id"] for d in named(safe, i.words)]})
            else:
                left.append((i, (yield from self._why_not(i, menu, place, elsewhere))))
        for i in vague:
            have = [d for d in safe if re.search(i.kind, d["category"], re.I)]
            if have:
                asks.append({"words": i.words, "quantity": i.quantity, "ids": [d["dish_id"] for d in have]})
            else:
                left.append((i, f"you didn't say which, and {place['name']} has none on its menu"))

        added = []
        for dish, n in wanted.values():
            r = yield from self.call("add_to_cart", dish_id=dish["dish_id"], quantity=n)
            if r["ok"]:
                added.append((dish, n))
            else:
                left.append((nlu.Item(dish["name"], n, dish["name"]), r["error"]["message"].rstrip(".")))
        self.ctx["checking"] = False
        self.ctx["options"] = [self._option(d, place) for d in safe][:60]
        said = []
        if added or before:
            seen = yield from self.call("view_cart")
            if not seen["ok"]:
                return f"I couldn't read your cart back, so I can't confirm what was added. {seen['error']['message']}"
            cart = seen["result"]
            now = {i["dish_id"]: i["quantity"] for i in cart["items"]}
            good = [(d, n) for d, n in added if now.get(d["dish_id"], 0) == before.get(d["dish_id"], 0) + n]
            left += [(nlu.Item(d["name"], n, d["name"]), "the cart doesn't show it") for d, n in added if (d, n) not in good]
            if good:
                said.append(f"Added from **{place['name']}**: {', '.join(f'{n} × {d['name']}' for d, n in good)}.")
            else:
                said.append("Nothing new was added. Your cart is as it was.")
        else:
            cart = None
            said.append("I haven't added anything yet.")
        if left:
            said.append("**Not added:**\n" + "\n".join(f"- {i.quantity} × {i.label or i.words}: {why}" for i, why in left))
        said += dict.fromkeys(notes)
        if cart and cart["items"]:
            said.append(self.receipt(cart))
        self.ctx["asks"] = asks
        if asks:
            said.append(self.ask_next())
        elif cart and cart["items"]:
            said.append("Say “place my order” to see the final bill.")
        return "\n\n".join(said)

    def _start_with(self, i: nlu.Item) -> str:
        return f"Which {i.words} would you like? Name one, or tell me what else you're having, and I'll look at one restaurant for both."

    def _menu(self, rid: str) -> Generator[ToolCall, dict, list | None]:
        m = yield from self.call("get_menu", restaurant_id=rid, include_unsafe=True)  # so a dish that breaks a rule can be named with its reason
        return m["result"]["dishes"] if m["ok"] else None

    def _kitchen(self, items: list[nlu.Item]) -> Generator[ToolCall, dict, tuple]:
        """The open restaurant that has the most of the list. Every dish is searched for, not only the first."""
        sells, places = [], {}
        for i in items:
            r = yield from self.call("search_restaurants", query=i.words, city=self.ctx["city"], limit=20)
            found = [x for x in r["result"]["restaurants"] if named(x["matching_dishes"], i.words)] if r["ok"] else []
            places |= {x["restaurant_id"]: x for x in found}
            sells.append({x["restaurant_id"] for x in found})
        elsewhere = {i.words: next(iter(x["name"] for x in places.values() if x["restaurant_id"] in s), "") for i, s in zip(items, sells)}
        order = sorted(places, key=lambda p: (-sum(p in s for s in sells), next(n for n, s in enumerate(sells) if p in s), -(places[p]["rating"] or 0)))
        best = None
        for rid in order[:KITCHENS]:
            menu = yield from self._menu(rid)
            if menu is None:
                continue
            safe = [d for d in menu if d["safe_for_you"] and d["is_available"]]
            score = sum(bool(named(safe, i.words)) for i in items)
            if best is None or score > best[0]:
                best = (score, places[rid], menu)
            if score == len(items):
                break
        return (best[1], best[2], elsewhere) if best else (None, None, elsewhere)

    def _why_not(self, i: nlu.Item, menu: list[dict], place: dict, elsewhere: dict) -> Generator[ToolCall, dict, str]:
        there = named(menu, i.words)
        if blocked := next((d for d in there if not d["safe_for_you"]), None):
            return " ".join(blocked["blocked_reasons"]).rstrip(".")
        if there:
            return f"sold out at {place['name']}"
        if i.words not in elsewhere:
            r = yield from self.call("search_restaurants", query=i.words, city=self.ctx["city"], limit=20)
            elsewhere[i.words] = next((x["name"] for x in r["result"]["restaurants"] if named(x["matching_dishes"], i.words)), "") if r["ok"] else ""
        if other := elsewhere[i.words]:
            return f"{place['name']} doesn't sell it. {other} does, but one order comes from one restaurant, so it needs its own order"
        drinks = [plain(d["name"]) for d in menu if d["safe_for_you"] and d["is_available"] and "beverage" in d["category"].lower()]
        instead = f". {place['name']} has these drinks: {', '.join(dict.fromkeys(drinks[:4]))}" if drinks and set(food.words(i.words)) & COLA else ""
        return f"no open restaurant in {self.ctx['city'] or self.city} has it for you{instead}"

    @staticmethod
    def _option(d: dict, place: dict) -> dict:
        return {"dish_id": d["dish_id"], "name": d["name"], "price": d["price"], "total": d["total_for_one"], "spice": d["spice_level"], "eta": d["eta_minutes"], "category": d["category"], "diet_type": d["diet_type"],
                "rating": d["rating"], "restaurant_id": place["restaurant_id"], "restaurant": place["name"], "cuisines": place.get("cuisines", [])}

    def ask_next(self) -> str:
        """One question at a time, with real choices. The quantity already given is remembered for the answer."""
        while self.ctx.get("asks"):
            a = self.ctx["asks"].pop(0)
            options, seen = [], set()
            for o in sorted((o for o in self.ctx["options"] if o["dish_id"] in a["ids"]), key=lambda o: (-(o["rating"] or 0), o["price"])):
                if plain(o["name"]) not in seen:
                    seen.add(plain(o["name"]))
                    options.append(o)
            if options:
                shown = self.show(options, 5)
                self.ctx["want_qty"], self.ctx["asking"] = a["quantity"], True
                return f"Which {a['words']} would you like ({a['quantity']})?\n{self.bullet(shown)}"
        return ""

    @staticmethod
    def receipt(c: dict) -> str:
        t = c["totals"]
        lines = [f"- {i['name']}: {i['quantity']} × {rs(i['unit_price'])} = {rs(i['line_total'])}" for i in c["items"]]
        over = f"\nThat is over your {rs(c['limits_applied']['budget'])} budget, so the bill will ask you to approve it." if c["over_budget"] else ""
        return (f"**Your cart** ({c['restaurant_name']})\n" + "\n".join(lines) + f"\nSubtotal {rs(t['subtotal'])}, packaging {rs(t['packaging_fee'])}, delivery {rs(t['delivery_fee'])}, tax {rs(t['tax'])}\n**To pay: {rs(t['total'])}**{over}")
