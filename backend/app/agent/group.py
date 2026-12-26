"""Genie Food Intelligence in conversation. Handles turns about feeding a group, using the same guarded tools as everything else."""
from __future__ import annotations

import math
import re

from ..services import group_plan as gp
from . import nlu
from .providers.base import Phase
from .providers.offline import OfflinePlanner, Plan, Turn, rs

ADD = re.compile(r"\b(add|cart|take (it|that|this|them)|get (it|that|this|them)|go with|i'?ll take|we'?ll take|order (it|that|this|them)|book)\b")
OTHER = re.compile(r"\b(another|different|other|else|swap|change|alternative)\b")


def wants_group(text: str, ctx: dict) -> bool:
    """Is this turn about a group meal: a new request, or a reply to the plan just shown?"""
    if nlu.read_group(text):
        return True
    if not ctx.get("group") and not ctx.get("plan"):
        return False
    t, said = text.lower(), nlu.read_limits(text)
    if nlu.food_words(text) and not ctx.get("group_ask"):
        return False
    if ctx.get("plan_offer") and nlu.is_approval(text):
        return True
    if ctx.get("group_ask"):
        return bool(nlu.quantity_in(text) or re.search(r"\d", t))
    return bool(ctx.get("plan") and (nlu.is_approval(text) or ADD.search(t)) and not ctx.get("pending")) or bool(OTHER.search(t)) or bool(said.budget or said.spice)


class GroupPlanner(OfflinePlanner):
    name, model = "food-intelligence", "group-planner"

    def _turn(self, state) -> Plan:
        return GroupTurn(state).run()


class GroupTurn(Turn):
    def run(self) -> Plan:
        ctx = self.ctx
        new = nlu.read_group(self.text)
        offer, ctx["plan_offer"] = ctx.get("plan_offer"), None
        if offer and not new and nlu.is_approval(self.text):
            ctx["limits"]["budget"] = self.limits["budget"] = offer
            ctx["plan_seen"] = []
            return (yield from self.plan())
        if ctx.get("group_ask") and not new:
            n = self.qty or int((re.search(r"\d+", self.t) or [0])[0])
            ctx["group"]["size"], ctx["group_ask"] = max(2, min(n, gp.MAX_PEOPLE)), False
            return (yield from self.plan())
        if new:
            ctx["group"], ctx["plan"], ctx["plan_seen"], ctx["group_ask"] = new, None, [], False
            if not new["size"]:
                ctx["group_ask"] = True
                return "Happy to plan that. How many people are eating?"
            return (yield from self.plan())
        if not ctx["group"]:  # the plan on screen is a set of items, not a group meal
            if OTHER.search(self.t) or self.said.budget:
                return (yield from self.bundle([tuple(p) for p in ctx["bundle"]], add=False, skip=ctx["plan_seen"] if OTHER.search(self.t) else []))
            return (yield from self.add_plan())
        if self.said.budget or self.said.spice:
            ctx["group"]["spice"] = self.said.spice or ctx["group"]["spice"]
            ctx["plan_seen"] = []
            return (yield from self.plan())
        if OTHER.search(self.t):
            return (yield from self.plan())
        return (yield from self.add_plan())

    def members(self) -> list[dict]:
        g = self.ctx["group"]
        people = [dict(m) for m in g["members"]][: g["size"]]
        people += [{"diet": "nonveg", "allergens": [], "stated": False} for _ in range(g["size"] - len(people))]
        profile = self.limits["diet"]  # the account's own rule is enforced on the whole cart
        for n, m in enumerate(people, 1):
            m["label"] = f"Person {n}"
            if profile != "nonveg":
                m["diet"] = nlu.stricter_diet(m["diet"], profile)
        return people

    def plan(self) -> Plan:
        ctx, g = self.ctx, self.ctx["group"]
        people, budget, spice, avoid = self.members(), self.budget, g["spice"], self.limits["allergens"]
        # On a budget, look at the cheapest kitchens first. Each plan's real total, fees included, is worked out below.
        args = dict(query=nlu.food_words(self.text) if nlu.read_group(self.text) is None else "", spice=spice if spice != "medium" else None, limit=20, sort="price" if budget else "rating")
        found = {}
        for a in (args, {**args, "query": "", "spice": None}):
            r = yield from self.call("search_restaurants", **a)
            if not r["ok"]:
                return r["error"]["message"]
            found |= {x["restaurant_id"]: x for x in r["result"]["restaurants"] if x["restaurant_id"] not in found}
            if len(found) >= 6:
                break
        fresh = [x for x in found.values() if x["restaurant_id"] not in ctx["plan_seen"]]
        if not fresh:
            ctx["plan"] = None
            if found:
                return "Those were all the kitchens that fit. Change the budget or the spice and I'll look again."
            return f"No open restaurant in {self.city} has dishes that fit those rules. Could one of them change?"
        best, tried, cheapest = None, 0, None
        for x in fresh[:6]:
            m = yield from self.call("get_menu", restaurant_id=x["restaurant_id"])
            if not m["ok"]:
                continue
            tried += 1
            res = m["result"]
            c = gp.compose(res["restaurant"], res["dishes"], people, budget, spice)
            if c["cheapest"] and (cheapest is None or c["cheapest"] < cheapest[0]):
                cheapest = (c["cheapest"], res["restaurant"]["name"])
            if c["ok"] and (best is None or c["score"] > best[0]["score"]):
                best = (c, res)
        if best is None:
            ctx["plan"] = None
            head = f"I checked {tried} kitchens and couldn't feed all {len(people)} of you within those rules"
            if cheapest and budget:
                ctx["plan_offer"] = math.ceil(cheapest[0] / 10) * 10
                return f"{head} for {rs(budget)}. The lowest total I found is {rs(cheapest[0])} at {cheapest[1]}, fees included. Shall I plan with a {rs(ctx['plan_offer'])} budget instead?"
            return f"{head}. Could one of the rules change?"
        c, res = best
        yield Phase("compare_options", f"combinations from {tried} {'kitchen' if tried == 1 else 'kitchens'}")
        rest = res["restaurant"]
        ctx["plan_seen"] = (ctx["plan_seen"] + [rest["restaurant_id"]])[-20:]
        items = gp.items_of(c["picks"])
        plan = {"restaurant_id": rest["restaurant_id"], "restaurant_name": rest["name"], "eta_minutes": max(d["eta_minutes"] for d in c["picks"]),
                "people": [{"label": m["label"], "diet": m["diet"], "stated": m["stated"], "allergens": m["allergens"], "dish_id": d["dish_id"], "dish": d["name"], "price": d["price"],
                            "diet_type": d["diet_type"], "spice_level": d["spice_level"], "why": gp.why(d, m, avoid, spice)} for m, d in zip(people, c["picks"])],
                "items": items, "totals": c["totals"], "budget": budget, "left": round(budget - c["totals"]["total"], 2) if budget else None,
                "avoided": avoid, "left_out": res["hidden_for_safety"], "kitchens_checked": tried, "notes": self.notes(people, avoid, res)}
        ctx["plan"], ctx["plan_new"], ctx["pending"] = plan, True, None
        lines = "\n".join(f"{p['label']}: **{p['dish']}**, {rs(p['price'])} ({p['why']})" for p in plan["people"])
        money = f"{rs(c['totals']['total'])} in total with fees" + (f", {rs(plan['left'])} under your {rs(budget)}" if budget else "")
        return f"Here is a meal for {len(people)} from **{rest['name']}**, {money}.\n{lines}\n" + " ".join(plan["notes"]) + "\nShall I add this to your cart?"

    def notes(self, people, avoid, menu) -> list[str]:
        out = []
        if avoid:
            names = " and ".join(a.replace("_", " ") for a in avoid)
            out.append(f"I kept {names} out of every dish, because shared food travels between plates.")
        if menu["hidden_for_safety"]:
            n = menu["hidden_for_safety"]
            out.append(f"{n} {'dish' if n == 1 else 'dishes'} on this menu {'was' if n == 1 else 'were'} left out for your rules, or because the menu doesn't say enough.")
        blank = sum(not m["stated"] for m in people)
        if blank:
            out.append(f"You didn't mention any limits for {'one person' if blank == 1 else f'{blank} people'}, so I assumed none.")
        if g := self.ctx["group"]["cannot_check"]:
            out.append(f"Menus here don't say anything about {' or '.join(g)}, so I can't promise that. Please ask the restaurant.")
        return out

    def add_plan(self) -> Plan:
        plan = self.ctx["plan"]
        other = bool(self.cart["items"]) and self.cart["restaurant_id"] != plan["restaurant_id"]
        if other and not self.ctx.get("plan_replace"):
            self.ctx["plan_replace"] = True
            return f"Your cart already has {self.lines()} from {self.cart['restaurant_name']}, and one order comes from one kitchen. Shall I replace it with this meal?"
        self.ctx["plan_replace"] = False
        for n, i in enumerate(plan["items"]):
            r = yield from self.call("add_to_cart", dish_id=i["dish_id"], quantity=i["quantity"], mode="set", replace_cart=True if other and n == 0 else None)
            if not r["ok"]:
                return f"I couldn't add {i['name']}. {r['error']['message']}"
        self.ctx["plan"] = None
        return (yield from self.preview("Added."))
