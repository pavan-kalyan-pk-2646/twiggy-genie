"""A rule-based planner that stands in for a language model, so Genie works without an API key.

It is not a language model and the app says so. It reads the message with app.agent.nlu, then plans with the same tools, through the
same guards, as any model would. It has no canned answers: every dish, price and status comes from a tool result.
"""
from __future__ import annotations

import json
import re
import uuid
from collections.abc import Generator, Iterator

from ...services import food
from ...services import group_plan as gp
from ...services.geo import AREAS
from ...services.guardrails import DIET_ALLOWS
from .. import nlu
from ..many import ManyItems, choose
from .base import Event, Phase, TextDelta, ToolCall

MAINS = {"biryani", "dosa and idli", "rice", "salad and bowls", "street food", "curry", "dosa", "rice bowl", "thali", "noodles", "roll", "pizza", "pasta", "tandoor", "seafood", "salad"}
MENUS_CHECKED = 3  # menus read before recommending
SIDES = {"bread", "beverage", "dessert", "soup"}
ORDINAL = {"first": 0, "1st": 0, "pehla": 0, "pehli": 0, "second": 1, "2nd": 1, "doosra": 1, "dusra": 1, "third": 2, "3rd": 2, "teesra": 2, "fourth": 3, "4th": 3, "last": -1}
FEEL = {"crispy", "crunchy", "cheesy", "creamy", "sweet", "sour", "tangy", "smoky", "juicy", "hot", "cold", "rich", "soft"}
DIET_WORD = {"veg": "vegetarian", "jain": "Jain", "eggetarian": "eggetarian"}
Plan = Generator[ToolCall, dict, str]


def rs(v: float) -> str:
    return f"₹{v:.2f}".removesuffix(".00")


class OfflinePlanner:
    name = "offline"
    model = "rule-based-planner"

    def __init__(self) -> None:
        self._plan: Plan | None = None

    def _turn(self, state) -> "Plan":
        return Turn(state).run()

    def complete(self, system, messages, tools, state) -> Iterator[Event]:
        try:
            if self._plan is None:
                self._plan = self._turn(state)
                step = next(self._plan)
            else:
                step = self._plan.send(json.loads(messages[-1]["content"]))
            while isinstance(step, Phase):  # nothing to wait for: report it and carry on
                yield step
                step = self._plan.send(None)
            yield step
        except StopIteration as done:
            for word in re.findall(r"\S+\s*", done.value or ""):
                yield TextDelta(word)


class Turn(ManyItems):
    def __init__(self, state: dict):
        self.ctx, self.text, self.said = state["ctx"], state["text"], state["said"]
        self.t = self.text.lower().replace("’", "'")
        self.approved, self.limits, self.cart = state["approved"], state["limits"], state["cart"]
        self.late_bill, self.review = state["late_bill"], state["review"]
        self.city, self.taste, self.saved = state["city"], state["taste"], state["saved"]
        self.hi = nlu.is_hinglish(self.text)
        self.words = nlu.food_words(self.text)
        self.qty = nlu.quantity_in(self.text)
        # "from Spice House 7" names a place. Keep it whole: "spice" alone would read as a flavour.
        place = re.search(r"\b(?:from|at|menu of|menu for)\s+((?:[A-Z][\w'&]*\s+)+\d+|(?:[A-Z][\w'&]+\s+)+[A-Z][\w'&]+)", self.text)
        self.venue = place.group(1).strip() if place else ""

    # -- helpers --

    def call(self, name: str, **args) -> Generator[ToolCall, dict, dict]:
        res = yield ToolCall(f"plan_{uuid.uuid4().hex[:10]}", name, {k: v for k, v in args.items() if v not in (None, "", [])})
        if res["ok"] and name in ("add_to_cart", "view_cart"):
            self.cart = res["result"]
        return res

    def say(self, en: str, hi: str) -> str:
        return hi if self.hi else en

    def has(self, pattern: str) -> bool:
        return bool(re.search(pattern, self.t))

    @property
    def budget(self) -> float | None:
        return self.limits["budget"]

    def fits(self, o: dict, qty: int) -> bool:
        return self.budget is None or o["total"] + (qty - 1) * (o["price"] * 1.05 + 5) <= self.budget + 0.01

    # -- entry --

    def run(self) -> Plan:
        ctx, items = self.ctx, self.cart["items"]
        if self.approved:
            return (yield from self.place())
        if self.review:
            r = yield from self.call("preview_order")
            if not r["ok"]:
                return f"I can't get your order ready yet. {r['error']['message']}"
            return "Your order is ready. Check the bill on screen, choose how to pay, then confirm. Nothing is ordered until you do."
        if self.late_bill:
            if code := self.late_bill["code"]:
                return f"That bill was already placed, as order **{code}**. I didn't order it again."
            if not items:
                return "That bill is out of date, so I didn't place it. Your cart is empty now."
            return (yield from self.preview("That bill is out of date, so I didn't place it. Here is the current one."))
        offered, ctx["offer"] = ctx.get("offer"), False
        if self.saved and not self.words and not self.has(r"\b(order|find|show|get|want|add|something)\b"):
            return f"Saved to your profile: {', '.join(self.saved)}. I'll use that every time. You can change it under Preferences."
        if ctx["pending"] and nlu.is_refusal(self.text) and not self.words and not self.said.allergens and not self.said.diet:
            ctx["pending"] = None
            return self.say("No problem, nothing was ordered. Your cart is still here if you want to change something.",
                            "Koi baat nahi, order place nahi hua. Aapka cart abhi bhi yahin hai.")
        if items and self.has(r"\bcancel (that|this|them|those)\b(?! order)") and not re.search(r"\btg-", self.t):
            return (yield from self.drop_that())
        if self.has(r"\bcancel\b") and self.has(r"\border|\bit\b|^cancel\W*$"):
            return (yield from self.cancel())
        if self.has(r"^\W*(status|track( it)?|any update)\W*$") or self.has(r"\b(where('?s| is)|track|status|kahan|kab (tak )?aay?ega|how long|when will)\b") and self.has(r"\b(order|food|it|delivery|khana)\b"):
            return (yield from self.track())
        if self.has(r"\b(clear|empty)\b.*\bcart\b|\bstart over\b|\bremove everything\b"):
            for i in list(items):
                yield from self.call("add_to_cart", dish_id=i["dish_id"], quantity=0, mode="set")
            return "Your cart is empty now. What would you like instead?"
        if self.has(r"\b(swap|replace|change|instead of|badal)\b") and items and not self.has(r"\bquantity\b") and not (self.qty and not self.words):
            return (yield from self.swap())
        if items and self.said.spice == "mild" and self.has(r"\bless spicy|kam (teekh|tikh)|not so spicy|too spicy\b") and not self.words:
            return (yield from self.swap())
        if self.has(r"\b(remove|delete|drop|take (it|that|this) (out|off)|hatao|hata do|nikaal)\b") and not self.said.allergens:
            return (yield from self.remove())
        if self.has(r"\b(another|different|other|else|more)\b.{0,20}\b(restaurants?|places?|options?|somewhere)\b|\bsomewhere else\b|\bshow (me )?more\b|\bdoosr[ai]\b"):
            return (yield from self.another())
        if self.has(r"\b(show|view|see|what'?s in|check|dikhao)\b.*\bcart\b|^\W*cart\W*$"):
            r = yield from self.call("view_cart")
            if not r["ok"] or not r["result"]["items"]:
                return "Your cart is empty. Tell me what you feel like eating."
            return f"You have {self.lines()} from {self.cart['restaurant_name']}. The total is {rs(self.cart['totals']['total'])}. Shall I prepare the bill?"
        if self.has(r"\b(repeat (my|the) (last|previous) (order|one)|my usual|the usual|same as last time|last order again|reorder|order again)\b"):
            return (yield from self.usual())
        if self.has(r"\b(add|put|get|order)\b") and (exact := self.from_there()):
            return (yield from self.add_there(exact))
        asking, ctx["asking"] = ctx.get("asking"), False
        if self.has(r"\b(add|put|cart|order|get|bring|send|mangwa\w*)\b") and not self.has(r"\b(find|show|search|suggest|recommend|compare|best)\b"):
            several = nlu.parse_items(self.text)
            # "Order a burger and fries" with nothing in the cart still looks for one kitchen that has it all, and goes on to the bill.
            if len(several) > 1 and (items or self.has(r"\b(add|put|cart)\b") or any(i.kind for i in several)):
                return (yield from self.add_many(several))
        picked = self.selection(offered) or (asking and self.answer())
        if picked and asking:
            return (yield from self.add_answer(picked, self.qty or ctx.get("want_qty") or 1))
        if picked:
            return (yield from self.add(picked, self.qty or ctx.get("want_qty") or 1, replace=True))
        if not items and self.qty and not self.words and not self.has_signal() and self.ctx["options"]:
            shown = self.shown(self.ctx["options"])[:5]
            if len(shown) == 1 or offered:  # "add two", right after one clear suggestion
                return (yield from self.add(shown[0], self.qty))
            ctx["want_qty"] = self.qty  # so "the first one" still means two of it
            return f"{self.qty} of which one?\n{self.bullet(shown)}"
        if not items and nlu.is_approval(self.text) and any(o.get("shown") for o in ctx["options"]):
            return f"Which one shall I add?\n{self.bullet(self.shown(ctx['options'])[:4])}"
        if self.is_checkout() or (nlu.is_approval(self.text) and items):
            if not items:
                return "Your cart is empty, so there is nothing to order yet. What are you craving?"
            return (yield from self.preview("Here is your bill."))
        only_limits = not self.words and not self.has(r"\b(order|get|find|show|suggest|recommend|want|chahiye|mangwa\w*|manga\w*|hungry|something|kuch|deliver\w*|arrives?|food|meal|lunch|dinner|breakfast|snacks?)\b")
        new_rules = bool(self.said.allergens or self.said.diet)
        if items and only_limits and new_rules and not self.said.budget:
            return (yield from self.comply())
        if items and self.is_quantity_change():
            return (yield from self.change_quantity())
        if self.has(r"\bmenu\b|\bwhat (do|does) (they|it) (have|serve)\b"):
            return (yield from self.menu())
        if items and only_limits and self.said.budget:
            return (yield from self.fit_budget())
        if self.has(r"^\W*(hi|hello|hey|namaste|namaskar|good (morning|evening|afternoon))\b") and not self.words and not self.has_signal():
            return self.say("Hello! Tell me a craving, a budget or a delivery time, and I'll find something that fits.",
                            "Namaste! Batao kya khana hai, kitne budget mein aur kitni jaldi chahiye.")
        if self.has(r"\b(thanks|thank you|shukriya|dhanyavaad)\b") and not self.words:
            return "My pleasure. Enjoy your meal!"
        if self.has(r"\b(no|without|bina|minus)\s+(any\s+)?(onions?|garlic|pyaa?z|lehsun)\b") and self.limits["diet"] != "jain":
            return "Menus don't tell me which dishes contain onion or garlic, so I can't promise that. Jain dishes never do: say “I'm Jain” and I'll show only those."
        if self.has(r"\b(help|what can you do|how do you work)\b"):
            return "I can find dishes, build your cart, show the bill, place the order once you say yes, and track it. Try “spicy veg biryani under ₹300 in 30 minutes”."
        if only_limits and new_rules and self.ctx["options"]:  # "make it vegetarian" after a list: the same search, new rules
            return (yield from self.search_again())
        if only_limits and new_rules and not self.said.budget and not self.said.spice and not self.said.max_eta:
            return f"Noted: {self.limit_text()}. I'll keep to that for this chat. What are you in the mood for?"
        beside = re.search(r"\b(drinks?|desserts?|sides?|starters?|something (?:sweet|to drink))\b.*\b(?:with|for) (?:my|the|this|it)\b", self.t)
        if items and beside:
            return (yield from self.goes_with(beside.group(1)))
        meal = (self.has(r"\b(show|find|suggest|list|see)\b") and new_rules) or self.has(r"\b(lunch|dinner|breakfast|meal|snacks?)\b") or (self.has(r"\bfood\b") and new_rules)
        if not self.words and not self.has_signal() and not meal and not self.venue:
            return self.say("Happy to help. What are you in the mood for: something spicy, a biryani, a light dosa? A budget helps too.",
                            "Zaroor! Kya khane ka mann hai: kuch teekha, biryani, ya halka dosa? Budget bhi bata do.")
        return (yield from self.find())

    def has_signal(self) -> bool:
        s = self.said
        return bool(s.budget or s.max_eta or s.spice or s.min_rating or self.has(r"\b(cheap\w*|sasta|quick\w*|fast\w*|top[- ]rated|best)\b"))

    def limit_text(self) -> str:
        bits = [] if self.limits["diet"] == "nonveg" else [f"{self.limits['diet']} only"]
        bits += [f"no {a.replace('_', ' ')}" for a in self.limits["allergens"]]
        return ", ".join(bits) or "no restrictions"

    def lines(self) -> str:
        return ", ".join(f"{i['quantity']} × {i['name']}" for i in self.cart["items"])

    def is_checkout(self) -> bool:
        return self.has(r"\b(check ?out|preview|bill|place (the|my) order|proceed|confirm|order (it|this|that|now)|book it|order kar do)\b") and not self.words

    def is_quantity_change(self) -> bool:
        return not self.said.budget and (self.has(r"\b(make (it|that|them)|quantity|double|do kar ?do|(one|two|three|ek|\d) more|another one|increase|reduce|decrease)\b")
                                         or (self.qty is not None and not self.words and not self.said.max_eta))

    # -- picking --

    def selection(self, offered) -> dict | None:
        opts = self.ctx["options"]
        if not opts:
            return None
        shown = self.shown(opts)
        for w, n in ORDINAL.items():
            if self.has(rf"\b{w}\b(?! (?:order|time))") and not self.has(r"\bfirst (?:show|check)\b") and (n < len(shown)):
                return shown[n]
        m = re.search(r"\b(?:option|number|no\.?|#)\s*(\d)\b", self.t)
        if m and 1 <= int(m.group(1)) <= len(shown):
            return shown[int(m.group(1)) - 1]
        if offered and (nlu.is_approval(self.text) or self.has(r"\b(that one|this one|go with (it|that)|get it|take it)\b")):
            return shown[0]
        if self.words and self.has(r"\b(add|the|get|take|i'?ll have|go with|order|want|wala|wali)\b") and not self.has_signal():
            want = set(self.words.split())
            exact = [o for o in shown + [o for o in opts if o not in shown] if want <= set(re.findall(r"[a-z']+", f"{o['name']} {o['restaurant']}".lower()))]
            if exact and len({o["name"] for o in exact}) == 1 or exact and self.has(r"\bthe\b"):
                return exact[0]
        return None

    def from_there(self) -> dict | None:
        """The listed dish in "Add the Chilli Chicken from Wok and Steam": both names are written out, so nothing has to be guessed."""
        opts = self.ctx["options"]
        if opts and self.has(r"\bcheapest\b") and self.has(r"\b(from|at|in) (there|them|(that|this) (place|restaurant|menu|one)|(the|their) menu)\b"):
            here = [o for o in opts if o["restaurant_id"] == self.shown(opts)[0]["restaurant_id"]]
            return min(here, key=lambda o: o["price"])
        said = [o for o in opts if f"from {o['restaurant'].lower()}" in self.t and food.base(o["name"]).lower() in self.t]
        return max(said, key=lambda o: (o["name"].lower() in self.t, len(o["name"])), default=None)

    def add_there(self, o: dict) -> Plan:
        if self.cart["items"] and self.cart["restaurant_id"] != o["restaurant_id"]:
            self.show([o], 1)
            self.ctx["offer"], self.ctx["want_qty"] = True, self.qty or 1
            return (f"Your cart has {self.lines()} from {self.cart['restaurant_name']}, and one order comes from one restaurant. "
                    f"Shall I start a new cart with **{o['name']}** from {o['restaurant']}? Your current cart will be emptied. Or say no to keep it.")
        return (yield from self.add_answer(o, self.qty or 1))

    def answer(self) -> dict | None:
        """The option named in reply to "Which dessert would you like?"."""
        dish, others = choose(self.shown(self.ctx["options"]), self.words) if self.words else (None, [])
        return dish if dish and not others else None

    def add_answer(self, o: dict, qty: int) -> Plan:
        r = yield from self.call("add_to_cart", dish_id=o["dish_id"], quantity=qty)
        if not r["ok"]:
            return f"I couldn't add {o['name']}. {r['error']['message']}"
        r = yield from self.call("view_cart")
        if not r["ok"]:
            return f"I couldn't read your cart back, so I can't confirm {o['name']} was added. {r['error']['message']}"
        return "\n\n".join(x for x in (f"Added {qty} × **{o['name']}**.", self.receipt(r["result"]), self.ask_next() or "Say “place my order” to see the final bill.") if x)

    @staticmethod
    def shown(opts: list[dict]) -> list[dict]:
        return [o for o in opts if o.get("shown")] or opts

    def rank(self, opts: list[dict], qty: int, named: bool) -> list[dict]:
        def score(n_o):
            n, o = n_o
            cat = o["category"].lower()
            v = (o["rating"] or 3.8) - o["eta"] / 30 - (0.25 * n if named else 0)
            if not named:
                v += 0.9 if cat in MAINS else -1.5 if cat in SIDES else 0
            if self.ctx["spice"] == "spicy":
                v += 0.6 * ((o["spice"] or 0) - 2)
            elif not self.ctx["spice"] and self.taste["spice"] is not None and o["spice"] is not None:
                v -= 0.25 * abs(o["spice"] - self.taste["spice"])
            if not named and set(o.get("cuisines", [])) & set(self.taste["cuisines"]):
                v += 0.4  # a cuisine this customer keeps ordering
            if self.has(r"\b(cheap\w*|sasta|sasti|affordable)\b"):
                v -= o["total"] / 60
            if self.has(r"\b(quick\w*|fast\w*|jaldi|soon)\b"):
                v -= o["eta"] / 15
            return -v
        want = food.read(self.words, {o["name"] for o in opts}) if named and self.words else ()
        # The dish itself before any other, however well rated: "masala dosa" is not a Mysore masala dosa.
        exact = lambda n_o: food.fit(want, n_o[1]["name"]) != food.EXACT if want else False  # noqa: E731
        return [o for _, o in sorted(enumerate(o for o in opts if self.fits(o, qty)), key=lambda p: (exact(p), score(p)))]

    def search_args(self) -> dict:
        c = self.ctx
        return dict(query=self.venue or self.words or "", city=c["city"], max_total=self.budget, max_eta_minutes=c["max_eta"], spice=c["spice"], min_rating=c["min_rating"], limit=8)

    def show(self, opts: list[dict], n: int = 4) -> list[dict]:
        """One dish per restaurant first, then fill up. Marks what the customer can refer to as 'the second one'."""
        first, seen = [], set()
        for o in opts:
            if o["restaurant_id"] not in seen:
                first.append(o)
                seen.add(o["restaurant_id"])
        chosen = (first + [o for o in opts if o not in first])[:n]
        self.ctx["want_qty"] = self.qty  # "ten paneer biryanis", then "the first one": still ten
        for o in self.ctx["options"]:
            o.pop("shown", None)
        for o in chosen:
            o["shown"] = True
        self.ctx["options"] = chosen + [o for o in self.ctx["options"] if o not in chosen]
        self.ctx["seen"] = (self.ctx["seen"] + [o["restaurant_id"] for o in chosen if o["restaurant_id"] not in self.ctx["seen"]])[-20:]
        return chosen

    @staticmethod
    def bullet(opts: list[dict]) -> str:
        return "\n".join(f"{n}. **{o['name']}** from {o['restaurant']}: {rs(o['price'])}, about {o['eta']} min" for n, o in enumerate(opts, 1))

    def find(self) -> Plan:
        qty = self.qty or 1
        # "Order", "add" and "get me" ask for it to go in the cart. "I want" and "find" ask for advice: that is not permission to add anything.
        looking = self.has(r"\b(show|find|suggest|recommend|options|which|what|dikhao)\b")
        ordering = self.has(r"\b(order|get me|get us|bring|send|buy|add|mangwa\w*|manga\w*|make me)\b") and not looking
        wanting = not ordering and not looking and self.has(r"\b(i want|i need|i'?d like|chahiye|kha(na|unga) hai|craving|feel like)\b")
        # "Add butter naan" with a cart open means this restaurant first.
        if self.cart["items"] and self.words and self.has(r"\b(add|also|and|with|aur)\b") and not self.has(r"\b(find|show|search|suggest|recommend|restaurants?)\b"):
            self.ctx["checking"] = True  # looking one dish up is no reason to show the whole menu
            r = yield from self.call("get_menu", restaurant_id=self.cart["restaurant_id"])
            self.ctx["checking"] = False
            if r["ok"]:
                hits = self.match(self.ctx["options"], self.words, strict=True)
                if hits:
                    return (yield from self.add(hits[0], qty))
        if self.has(r"\b(best|compare|top|most suitable|suitable)\b") and self.has(r"\b(add|order|get|put|pick|choose|buy)\b") or self.has(r"\b(find|search|look for|get)\b.*\b(and|then)\s+(then\s+)?(add|order|put)\b"):
            return (yield from self.best(qty))
        if not self.cart["items"] and len(parts := self.parts()) > 1:
            done = yield from self.bundle(parts, add=ordering and not self.has(r"\b(want|like|need|suggest|craving)\b"))
            if done:
                return done
        args = self.search_args()
        r = yield from self.call("search_restaurants", **args)
        if not r["ok"]:
            return r["error"]["message"]
        ranked = self.rank(self.ctx["options"], qty, bool(self.words))
        if not ranked:
            if self.ctx["city"] and self.ctx["city"] not in AREAS:
                return f"We don't have restaurants in {self.ctx['city']} yet. I can look in {', '.join(AREAS)}."
            return (yield from self.relax(args, qty))
        ranked = yield from self.check_menus(ranked)
        if not ranked:
            return (yield from self.relax(args, qty))
        if ordering:
            other = bool(self.cart["items"]) and self.cart["restaurant_id"] != ranked[0]["restaurant_id"]
            if not other:
                return (yield from self.add(ranked[0], qty))
            shown = self.show(ranked, 3)
            self.ctx["offer"] = True
            return (f"Your cart has {self.lines()} from {self.cart['restaurant_name']}, and one order can only come from one restaurant. "
                    f"I found:\n{self.bullet(shown)}\nSay yes to replace your cart with the first, or pick another.")
        if wanting:
            return self.advise(ranked)
        shown = self.show(ranked)
        self.ctx["offer"] = len(shown) == 1
        return self.say("These fit what you asked for", "Yeh options aapke liye sahi rahenge") + f":\n{self.bullet(shown)}" + self.elsewhere() + "\n" + self.say("Which one shall I add?", "Kaunsa add karun?")

    def check_menus(self, ranked: list[dict]) -> Plan:
        """Reads the menus behind the top results, and keeps only dishes that are really on them, available, at the price about to be quoted."""
        if not ranked:
            return []
        options, kitchens, self.ctx["checking"] = self.ctx["options"], list(dict.fromkeys(o["restaurant_id"] for o in ranked))[:MENUS_CHECKED], True
        on_sale: dict[str, float] = {}
        read = set()
        for rid in kitchens:
            m = yield from self.call("get_menu", restaurant_id=rid)
            if m["ok"]:
                read.add(rid)
                on_sale |= {d["dish_id"]: d["price"] for d in m["result"]["dishes"] if d["is_available"]}
        self.ctx["options"], self.ctx["checking"] = options, False
        return [o for o in ranked if o["restaurant_id"] not in read or on_sale.get(o["dish_id"]) == o["price"]]

    def elsewhere(self) -> str:
        c = self.ctx["city"]
        return f"\nYour delivery address is in {self.city}, so change your location to {c} before ordering from there." if c and c != self.city else ""

    def advise(self, ranked: list[dict]) -> str:
        """One pick with the reason, then what else was close. Nothing is added until the customer says so."""
        shown = self.show(ranked, 3)
        top, rest = shown[0], shown[1:]
        self.ctx["offer"] = True
        facts = [f"{rs(top['total'])} with fees", f"rated {top['rating']:.1f}" if top["rating"] else "", {3: "hot", 2: "medium spicy"}.get(top["spice"], "") if self.ctx["spice"] else "", f"about {top['eta']} min"]
        text = self.say(f"I'd go for **{top['name']}** from {top['restaurant']}: ", f"Meri pasand: **{top['name']}**, {top['restaurant']} se: ") + ", ".join(f for f in facts if f) + "."
        if rest:
            text += self.say(" Also good:\n", " Yeh bhi achhe hain:\n") + "\n".join(f"{n}. **{o['name']}** from {o['restaurant']}: {rs(o['price'])}, about {o['eta']} min" for n, o in enumerate(rest, 2))
        if self.cart["items"] and self.cart["restaurant_id"] != top["restaurant_id"]:
            return f"{text}\nYour cart has {self.lines()} from {self.cart['restaurant_name']}. Shall I replace it with the first one?"
        return text + self.elsewhere() + self.say("\nShall I add the first one?", "\nPehla wala add kar dun?")

    def best(self, qty: int) -> Plan:
        """"Find spicy paneer biryani under ₹300 and add the best one": search, read the menus, compare, add, and say why."""
        args = self.search_args()
        r = yield from self.call("search_restaurants", **{**args, "limit": 12})
        if not r["ok"]:
            return r["error"]["message"]
        named = bool(self.words or self.venue)
        ranked = self.rank(self.ctx["options"], qty, named)
        if not ranked:
            return (yield from self.relax(args, qty))
        found, kitchens = {o["dish_id"]: o for o in ranked}, list(dict.fromkeys(o["restaurant_id"] for o in ranked))[:4]
        level = {"spicy": (3, 3), "medium": (1, 2), "mild": (0, 1)}.get(self.ctx["spice"])
        for rid in kitchens:  # a search shows four dishes a kitchen; the full menu may hold a better one
            m = yield from self.call("get_menu", restaurant_id=rid)
            if not m["ok"]:
                continue
            ready = {d["dish_id"] for d in m["result"]["dishes"] if d["is_available"]}
            menu = [o for o in self.ctx["options"] if o["dish_id"] in ready]
            if self.words and not self.venue:
                menu = self.match(menu, self.words, strict=True)
            found |= {o["dish_id"]: o for o in menu if self.fits(o, qty) and (not level or o["spice"] is not None and level[0] <= o["spice"] <= level[1]) and (not args["max_eta_minutes"] or o["eta"] <= args["max_eta_minutes"])}
        pool = [o for o in found.values() if o["restaurant_id"] in kitchens]
        order = sorted(pool, key=lambda o: -((o["rating"] or 3.5) * 2 - o["total"] / 150 - o["eta"] / 40 + (0 if named else 1.2 if o["category"].lower() in MAINS else -1.5 if o["category"].lower() in SIDES else 0)))
        self.ctx["options"] = order[:24]
        top = order[0]
        yield Phase("compare_options", f"{len(pool)} {'dish' if len(pool) == 1 else 'dishes'} in {len(kitchens)} {'kitchen' if len(kitchens) == 1 else 'kitchens'}")
        facts = [f"rated {top['rating']:.1f}" if top["rating"] else "", f"{rs(top['total'])} for one with fees", {3: "hot", 2: "medium spicy"}.get(top["spice"], "") if self.ctx["spice"] else "", f"about {top['eta']} minutes"]
        why = f"I compared {len(pool)} {'match' if len(pool) == 1 else 'matches'} and chose **{top['name']}** from {top['restaurant']}: {', '.join(f for f in facts if f)}."
        rival = next((o for o in order[1:] if (o["name"], o["restaurant_id"]) != (top["name"], top["restaurant_id"])), None)
        if rival:
            why += f" Next was {rival['name']} from {rival['restaurant']}" + (f", rated {rival['rating']:.1f}" if rival["rating"] else "") + f", {rs(rival['total'])}."
        if self.cart["items"] and self.cart["restaurant_id"] != top["restaurant_id"]:
            self.show([top], 1)
            self.ctx["offer"] = True
            return f"{why} Your cart has {self.lines()} from {self.cart['restaurant_name']}, and one order comes from one restaurant. Shall I replace it?"
        return (yield from self.add(top, qty, lead=why))

    def parts(self) -> list[tuple[str, int]]:
        """'one dal makhani and two butter naan' -> [(dal makhani, 1), (butter naan, 2)]. Empty when the words only describe ('crispy and cheesy')."""
        t = re.sub(r"\b(?:a |some )?(?:cold |soft )?drinks?\b|\bsomething to drink\b", "beverage", self.t)
        found = [(nlu.food_words(p), nlu.quantity_in(p) or 1) for p in re.split(r"\s*(?:,|&|\+|\band\b|\bwith\b|\baur\b|\bplus\b)\s*", t)]
        found = [(w, n) for w, n in found if w]
        return [] if any(set(w.split()) <= FEEL for w, _ in found) else found

    def bundle(self, parts: list[tuple[str, int]], add: bool, skip: list[str] = ()) -> Plan:
        """Several things in one order, so one kitchen must have them all. Compares the kitchens that do, by total and rating."""
        ctx, budget, found = self.ctx, self.budget, {}
        ctx["checking"] = True  # these searches and menus are for comparing; the reply names what matters
        for w, _ in parts[:2]:  # the first dish may be sold in many places and the second in few, so look from both sides
            r = yield from self.call("search_restaurants", query=w, limit=20)
            if not r["ok"]:
                ctx["checking"] = False
                return ""
            hits = {x["restaurant_id"]: x for x in r["result"]["restaurants"]}
            found = {k: x for k, x in found.items() if k in hits} or hits if found else hits
        best, cheapest, tried = None, None, 0
        for rid in [k for k in found if k not in skip][:8]:
            m = yield from self.call("get_menu", restaurant_id=rid)
            if not m["ok"]:
                continue
            tried += 1
            menu = [d for d in m["result"]["dishes"] if d["is_available"] and d["safe_for_you"]]
            single = [d for d in menu if d["category"] != "Combo Meal"]
            wanted = [(self.match(single, w, strict=True), n) for w, n in parts]
            if not all(c for c, _ in wanted):
                continue
            c = gp.bundle(m["result"]["restaurant"], wanted, budget)
            if cheapest is None or c["cheapest"] < cheapest[0]:
                cheapest = (c["cheapest"], found[rid]["name"], [(min(hits, key=lambda d: d["price"]), n) for hits, n in wanted])
            if c["ok"] and (best is None or c["score"] > best[0]["score"]):
                meal = next((d for d in sorted(menu, key=lambda d: d["price"]) if d["category"] == "Combo Meal" and all(n == 1 for _, n in parts)
                             and all(all(x.rstrip("s") in f"{d['name']} {d['description']}".lower() for x in w.split()) for w, _ in parts)), None)
                best = (c, m["result"]["restaurant"], meal)
        names = ", ".join(w for w, _ in parts)
        ctx["checking"] = False
        if best is None:
            if cheapest:
                items = "\n".join(f"- {n} × {d['name']}: {rs(d['price'] * n)}" for d, n in cheapest[2])
                return f"{cheapest[1]} has all of that, but the lowest total is {rs(cheapest[0])} with fees and tax, which is over your {rs(budget)}:\n{items}\nTell me what to leave out, or give me a new budget, such as “{names} under ₹{int(-(-cheapest[0] // 50) * 50)}”."
            if skip:
                return "No other open kitchen has all of that together."
            shown = self.show(self.match(ctx["options"], parts[0][0]), 3) if ctx["options"] else []
            head = f"No single open restaurant has all of that ({names}), and one order comes from one restaurant."
            return f"{head} I can start with:\n{self.bullet(shown)}" if shown else head
        c, rest, meal = best
        yield Phase("compare_options", f"{tried} {'kitchen' if tried == 1 else 'kitchens'} for {len(parts)} items, checking the combined total")
        items = [{"dish_id": d["dish_id"], "name": d["name"], "price": d["price"], "quantity": n} for d, (_, n) in zip(c["picks"], parts)]
        ctx["bundle"], ctx["plan_seen"] = [list(p) for p in parts], ([] if not skip else list(skip)) + [rest["restaurant_id"]]
        money = f"{rs(c['totals']['total'])} with fees and tax" + (f", {rs(round(budget - c['totals']['total'], 2))} under your {rs(budget)}" if budget else "")
        tip = ""
        if meal and meal["price"] < c["totals"]["subtotal"]:
            tip = f" {rest['name']} also sells this as the {meal['name']} for {rs(meal['price'])}, which saves {rs(c['totals']['subtotal'] - meal['price'])}."
        listed = ", ".join(f"{i['quantity']} × {i['name']}" for i in items)
        if add:
            for i in items:
                a = yield from self.call("add_to_cart", dish_id=i["dish_id"], quantity=i["quantity"])
                if not a["ok"]:
                    return f"I couldn't add {i['name']}. {a['error']['message']}"
            return (yield from self.preview(f"{rest['name']} has everything: {listed}.{tip}"))
        why = f"it has {'both' if len(parts) == 2 else f'all {len(parts)}'} together" + (" and stays within budget" if budget else "") + (f", and came out best of the {tried} I checked" if tried > 1 else "")
        ctx["plan"], ctx["plan_new"], ctx["pending"] = {
            "restaurant_id": rest["restaurant_id"], "restaurant_name": rest["name"], "eta_minutes": max(d["eta_minutes"] for d in c["picks"]), "people": [],
            "items": [{**i, "diet_type": d["diet_type"], "spice_level": d["spice_level"]} for i, d in zip(items, c["picks"])], "totals": c["totals"], "budget": budget,
            "left": round(budget - c["totals"]["total"], 2) if budget else None, "avoided": self.limits["allergens"], "left_out": 0, "kitchens_checked": tried, "notes": []}, True, None
        return f"**{rest['name']}** works: {listed}. {money}. I chose it because {why}.{tip}\nShall I add this to your cart?"

    def goes_with(self, noun: str) -> Plan:
        """'I want a drink with my biryani', once the biryani is in the cart: only that kitchen can add to this order."""
        kind = "beverage" if "drink" in noun else "dessert" if "dessert" in noun or "sweet" in noun else "starter" if "starter" in noun else "side"
        r = yield from self.call("get_menu", restaurant_id=self.cart["restaurant_id"])
        if not r["ok"]:
            return r["error"]["message"]
        have = self.match([o for o in self.ctx["options"]], kind, strict=True)
        place = self.cart["restaurant_name"]
        if not have:
            return f"{place} has no {kind}s on its menu, and one order comes from one kitchen. I can look for a kitchen that has both, if you tell me the two things you want."
        return f"{place} has these to go with your order:\n{self.bullet(self.show(have, 4))}\nWhich one shall I add?"

    @staticmethod
    def match(opts: list[dict], words: str, strict: bool = False) -> list[dict]:
        """Dishes that answer `words`, best first. Not strict: a dish alike will do when none does."""
        want = food.read(words, {o["name"] for o in opts})
        scored = [(food.fit(want, o["name"], o["category"], o.get("diet_type")), o) for o in opts]
        best = max((n for n, _ in scored), default=0)
        hits = [o for n, o in sorted(scored, key=lambda p: (-p[0], -food.closeness(want, p[1]["name"]))) if n >= (food.NAME if best >= food.NAME else food.KIND)]
        return hits if hits or strict else sorted((o for o in opts if food.likeness(" ".join(want), o["name"], o.get("diet_type"))), key=lambda o: -food.likeness(" ".join(want), o["name"], o.get("diet_type")))

    def relax(self, args: dict, qty: int) -> Plan:
        """Nothing fits. Loosen soft wishes one at a time and say which one; never diet or allergies."""
        steps = [("max_eta_minutes", f"within {args['max_eta_minutes']} minutes"), ("spice", f"that is {args['spice']}"), ("min_rating", "with that rating"),
                 ("max_total", f"under {rs(args['max_total'] or 0)}")]
        dropped = []
        for key, label in steps:
            if not args.get(key):
                continue
            args = {**args, key: None}
            dropped.append(label)
            r = yield from self.call("search_restaurants", **args)
            if r["ok"] and r["result"]["count"]:
                keep, budget = self.ctx["options"], self.limits["budget"]
                if not args["max_total"]:
                    self.limits["budget"] = None
                ranked = self.rank(keep, qty, bool(self.words))
                self.limits["budget"] = budget
                ranked = yield from self.check_menus(ranked)
                if ranked:
                    if key == "max_total":
                        ranked.sort(key=lambda o: o["total"])
                    shown = self.show(ranked, 3)
                    what = f"“{self.venue or self.words}” " if self.venue or self.words else "anything "
                    return f"I couldn't find {what}{' and '.join(dropped)}. The closest matches:\n{self.bullet(shown)}{self.elsewhere()}\nWould one of these work?"
        what = f"“{self.venue or self.words}”" if self.venue or self.words else "that"
        safe = "" if self.limit_text() == "no restrictions" else f" that fits {self.limit_text()}"
        lead = f"I couldn't find {what}{safe} at a restaurant open in {self.ctx['city'] or self.city} right now."
        if self.words and not self.venue:  # say no to the dish, then show what is really alike, or nothing
            alike = yield from self.alike(qty)
            if alike:
                return f"{lead} Nothing was added. The most similar dishes here:\n{self.bullet(self.show(alike, 3))}\nWould you like one of these instead?"
            self.ctx["options"] = []
            return f"{lead} Nothing on the menus here is close to it either. Would you like to try another dish or cuisine?"
        return f"{lead} Try another dish or cuisine?"

    def alike(self, qty: int) -> Generator[ToolCall, dict, list]:
        """Dishes of the same kind or main ingredient as one that isn't sold, most alike first. Unrelated dishes are never offered."""
        asked, found = " ".join(food.read(self.words)), {}
        self.ctx["checking"] = True
        for words in food.look_for(asked):
            r = yield from self.call("search_restaurants", query=words, city=self.ctx["city"], max_total=self.budget, limit=20)
            if r["ok"]:
                found |= {o["dish_id"]: o for o in self.ctx["options"]}
        self.ctx["checking"] = False
        close = food.closest(asked, {(o["name"], o.get("diet_type")) for o in found.values()})
        score = {k: close.get((o["name"], o.get("diet_type")), 0) for k, o in found.items()}
        self.ctx["options"] = [o for k, o in found.items() if score[k]]
        pool = self.rank(self.ctx["options"], qty, True) or self.rank(self.ctx["options"], 1, True)
        pool = sorted(pool, key=lambda o: (-score[o["dish_id"]], -(o["rating"] or 0), o["price"]))
        pool = yield from self.check_menus(pool)
        names, out = set(), []
        for o in pool:  # three different dishes, not one dish in three sizes
            if food.base(o["name"]) not in names:
                names.add(food.base(o["name"]))
                out.append(o)
        return out[:3]

    def usual(self) -> Plan:
        last = self.taste["last_order"]
        if not last:
            return "You haven't ordered with me yet, so there is no usual. What do you feel like today?"
        other = bool(self.cart["items"]) and self.cart["restaurant_id"] != last["restaurant_id"]
        for n, i in enumerate(last["items"]):
            r = yield from self.call("add_to_cart", dish_id=i["dish_id"], quantity=i["quantity"], mode="set", options=i.get("options"), replace_cart=True if other and n == 0 else None)
            if not r["ok"]:
                return f"I couldn't repeat your last order. {r['error']['message']}"
        return (yield from self.preview(f"Your last order again, from {last['restaurant']}."))

    # -- cart --

    def add(self, o: dict, qty: int, replace: bool = False, lead: str = "") -> Plan:
        swap_cart = bool(self.cart["items"]) and self.cart["restaurant_id"] != o["restaurant_id"]
        r = yield from self.call("add_to_cart", dish_id=o["dish_id"], quantity=qty, replace_cart=True if replace and swap_cart else None)
        if not r["ok"]:
            return f"I couldn't add {o['name']}. {r['error']['message']}"
        if self.has(r"\badd\b|\bcart\b") and not lead and not self.has(r"\b(order|checkout|bill)\b"):
            return (yield from self.show_cart(o))  # asked for the cart, not for the bill
        lead = lead or self.say(f"I picked **{o['name']}** from {o['restaurant']}.", f"Maine **{o['name']}** ({o['restaurant']}) cart mein daal diya.")
        return (yield from self.preview(lead))

    def show_cart(self, o: dict) -> Plan:
        """After "add it to my cart": read the cart back from the server and show that, not what we expect it to be."""
        r = yield from self.call("view_cart")
        if not r["ok"]:
            return f"I added {o['name']}, but couldn't read your cart. {r['error']['message']}"
        c = r["result"]
        over = f" That is over your {rs(c['limits_applied']['budget'])} budget." if c["over_budget"] else ""
        return self.say(f"Added **{o['name']}** from {o['restaurant']}. Your cart: {self.lines()}. The total is {rs(c['totals']['total'])} with fees and tax.{over}{self.elsewhere()} Say “place my order” to see the final bill.",
                        f"**{o['name']}** ({o['restaurant']}) cart mein daal diya. Cart: {self.lines()}, total {rs(c['totals']['total'])}.{over} Bill dekhne ke liye “order kar do” boliye.")

    def preview(self, lead: str) -> Plan:
        r = yield from self.call("preview_order")
        if not r["ok"]:
            e = r["error"]
            if e["code"].startswith(("DIET", "ALLERGEN")):
                return f"{lead} {e['message']} I can't order it for you. Say “swap it” or “remove it”."
            return f"{lead} {e['message']}"
        p = r["result"]
        c = p["cart"]
        body = f"{lead} {c['item_count']} item{'s' if c['item_count'] > 1 else ''}, {rs(c['totals']['total'])} in total, about {c['eta_minutes']} minutes."
        want = self.ctx["max_eta"]
        if want and c["eta_minutes"] > want:
            body += f" That is longer than the {want} minutes you asked for."
        if p["needs_budget_approval"]:
            body += f" This is over your {rs(self.cart['limits_applied']['budget'] or self.budget or 0)} budget. Say yes only if you're happy to go over, or ask me for something cheaper."
        if p["needs_high_value_approval"]:
            body += " It is above ₹2,000, so please check the bill carefully. Do you confirm this order?"
        elif not p["needs_budget_approval"]:
            body += self.say(" Shall I place the order?", " Order kar dun?")
        return body

    def target(self) -> dict | None:
        items = self.cart["items"]
        if not items:
            return None
        before = re.split(r"\b(?:for|with|to|se)\b", self.t)[0]
        want = set(nlu.food_words(before).split())
        if want:
            best = max(items, key=lambda i: len(want & set(re.findall(r"[a-z']+", f"{i['name']} {i['category']}".lower()))))
            if want & set(re.findall(r"[a-z']+", f"{best['name']} {best['category']}".lower())):
                return best
            return None
        focus = self.ctx["focus"] or {}
        return next((i for i in items if i["dish_id"] == focus.get("dish_id")), items[-1])

    def change_quantity(self) -> Plan:
        i = self.target() or self.cart["items"][-1]
        more = re.search(r"\b(one|two|three|ek|\d) more\b|\banother one\b", self.t)
        n = i["quantity"] + (nlu.to_int(more.group(1)) if more.group(1) else 1) if more else i["quantity"] * 2 if self.has(r"\bdouble\b") else self.qty
        if not n:
            return f"How many {i['name']} would you like?"
        r = yield from self.call("add_to_cart", dish_id=i["dish_id"], quantity=n, mode="set")
        if not r["ok"]:
            return r["error"]["message"]
        return (yield from self.preview(f"Done, {n} × {i['name']}."))

    def comply(self) -> Plan:
        """The customer has just added a diet or allergy. Dishes that break the diet come out; if that empties the cart, find a replacement."""
        bad = [i for i in self.cart["items"] if self.limits["diet"] != "nonveg" and i["diet_type"] not in DIET_ALLOWS[self.limits["diet"]]]
        if not bad:
            return (yield from self.preview("Noted. I re-checked your cart against that."))
        for i in bad:
            r = yield from self.call("add_to_cart", dish_id=i["dish_id"], quantity=0, mode="set")
            if not r["ok"]:
                return r["error"]["message"]
        names, qty = " and ".join(i["name"] for i in bad), sum(i["quantity"] for i in bad)
        out = f"{names} {'is' if len(bad) == 1 else 'are'} not {DIET_WORD[self.limits['diet']]}, so I took {'it' if len(bad) == 1 else 'them'} out."
        if self.cart["items"]:
            return (yield from self.preview(out))
        args = {**self.search_args(), "query": self.ctx["query"] or ""}
        r = yield from self.call("search_restaurants", **args)
        if r["ok"] and not r["result"]["count"] and args["query"]:
            r = yield from self.call("search_restaurants", **{**args, "query": ""})
        ranked = self.rank(self.ctx["options"], qty, False) if r["ok"] else []
        if not ranked:
            return f"{out} " + (yield from self.relax(args, qty))
        o = ranked[0]
        return (yield from self.add(o, qty, lead=f"{out} Instead I picked **{o['name']}** from {o['restaurant']}."))

    def search_again(self) -> Plan:
        args = {**self.search_args(), "query": self.ctx["query"] or ""}
        r = yield from self.call("search_restaurants", **args)
        if not r["ok"]:
            return r["error"]["message"]
        ranked = self.rank(self.ctx["options"], 1, bool(args["query"]))
        if not ranked:
            return (yield from self.relax(args, 1))
        return f"With {self.limit_text()}, these fit:\n{self.bullet(self.show(ranked))}\nWhich one shall I add?"

    def remove(self) -> Plan:
        if not self.cart["items"]:
            return "Your cart is already empty."
        i = self.target()
        if not i:
            return f"I don't see that in your cart. You have {self.lines()}."
        some = re.search(rf"\b(?:remove|delete|drop|hatao|hata do|take (?:out|off))\s+(\d{{1,2}}|{'|'.join(nlu.NUM)})\b(?!\s*$)", self.t)
        left = max(0, i["quantity"] - nlu.to_int(some.group(1))) if some else 0  # "remove one burger" out of three leaves two
        r = yield from self.call("add_to_cart", dish_id=i["dish_id"], quantity=left, mode="set")
        if not r["ok"]:
            return r["error"]["message"]
        if left:
            r = yield from self.call("view_cart")
            return f"Took out {i['quantity'] - left} × {i['name']}, so {left} {'is' if left == 1 else 'are'} left." + (f"\n\n{self.receipt(r['result'])}" if r["ok"] else "")
        if not self.cart["items"]:
            return f"Removed {i['name']}. Your cart is empty now. What would you like instead?"
        return (yield from self.preview(f"Removed {i['name']}."))

    def drop_that(self) -> Plan:
        """"Cancel that" before anything is ordered: take the last dish out, and look elsewhere if asked to."""
        i = self.target() if not self.words else None
        focus = self.ctx["focus"] or {}
        i = i or next((x for x in self.cart["items"] if x["dish_id"] == focus.get("dish_id")), self.cart["items"][-1])
        r = yield from self.call("add_to_cart", dish_id=i["dish_id"], quantity=0, mode="set")
        if not r["ok"]:
            return r["error"]["message"]
        gone = f"Removed {i['name']}. Nothing was ordered."
        if self.has(r"\b(else|other|another|instead|different)\b"):
            return f"{gone} {(yield from self.another())}"
        return f"{gone} " + (f"You still have {self.lines()}." if self.cart["items"] else "Your cart is empty now. What would you like instead?")

    def swap(self) -> Plan:
        old = self.target()
        if not old:
            return f"I couldn't tell which dish to swap. You have {self.lines()}."
        r = yield from self.call("get_menu", restaurant_id=self.cart["restaurant_id"])
        if not r["ok"]:
            return r["error"]["message"]
        parts = re.split(r"\b(?:for|with|to)\b", self.t, maxsplit=1)
        want = nlu.food_words(parts[1]) if len(parts) > 1 else ""
        in_cart = {i["dish_id"] for i in self.cart["items"]}
        available = {d["dish_id"] for d in r["result"]["dishes"] if d["is_available"]}
        pool = [o for o in self.ctx["options"] if o["dish_id"] in available and o["dish_id"] not in in_cart]
        why = ""
        if want:
            pool, why = self.match(pool, want), f" like “{want}”"
        elif self.said.spice == "mild":
            limit = old["spice_level"] if old["spice_level"] is not None else 2
            pool, why = [o for o in pool if o["spice"] is not None and o["spice"] < max(limit, 1)], " that is less spicy"
            self.ctx["spice"] = None
        elif self.has(r"\bcheap"):
            pool, why = [o for o in pool if o["price"] < old["unit_price"]], " that is cheaper"
        elif self.said.spice == "spicy":
            pool, why = [o for o in pool if (o["spice"] or 0) > (old["spice_level"] or 0)], " that is spicier"
        mains = [o for o in pool if o["category"].lower() not in SIDES]
        pool = mains or pool
        pool.sort(key=lambda o: (o["category"] != old["category"], -(o["rating"] or 0)))
        if not pool:
            return f"{self.cart['restaurant_name']} has nothing suitable{why}, so I kept {old['name']}. Want me to look at another restaurant?"
        new = pool[0]
        r = yield from self.call("add_to_cart", dish_id=new["dish_id"], quantity=old["quantity"])
        if not r["ok"]:
            return f"I couldn't swap to {new['name']}. {r['error']['message']}"
        yield from self.call("add_to_cart", dish_id=old["dish_id"], quantity=0, mode="set")
        self.ctx["focus"] = {"dish_id": new["dish_id"], "name": new["name"], "restaurant_id": new["restaurant_id"]}
        return (yield from self.preview(f"Swapped {old['name']} for **{new['name']}**."))

    def fit_budget(self) -> Plan:
        total = self.cart["totals"]["total"]
        if total <= self.budget:
            return (yield from self.preview(f"You're within {rs(self.budget)}."))
        old = max(self.cart["items"], key=lambda i: i["line_total"])
        r = yield from self.call("get_menu", restaurant_id=self.cart["restaurant_id"])
        room = self.budget - (total - old["line_total"] * 1.05)
        ok = {d["dish_id"] for d in r["result"]["dishes"] if d["is_available"]} if r["ok"] else set()
        pool = [o for o in self.ctx["options"] if o["dish_id"] in ok and o["price"] * old["quantity"] * 1.05 <= room and o["category"].lower() not in SIDES]
        lead = f"Your cart is {rs(total)}, which is over {rs(self.budget)}."
        if not pool:
            return f"{lead} Nothing at {self.cart['restaurant_name']} brings it under. Shall I look at another restaurant, or would you like to remove something?"
        pool.sort(key=lambda o: (o["category"] != old["category"], -(o["rating"] or 0)))
        return f"{lead} Say “swap {old['name'].lower()} for {pool[0]['name'].lower()}” ({rs(pool[0]['price'])}) to bring it under, or remove a dish."

    # -- browsing --

    def another(self) -> Plan:
        args = self.search_args()
        args["query"], args["limit"] = self.words or self.ctx["query"], 20
        current = self.cart["restaurant_id"]
        seen = set(self.ctx["seen"]) | ({current} if current else set())
        r = yield from self.call("search_restaurants", **args)
        if not r["ok"]:
            return r["error"]["message"]
        fresh = [o for o in self.rank(self.ctx["options"], self.qty or 1, bool(args["query"])) if o["restaurant_id"] not in seen]
        if not fresh:
            return "You've seen every open restaurant that matches. I can loosen the budget, spice or delivery time if you like."
        shown = self.show(fresh, 3)
        note = "\nPicking one will replace your current cart." if self.cart["items"] else ""
        return f"Here are some you haven't seen yet:\n{self.bullet(shown)}{note}"

    def menu(self) -> Plan:
        words = self.venue or self.words
        rid = self.cart["restaurant_id"] or (self.ctx["focus"] or {}).get("restaurant_id") or (self.ctx["options"][0]["restaurant_id"] if self.ctx["options"] else None)
        if words:
            r = yield from self.call("search_restaurants", query=words, limit=1)
            if r["ok"] and r["result"]["restaurants"]:
                rid = r["result"]["restaurants"][0]["restaurant_id"]
            else:
                return f"I couldn't find an open restaurant matching “{words}” that suits you."
        if not rid:
            return "Which restaurant's menu would you like to see?"
        r = yield from self.call("get_menu", restaurant_id=rid)
        if not r["ok"]:
            return r["error"]["message"]
        m = r["result"]
        top = self.show(self.rank(self.ctx["options"], 1, False), 5)
        hidden = f" I left out {m['hidden_for_safety']} that don't suit your diet or allergies, or can't be checked." if m["hidden_for_safety"] else ""
        return f"{m['restaurant']['name']} has {len(m['dishes'])} dishes for you.{hidden} Some favourites:\n{self.bullet(top)}"

    # -- orders --

    def place(self) -> Plan:
        r = yield from self.call("place_order", confirmation_id="from-preview")
        if r["ok"]:
            o = r["result"]
            return self.say(f"Your order **{o['code']}** is placed with {o['restaurant_name']}. Expect it in about {o['eta_minutes']} minutes. Payment and delivery are simulated.",
                            f"Order **{o['code']}** place ho gaya, {o['restaurant_name']} se. Lagbhag {o['eta_minutes']} minute mein aa jayega (simulated delivery).")
        e = r["error"]
        if e["code"] in ("CART_CHANGED", "CONFIRMATION_EXPIRED", "CONFIRMATION_USED", "CONFIRMATION_INVALID"):
            return (yield from self.preview(f"I didn't place it. {e['message'].split('.')[0]}. Here is the current bill."))
        return f"I couldn't place the order. {e['message']}"

    def track(self) -> Plan:
        code = re.search(r"\btg-[a-z0-9]{6}\b", self.t)
        r = yield from self.call("track_order", order_id=code.group(0).upper() if code else None)
        if not r["ok"]:
            return "You don't have an order to track yet." if r["error"]["code"] == "NOT_FOUND" else r["error"]["message"]
        o = r["result"]
        if o["status"] in ("DELIVERED", "CANCELLED"):
            return f"Order **{o['code']}** from {o['restaurant_name']} was {o['status'].lower()}."
        return f"Order **{o['code']}** from {o['restaurant_name']} is {o['status'].replace('_', ' ').lower()}, about {o['minutes_remaining']} simulated minutes away."

    def cancel(self) -> Plan:
        code = re.search(r"\btg-[a-z0-9]{6}\b", self.t)
        if self.ctx["pending"] and not code:
            self.ctx["pending"] = None
            return "That order was never placed, so there is nothing to cancel. Your cart is still here if you want it."
        r = yield from self.call("cancel_order", order_id=code.group(0).upper() if code else None, reason="Customer asked Genie to cancel")
        if not r["ok"]:
            return "I couldn't find an order to cancel." if r["error"]["code"] == "NOT_FOUND" else r["error"]["message"]
        return f"Order **{r['result']['code']}** is cancelled. Nothing was charged."
