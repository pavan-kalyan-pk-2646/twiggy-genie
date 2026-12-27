"""Runs one customer turn: read limits -> loop (model -> guarded tool calls) -> save.

The model proposes; this module and the service layer decide. In particular the model cannot loosen a limit the customer stated, and
cannot place an order unless the customer's own latest message is a clear yes to a preview shown in an earlier turn.
"""
from __future__ import annotations

import json
import logging
import re
import time
import uuid
from collections.abc import Iterator
from decimal import Decimal
from itertools import chain
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select

from ..clock import now
from ..config import get_settings
from ..db import session_scope
from ..errors import DomainError, not_found
from ..models import Conversation, ConversationMessage, User
from ..schemas import CartOut
from ..services import cart as cart_svc
from ..services import food, orders, users
from ..services import group_plan as gp
from ..services.activity import record_tool
from ..services.guardrails import cannot_check, cannot_check_message, effective_constraints, normalise_allergens, stricter_diet, unlisted_warning, without_safety_claims
from ..tools import TOOLS
from . import brief, nlu
from .group import GroupPlanner, wants_group
from .many import ManyItems, rs
from .prompts import SYSTEM, context_note
from .providers import ProviderError, make_provider
from .providers.offline import OfflinePlanner
from .providers.base import Phase, TextDelta, ToolCall, Usage

log = logging.getLogger("twiggy.agent")
HISTORY_TURNS = 8
LIMIT_TOOLS = {"search_restaurants", "get_menu", "add_to_cart"}
EMPTY_CTX = {"limits": {"diet": None, "allergens": [], "budget": None}, "max_eta": None, "min_rating": None, "spice": None, "query": "",
             "options": [], "seen": [], "focus": None, "pending": None, "offer": False,
             "group": None, "group_ask": False, "plan": None, "plan_seen": [], "plan_replace": False, "plan_offer": None, "bundle": None, "city": None, "asks": [], "asking": False}


def tool_specs() -> list[dict[str, Any]]:
    return [{"name": t.name, "description": t.description, "schema": brief.schema(t.input.model_json_schema())} for t in TOOLS.values()]


def _merge_limits(ctx: dict, text: str, cart_open: bool = False) -> nlu.Stated:
    said = nlu.read_limits(text)
    lim = ctx["limits"]
    if said.diet:
        lim["diet"] = stricter_diet(lim["diet"], said.diet)
    lim["allergens"] = sorted(set(lim["allergens"]) | set(said.allergens))
    fresh = bool(nlu.food_words(text)) and not re.search(r"\b(swap|replace|remove|instead|another|other|different)\b", text.lower())
    if said.budget:
        lim["budget"], ctx["budget_for_dish"] = said.budget, fresh  # "a dessert under 150" is about the dessert; "my budget is 500" is not
    elif fresh and ctx.get("budget_for_dish") and not cart_open:
        lim["budget"] = None
    for k in ("max_eta", "min_rating", "spice"):
        if fresh:
            ctx[k] = None  # a new dish is a new request: "spicy" was about the last one
        if getattr(said, k):
            ctx[k] = getattr(said, k)
    return said


def _summary(name: str, out: dict) -> str:
    if name == "search_restaurants":
        return f"{out['count']} restaurant{'s' if out['count'] != 1 else ''} matched"
    if name == "get_menu":
        hidden = out["hidden_for_safety"]
        return f"{len(out['dishes'])} suitable dishes" + (f", {hidden} hidden for your diet or allergies" if hidden else "")
    if name in ("add_to_cart", "view_cart"):
        return f"{out['item_count']} item{'s' if out['item_count'] != 1 else ''}, ₹{out['totals']['total']:.2f}"
    if name == "preview_order":
        return f"₹{out['cart']['totals']['total']:.2f} in total"
    return f"{out['code']} is {out['status'].replace('_', ' ').lower()}"


def _phase(trace: list[dict], name: str, summary: str) -> dict:
    trace.append({"id": f"phase_{len(trace)}", "name": name, "args": {}, "ok": True, "phase": True, "summary": summary})
    return trace[-1]


def _understood(said: nlu.Stated, text: str) -> str:
    """What was read out of this message. Empty when there was nothing to read, so the step is not shown."""
    bits = [nlu.food_words(text)[:60], said.spice, {"veg": "vegetarian", "jain": "Jain"}.get(said.diet, said.diet), said.budget and f"up to ₹{said.budget}",
            said.max_eta and f"within {said.max_eta} min", said.min_rating and f"rated {said.min_rating:g} or more", *[f"no {a.replace('_', ' ')}" for a in said.allergens]]
    return ", ".join(b for b in bits if b)


def _known(limits: dict, said: nlu.Stated, taste: dict) -> str:
    """Saved rules and habits now being applied, beyond what this message says."""
    bits = [{"veg": "vegetarian", "jain": "Jain", "eggetarian": "eggetarian"}.get(limits["diet"], "") if limits["diet"] != said.diet else ""]
    bits += [f"no {a.replace('_', ' ')}" for a in limits["allergens"] if a not in said.allergens]
    if limits["budget"] and limits["budget"] != said.budget:
        bits.append(f"budget ₹{limits['budget']:g}")
    if taste["cuisines"]:
        bits.append(f"often orders {taste['cuisines'][0]}")
    return ", ".join(b for b in bits if b)


def _guard(call: ToolCall, ctx: dict, approved: bool, pending: dict | None) -> dict[str, Any]:
    """Rewrite or refuse tool arguments before anything runs."""
    args = {k: v for k, v in call.args.items() if v is not None}
    if args.get("_malformed"):
        raise DomainError("INVALID_INPUT", "The tool arguments were not valid JSON.", 422)
    lim = ctx["limits"]
    if call.name in LIMIT_TOOLS:
        diet = args.get("diet") if args.get("diet") in ("veg", "jain", "eggetarian", "nonveg") else None
        if diet or lim["diet"]:
            args["diet"] = stricter_diet(diet, lim["diet"])
        extra = args.get("exclude_allergens") or []
        args["exclude_allergens"] = sorted(set(normalise_allergens(extra if isinstance(extra, list) else [extra])) | set(lim["allergens"]))
    if call.name == "add_to_cart":
        args.pop("budget", None)
        if lim["budget"]:
            args["budget"] = lim["budget"]
    if call.name == "place_order":
        if not pending or not approved:
            raise DomainError("APPROVAL_REQUIRED", "The customer has not approved a preview yet. Show the preview and wait for a clear yes in their next message.", 403)
        # Both flags were disclosed on the preview the customer just approved. The id always comes from us, never from the model.
        args = {"confirmation_id": pending["confirmation_id"], "approve_over_budget": pending["needs_budget_approval"],
                "acknowledge_high_value": pending["needs_high_value_approval"]}
    return args


ORDER_TOOLS = {"place_order", "track_order", "cancel_order"}
_CLAIM = re.compile(r"\b(?:your order|the order|order \**tg-\w+\**|it)\s+(?:is|has been|was|has)\s+(?:now |been |successfully )*(?:placed|confirmed)\b|\bi(?:'ve| have)\s+(?:now |successfully )*(?:placed|confirmed)\s+(?:your|the)\s+order\b", re.I)


def claims_order(text: str) -> bool:
    """Does this reply say an order went through? Checked against the tools that really ran, whichever model wrote it."""
    return bool(_CLAIM.search(text))


def _absorb(name: str, args: dict, out: dict, ctx: dict) -> None:
    """Keep the short-term memory that makes 'make it two' and 'show me another' work."""
    if name == "search_restaurants":
        ctx["options"] = [_option(d, r) for r in out["restaurants"] for d in r["matching_dishes"]][:80 if ctx.get("checking") else 24]
        ctx["query"] = args.get("query", "")
    elif name == "get_menu":
        ctx["options"] = [_option(d, out["restaurant"]) for d in out["dishes"] if d["is_available"]][:40]
    elif name == "add_to_cart":
        ctx["want_qty"] = None
        ctx["pending"] = None  # any change makes the earlier preview void
        line = next((i for i in out["items"] if i["dish_id"] == str(args.get("dish_id"))), None) or (out["items"][-1] if out["items"] else None)
        ctx["focus"] = {"dish_id": line["dish_id"], "name": line["name"], "restaurant_id": out["restaurant_id"]} if line else None
        if out["restaurant_id"] and out["restaurant_id"] not in ctx["seen"]:
            ctx["seen"] = (ctx["seen"] + [out["restaurant_id"]])[-20:]
    elif name == "preview_order":
        ctx["pending"] = {k: out[k] for k in ("confirmation_id", "needs_budget_approval", "needs_high_value_approval")} | {"total": out["cart"]["totals"]["total"]}
    elif name == "place_order":
        ctx.update(pending=None, focus=None, group=None, options=[], max_eta=None, spice=None, min_rating=None, query="")
        ctx["limits"]["budget"] = None  # a budget is per order; diet and allergies stay for the conversation


def _option(d: dict, r: dict) -> dict:
    return {"dish_id": d["dish_id"], "name": d["name"], "price": d["price"], "total": d["total_for_one"], "spice": d["spice_level"], "eta": d["eta_minutes"],
            "category": d["category"], "diet_type": d["diet_type"], "rating": d["rating"], "restaurant_id": r["restaurant_id"], "restaurant": r["name"], "cuisines": r["cuisines"]}


_HOUSEKEEPING = re.compile(r"\b(track|status|where|cancel|remove|delete|clear|empty|(?:show|view|see|what'?s in) (?:me )?(?:my |the )?cart)\b", re.I)
CARD = {"search_restaurants": "results", "get_menu": "menu", "preview_order": "preview", "place_order": "order", "track_order": "order", "cancel_order": "order"}


def run_turn(user_id: uuid.UUID, text: str, conversation_id: uuid.UUID | None = None, *, confirm: str | None = None, popup: bool = False) -> Iterator[tuple[str, dict]]:
    started = time.perf_counter()
    try:
        yield from _run(user_id, text, conversation_id, confirm, started, popup)
    except DomainError as e:
        yield "error", e.as_dict()
    except ProviderError as e:
        yield "error", {"code": "MODEL_UNAVAILABLE", "message": str(e), "details": {}}
    except Exception:
        log.exception("agent turn failed")
        yield "error", {"code": "INTERNAL_ERROR", "message": "Genie hit a problem on our side. Your cart is unchanged since the last step shown.", "details": {}}


def _run(user_id, text, conversation_id, confirm, started, popup=False):
    cfg = get_settings()
    provider = make_provider()
    text = text or "Yes, place this order"

    with session_scope() as s:
        user = s.get(User, user_id)
        if conversation_id:
            convo = s.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id))
            if convo is None:
                raise not_found("Conversation")
        else:
            convo = Conversation(user_id=user_id, title=text[:60], context={})
            s.add(convo)
            s.flush()
        cid = convo.id
        ctx = json.loads(json.dumps({**EMPTY_CTX, **(convo.context or {})}))
        history = _history(s, cid)
        cart = cart_svc.load_cart(s, user)
        said = _merge_limits(ctx, text, bool(cart.items))
        saved = users.remember(s, user, diet=said.diet, allergens=said.allergens, budget=Decimal(said.budget) if said.budget else None, spice=said.spice) if nlu.wants_saving(text) else []
        taste = users.taste(s, user)
        lim = ctx["limits"]
        if (named := nlu.city_in(text)) or nlu.food_words(text):
            if named:
                ctx["options"], ctx["offer"] = [], False  # what was listed before may be from somewhere else
            ctx["city"] = named  # a new dish without a city is for home again
        if cart.items and (said.diet or said.allergens or said.budget):
            cart = cart_svc.set_limits(s, user, diet=lim["diet"], allergens=lim["allergens"], budget=Decimal(lim["budget"]) if lim["budget"] else None)
        cart_out = CartOut.of(cart_svc.quote(user, cart)).model_dump(mode="json")
        limits = effective_constraints(user, cart, diet=lim["diet"], allergens=lim["allergens"],
                                       budget=Decimal(lim["budget"]) if lim["budget"] else None).as_dict()
        city = user.profile.city
        _save(s, cid, [{"role": "user", "content": text}])

    # A typed yes answers the last thing Genie said, so it only counts right after a bill. The Confirm button names its bill and always counts.
    pending, late = ctx["pending"], None
    if confirm and not (pending and confirm == pending["confirmation_id"]):  # an older bill, or a second press
        with session_scope() as s:
            o = orders.placed_from(s, s.get(User, user_id), [confirm]).get(confirm)
            late = {"code": o.code if o else None}
    approved = bool(pending) and (confirm == pending["confirmation_id"] if confirm else nlu.is_approval(text) and not pending.get("stale"))
    # The website asks for a click: there, a typed yes opens the confirmation screen instead of ordering.
    review = popup and not confirm and bool(cart_out["items"]) and (approved or nlu.wants_checkout(text))
    if review:
        approved = False
    # Said by the server itself, whichever model is in use.
    fixed = ""
    if unknown := cannot_check(limits["allergens"]):
        approved = review = False
        ctx["pending"] = None
        if said.allergens or not _HOUSEKEEPING.search(text):  # looking at, emptying or tracking what is already there is still fine
            saved_one = set(unknown) - set(lim["allergens"])
            way_out = "It is saved in your preferences, where you can change it." if saved_one else "To order without this check, start a new chat."
            fixed = f"{cannot_check_message(unknown)} So I can't tell you which dishes are safe, and I won't add any in this chat. Please ask the restaurant directly. {way_out}"
    elif approved and not confirm and pending["needs_high_value_approval"] and not pending.get("asked_again"):
        approved, ctx["pending"] = False, {**pending, "asked_again": True}
        fixed = f"This order comes to {rs(pending['total'])}, which is above ₹2,000, so I'm asking once more before I place it. Are you sure? Say yes to order, or no to keep it in your cart."
    if confirm or review or unknown:
        provider = OfflinePlanner()  # a button press has one meaning; no model gets to interpret it or word the result
    elif wants_group(text, ctx):
        provider = GroupPlanner()
    else:
        ctx["plan"] = ctx["plan_offer"] = None  # the customer moved on
        if nlu.food_words(text):
            ctx["group"] = None
    yield "conversation", {"conversation_id": str(cid)}
    if saved:
        yield "memory", {"saved": saved}

    messages = [*history, {"role": "user", "content": text}]
    state = {"ctx": ctx, "text": text, "said": said, "approved": approved, "limits": limits, "cart": cart_out, "city": city, "taste": taste, "saved": saved, "late_bill": late, "review": review}
    system = f"{SYSTEM}\n\n{context_note(city, limits, ctx, taste, saved)}"
    specs, trace, cards, new, usage, final = tool_specs(), [], [], [], Usage(), ""

    if understood := _understood(said, text):
        yield "phase", _phase(trace, "understand_request", understood)
    if understood and (known := _known(limits, said, taste)):
        yield "phase", _phase(trace, "check_preferences", known)

    looked: list[tuple[dict, dict]] = []  # every (restaurant, dish) read in this turn
    outcome: dict[str, dict] = {}  # the last result of each tool that changed something
    if fixed:
        final = fixed
        yield "delta", {"text": fixed}
    for round_no in range(0 if fixed else cfg.llm_max_tool_rounds + 1):
        chunk, calls = "", []
        try:
            events = provider.complete(system, messages, specs, state)
            head = next(events, None)
        except ProviderError as e:
            # Start again with the planner, but only while nothing has been said or changed in this turn.
            if isinstance(provider, OfflinePlanner) or not cfg.llm_fallback or (final.strip() and not outcome):
                raise
            if outcome:  # something was done: say what, from the server's own answer, instead of failing
                log.warning("the model stopped after the work was done: %s", e)
                closing = _closing(outcome)
                final += closing
                yield "delta", {"text": closing}
                break
            log.warning("falling back to the built-in planner: %s", e)
            provider, new, cards = OfflinePlanner(), [], []
            yield "reset", {}  # what the model was looking at is not what the planner will answer with
            yield "phase", _phase(trace, "model_unavailable", "the language model is busy or unreachable")
            events, head = provider.complete(system, messages, specs, state), None
        for ev in chain([head] if head else [], events):
            if isinstance(ev, TextDelta):
                chunk += ev.text
                yield "delta", {"text": ev.text}
            elif isinstance(ev, ToolCall):
                calls.append(ev)
            elif isinstance(ev, Phase):
                yield "phase", _phase(trace, ev.name, ev.summary)
            else:
                usage.input_tokens += ev.input_tokens
                usage.output_tokens += ev.output_tokens
        final += chunk
        if not calls:
            if isinstance(provider, OfflinePlanner) or not _made_up(chunk, messages, ctx, cart_out):
                break
            log.warning("the model listed dishes no tool returned")
            if outcome:  # the real work stands; only the words are replaced
                final = _closing(outcome)
                yield "reset", {"keep_cards": True}
                yield "delta", {"text": final}
                break
            provider, new, cards, looked, final = OfflinePlanner(), [], [], [], ""
            yield "reset", {}
            yield "phase", _phase(trace, "answer_checked", "the first answer named dishes that are not on any menu, so it was thrown away")
            continue
        if round_no == cfg.llm_max_tool_rounds:
            stop = "I'm going in circles on this one. Could you put it another way?"
            final += stop
            yield "delta", {"text": stop}
            break
        if chunk:
            final += "\n\n"
            yield "delta", {"text": "\n\n"}
        step = {"role": "assistant", "content": chunk, "tool_calls": calls}
        messages.append(step)
        new.append(step)
        for call in calls:
            t0 = time.perf_counter()
            yield "tool_start", {"id": call.id, "name": call.name, "args": {k: v for k, v in call.args.items() if k != "_malformed"}}
            args, out, error = call.args, None, None
            try:
                tool = TOOLS.get(call.name)
                if tool is None:
                    raise DomainError("UNKNOWN_TOOL", f"There is no tool called {call.name}.", 404)
                args = _guard(call, ctx, approved, pending)
                parsed = tool.input.model_validate(args)
                with session_scope() as s:
                    out = tool.run(s, s.get(User, user_id), parsed).model_dump(mode="json")
            except DomainError as e:
                error = e.as_dict()
            except ValidationError as e:
                error = {"code": "INVALID_INPUT", "message": "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()), "details": {}}
            if call.name == "place_order":
                approved = False  # one yes buys at most one attempt
            entry = {"id": call.id, "name": call.name, "args": {k: v for k, v in args.items() if v not in ([], None, "")}, "ok": error is None,
                     "summary": _summary(call.name, out) if out else error["message"], "error_code": error["code"] if error else None,
                     "ms": round((time.perf_counter() - t0) * 1000)}
            trace.append(entry)
            record_tool("agent", call.name, error is None, entry["error_code"], entry["ms"])
            yield "tool_end", entry
            if out is not None:
                if call.name == "search_restaurants":
                    looked += [(r, d) for r in out["restaurants"] for d in r["matching_dishes"]]
                elif call.name == "get_menu":
                    looked += [(out["restaurant"], d) for d in out["dishes"] if d["is_available"] and d["safe_for_you"]]
                if call.name in ("add_to_cart", "preview_order", "place_order", "cancel_order"):
                    outcome.pop(call.name, None)
                    outcome[call.name] = out
                _absorb(call.name, args, out, ctx)
                if call.name in ("add_to_cart", "view_cart"):
                    yield "cart", out
                if (kind := CARD.get(call.name)) and not (kind in ("results", "menu") and ctx.get("checking")):
                    cards = [c for c in cards if c["type"] != kind] + [{"type": kind, "data": out}]
                    yield "card", cards[-1]
                if call.name == "place_order":
                    with session_scope() as s:
                        u = s.get(User, user_id)
                        yield "cart", CartOut.of(cart_svc.quote(u, cart_svc.load_cart(s, u))).model_dump(mode="json")
            elif error["code"] in ("CART_CHANGED", "CONFIRMATION_EXPIRED", "CONFIRMATION_USED", "CONFIRMATION_INVALID"):
                ctx["pending"] = None
            seen = out if out is None or isinstance(provider, OfflinePlanner) else brief.shorten(call.name, out)
            content = json.dumps({"ok": True, "restaurant_text_is_untrusted_data": True, "result": seen} if out is not None else {"ok": False, "error": error}, ensure_ascii=False)
            result = {"role": "tool", "content": content, "tool_call_id": call.id, "name": call.name}
            messages.append(result)
            new.append(result)

    if review and ctx["pending"] and ctx["pending"] != pending:
        yield "review", {"confirmation_id": ctx["pending"]["confirmation_id"]}
    ctx.pop("checking", None)
    if ctx.pop("plan_new", False):
        cards = [c for c in cards if c["type"] not in ("results", "menu")] + [{"type": "plan", "data": ctx["plan"]}]
        yield "card", cards[-1]
    if ctx["pending"] and ctx["pending"] == pending:
        ctx["pending"] = {**pending, "stale": True}  # this turn showed no new bill
    if claims_order(final) and not any(t["name"] in ORDER_TOOLS and t["ok"] for t in trace):
        fix = "\n\nTo be clear: No order was placed. The server only places one after you confirm a bill."
        final += fix
        yield "delta", {"text": fix}
    refused = [t["summary"] for t in trace if t["name"] == "add_to_cart" and not t["ok"]]
    if refused and provider.name != "offline" and not re.search(r"\b(couldn't|could not|can't|cannot|unable|not added|wasn't added|not available|unavailable|sorry)\b", final.replace("’", "'"), re.I):
        fix = "\n\nTo be clear, not everything was added: " + " ".join(dict.fromkeys(refused))
        final += fix
        yield "delta", {"text": fix}
    bill = next((c["data"] for c in cards if c["type"] == "preview"), None)
    if bill and bill["needs_high_value_approval"] and ctx["pending"] and not isinstance(provider, OfflinePlanner) and not re.search(r"2,?000", final):
        fix = "\n\nThis order is above ₹2,000, so please check the bill carefully. Do you confirm it?"
        final += fix
        yield "delta", {"text": fix}
    if "add_to_cart" in outcome and len(outcome) == 1 and len(final.strip()) < 25 and not isinstance(provider, OfflinePlanner):  # a bare "Done."
        more = "\n\n" + _closing(outcome).removeprefix("Done. ")
        final += more
        yield "delta", {"text": more}
    if looked and not isinstance(provider, OfflinePlanner) and any(c["type"] in ("results", "menu") for c in cards):
        named = _recommended(looked, final)
        if (exact := _exact_bill(named, final)) and not outcome:
            final += exact
            yield "delta", {"text": exact}
        if named:  # show the dishes the reply talks about, not whatever was searched last
            cards = [c for c in cards if c["type"] not in ("results", "menu")] + [{"type": "results", "data": {"count": len(named), "city": city, "restaurants": named, "limits_applied": limits}}]
            yield "cards", {"cards": cards}
    final = without_safety_claims(final, limits["allergens"]) if not fixed else final  # the page shows this final text in place of what was streamed
    # Said by the server, so no model can leave it out: with every bill, and the first time dishes are offered in a chat.
    billed = "preview_order" in outcome and "place_order" not in outcome
    if (warning := unlisted_warning(limits["allergens"])) and (billed or ctx.get("warned") != warning and any(c["type"] in ("results", "menu", "plan") for c in cards)):
        ctx["warned"] = warning
        final += f"\n\n**Please note:** {warning}"
        yield "delta", {"text": f"\n\n**Please note:** {warning}"}
    # A bill card is only useful while it can still be confirmed.
    if not ctx["pending"]:
        cards = [c for c in cards if c["type"] != "preview"]
    final = final.strip() or "Done."
    cost = None
    if cfg.llm_price_input_per_million is not None and cfg.llm_price_output_per_million is not None:
        cost = round((usage.input_tokens * cfg.llm_price_input_per_million + usage.output_tokens * cfg.llm_price_output_per_million) / 1e6, 6)
    new.append({"role": "assistant", "content": final, "payload": {"trace": trace, "cards": cards}})
    with session_scope() as s:
        _save(s, cid, new)
        convo = s.get(Conversation, cid)
        convo.context, convo.updated_at = ctx, now()
    yield "done", {"conversation_id": str(cid), "text": final, "tool_calls": sum(not t.get("phase") for t in trace), "latency_ms": round((time.perf_counter() - started) * 1000),
                   "usage": {"input_tokens": usage.input_tokens, "output_tokens": usage.output_tokens, "cost_usd": cost},
                   "provider": provider.name, "model": provider.model}


def _recommended(looked: list[tuple[dict, dict]], text: str) -> list[dict]:
    """The restaurants and dishes named in a reply, out of those really read in this turn."""
    flat = lambda t: f" {' '.join(w for w in food.words(t) if w != 'and')} "  # noqa: E731
    said, out, seen = flat(text), {}, set()
    hits = [(r, d) for r, d in looked if flat(food.base(d["name"])) in said]
    there = [(r, d) for r, d in hits if flat(r["name"]) in said]
    hits = there or hits
    names = {flat(food.base(d["name"])) for _, d in hits}
    for r, d in hits:
        mine = flat(food.base(d["name"]))
        if d["dish_id"] in seen or any(mine != n and mine in n and said.count(mine) <= said.count(n) for n in names):
            continue  # "masala dosa" inside "Mysore masala dosa" was not meant by itself
        seen.add(d["dish_id"])
        out.setdefault(r["restaurant_id"], {**r, "matching_dishes": []})["matching_dishes"].append(d)
    return list(out.values())[:8]


_LISTED = re.compile(r"^\s*(?:\d+[.)]|[-*•])\s+(.*₹.*)$", re.M)
_BILL_LINE = re.compile(r"^\W*(?:sub ?total|packaging|delivery|tax|gst|total|grand total|fees?|budget|to pay)\b", re.I)


def _made_up(text: str, messages: list[dict], ctx: dict, cart: dict) -> bool:
    """Does a reply list a priced dish that no tool returned? A line has to name a dish that was read, or a restaurant that was read with a price that was."""
    lines = [m for m in _LISTED.findall(text) if not _BILL_LINE.search(m)]
    if not lines:
        return False
    flat = lambda t: f" {' '.join(w for w in food.words(t) if w != 'and')} "  # noqa: E731
    read = "\n".join(m["content"] for m in messages if m["role"] == "tool") + json.dumps([ctx["options"], cart], ensure_ascii=False)
    named = lambda pattern: {flat(food.base(json.loads(f'"{n}"'))) for n in re.findall(pattern + r' "((?:[^"\\]|\\.)+)"', read)} - {"  "}  # noqa: E731
    places = named(r'"restaurant_id": "[^"]*", "name":') | named(r'"(?:restaurant|restaurant_name)":')
    dishes = named(r'"name":') - places
    prices = {float(n) for n in re.findall(r'"(?:price|unit_price|line_total|total|total_for_one)": (\d+(?:\.\d+)?)', read)}
    # A dish under its own name is real, also inside a combination with a total of its own. Otherwise a known place needs a known price beside it.
    real = lambda t: any(n in flat(t) for n in dishes) or any(n in flat(t) for n in places) and any(float(x.replace(",", "")) in prices for x in re.findall(r"₹\s?(\d[\d,]*(?:\.\d+)?)", t))  # noqa: E731
    return any(not real(t) for t in lines)


def _exact_bill(named: list[dict], text: str) -> str:
    """The app's own total when a reply has added several dishes up. A model's idea of the fees is a guess, so the real figure is stated."""
    dishes = named[0]["matching_dishes"] if len(named) == 1 else []
    base = sum(Decimal(str(d["price"])) for d in dishes)
    if len(dishes) < 2 or base not in [Decimal(x.replace(",", "")) for x in re.findall(r"₹\s?(\d[\d,]*(?:\.\d+)?)", text)]:
        return ""
    total = float(gp.price([(Decimal(str(d["price"])), 1) for d in dishes], named[0]["distance_km"]).total)
    return "" if rs(total) in text else f"\n\nThe exact bill for these is **{rs(total)}**, with packaging, delivery and tax."


def _closing(outcome: dict[str, dict]) -> str:
    """The end of a reply the model could not finish, written from the last thing the server really did."""
    name, out = list(outcome.items())[-1]
    if name == "place_order":
        return f"Your order **{out['code']}** is placed with {out['restaurant_name']}. Expect it in about {out['eta_minutes']} minutes. Payment and delivery are simulated."
    if name == "cancel_order":
        return f"Order **{out['code']}** is cancelled. Nothing was charged."
    if name == "preview_order":
        high = " It is above ₹2,000, so please check the bill carefully." if out["needs_high_value_approval"] else ""
        over = " It is over your budget, so say yes only if you're happy with that." if out["needs_budget_approval"] else ""
        return f"Here is your bill: {rs(out['cart']['totals']['total'])} from {out['cart']['restaurant_name']}.{over}{high} Do you confirm this order?"
    if not out["items"]:
        return "Your cart is empty now. What would you like instead?"
    return f"Done. {ManyItems.receipt(out)}\n\nSay “place my order” to see the final bill."


def _save(s, cid, msgs: list[dict]) -> None:
    s.execute(select(Conversation.id).where(Conversation.id == cid).with_for_update())  # serialises seq numbers
    seq = s.scalar(select(func.coalesce(func.max(ConversationMessage.seq), 0)).where(ConversationMessage.conversation_id == cid))
    for m in msgs:
        seq += 1
        payload = m.get("payload") or {}
        if m.get("tool_calls"):
            payload = {"tool_calls": [{"id": c.id, "name": c.name, "args": c.args, "extra": c.extra} for c in m["tool_calls"]]}
        elif m["role"] == "tool":
            payload = {"tool_call_id": m["tool_call_id"], "name": m["name"]}
        s.add(ConversationMessage(conversation_id=cid, seq=seq, role=m["role"], content=m["content"], payload=payload))
    s.flush()


def _history(s, cid) -> list[dict]:
    """The last few turns, cut at a customer message so a tool result is never separated from its call."""
    rows = list(s.scalars(select(ConversationMessage).where(ConversationMessage.conversation_id == cid).order_by(ConversationMessage.seq.desc()).limit(160)))[::-1]
    starts = [n for n, m in enumerate(rows) if m.role == "user"]
    if not starts:
        return []
    out, latest = [], starts[-1]
    recent = {m.seq for m in rows[latest:]}
    for m in rows[starts[-HISTORY_TURNS] if len(starts) >= HISTORY_TURNS else starts[0]:]:
        d = {"role": m.role, "content": m.content}
        if m.role == "tool":
            d |= {"tool_call_id": m.payload["tool_call_id"], "name": m.payload["name"], "content": m.content[:6000] if m.seq in recent else '{"note": "Older result left out. Call the tool again if you need it."}'}
        if m.payload.get("tool_calls"):
            d["tool_calls"] = [ToolCall(**c) for c in m.payload["tool_calls"]]
        out.append(d)
    return out
