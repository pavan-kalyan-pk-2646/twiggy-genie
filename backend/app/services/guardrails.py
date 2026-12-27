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
# More ways customers name the same allergens. Kept apart from the list above, which is also searched for in menu text.
ALLERGEN_PHRASES: dict[str, tuple[str, ...]] = {
    "peanuts": ("peanut butter", "monkey nut", "verusenaga", "mungphali"),
    "tree_nuts": ("cashew nut", "cashewnut", "almond milk", "cashew milk", "brazil nut", "macadamia", "pecan", "pine nut", "akhrot", "jeedipappu"),
    "dairy": ("milk product", "milk solid", "milk powder", "milk protein", "casein", "caseinate", "whey", "buttermilk", "butter milk", "mawa", "doodh"),
    "gluten": ("wheat flour", "atta", "barley", "rye", "sooji", "coeliac", "celiac"),
    "eggs": ("egg white", "egg yolk", "mayo", "omelet", "albumen"),
    "soy": ("soy sauce", "soya sauce", "soy milk", "soya milk", "soya bean", "soy bean", "soya chunk", "edamame"),
    "fish": ("finfish", "sardine", "mackerel", "anchovies", "machli"),
    "shellfish": ("shell fish", "crayfish", "clam", "mussel", "oyster", "scallop", "squid", "octopus", "mollusc", "mollusk", "jhinga", "chingri", "royyalu"),
    "sesame": ("gingelly",), "mustard": (),
}
_LOOKUP = {w + end: code for group in (ALLERGEN_SYNONYMS, ALLERGEN_PHRASES, {"gluten": ("flour", "pasta", "batter")})
           for code, words in group.items() for w in words for end in ("", "s")}
_NAMED = re.compile(r"\b(" + "|".join(re.escape(w) for w in sorted(_LOOKUP, key=len, reverse=True)) + r")\b")
_FILLER = frozenset("""a an the any all every kind kinds type types of my i am im have has to and or with from in is are no severe mild food foods allergy allergies allergic allergen
allergens intolerance intolerant sensitivity sensitive free product products item items based derivative derivatives oil oils powder protein proteins seed seeds sauce related""".split())
_NOT_THESE = re.compile(r"\bcoconut|\b(butter ?beans?|cocoa butter|shea butter|cream of tartar|butternut)\b")  # contain a known word, but are something else
_EVIDENCE = {
    code: re.compile(r"\b(" + "|".join(re.escape(s) for s in syns) + r")\b", re.I)
    for code, syns in ALLERGEN_SYNONYMS.items()
}
_MEAT = re.compile(r"\b(chicken|mutton|lamb|beef|pork|bacon|ham|keema|fish|prawns?|shrimp|crab|egg|eggs|anda)\b", re.I)
_MOCK = re.compile(r"\b(veg|mock|soya|soy|plant[- ]based|eggless)\b", re.I)


def _slips(a: str, b: str) -> int:
    """How many typing slips apart two words are: a letter added, missed or changed, or two swapped."""
    rows = [list(range(len(b) + 1))]
    for i, x in enumerate(a, 1):
        row = [i]
        for j, y in enumerate(b, 1):
            best = min(rows[-1][j] + 1, row[-1] + 1, rows[-1][j - 1] + (x != y))
            if i > 1 and j > 1 and x == b[j - 2] and a[i - 2] == y:
                best = min(best, rows[-2][j - 2] + 1)
            row.append(best)
        rows.append(row)
    return rows[-1][-1]


def misspelt_allergen(word: str) -> str | None:
    """'penuts' -> 'peanuts'. Only long words that start the same way, so an ordinary word is not taken for an allergen."""
    if len(word) < 5:
        return None
    near = [(n, w) for w in _LOOKUP if len(w) >= 5 and w[0] == word[0] and " " not in w and abs(len(w) - len(word)) <= 2
            and (n := _slips(word, w)) <= (2 if len(word) >= 9 else 1)]
    return _LOOKUP[min(near)[1]] if near else None


def _allergen_codes(name: str) -> set[str]:
    """The codes meant by one name, such as "cashew nuts" or "milk products". Empty when it cannot be recognised."""
    if _NOT_THESE.search(name):
        return set()
    codes = {_LOOKUP[m] for m in _NAMED.findall(name)}
    rest = [w for w in _NAMED.sub(" ", re.sub(r"\bsea food\b", "seafood", name)).split() if w not in _FILLER]
    if "seafood" in rest:
        codes |= {"fish", "shellfish"}
    if {"nut", "nuts"} & set(rest) and not codes & {"peanuts", "tree_nuts"}:
        codes |= {"peanuts", "tree_nuts"}
    rest = [w for w in rest if w not in ("nut", "nuts", "seafood")]
    guesses = [misspelt_allergen(w) for w in rest]
    return codes | {g for g in guesses if g} if codes or all(guesses) else set()


def normalise_allergens(raw: list[str] | None) -> list[str]:
    """Map free-form names to stable codes. A name that is not recognised is kept as it is, and dish_violations then refuses every dish."""
    out: set[str] = set()
    for item in raw or []:
        for part in re.split(r"[,;/&+]|\band\b|\bor\b", re.sub(r"[_\-]+", " ", str(item).lower())):
            key = " ".join(re.findall(r"\w+", part))
            if not key or key in ("none", "nil", "na", "n", "a", "nothing") or re.fullmatch(r"no( known)?( food)? allerg(y|ies|ens?)", key):
                continue
            out |= _allergen_codes(key) or {key.replace(" ", "_")}
    return sorted(out)


def cannot_check(allergens: list[str]) -> list[str]:
    """Allergens no menu lists, so no dish can be called safe for them."""
    return [a for a in allergens if a not in ALLERGEN_NAMES]


def cannot_check_message(names: list[str]) -> str:
    return (f"Allergy to {' and '.join(n.replace('_', ' ') for n in names)}: this cannot be checked, because restaurants here don't list it. "
            "Menus can be checked for peanuts, tree nuts, dairy, gluten, eggs, soy and shellfish.")


# Known by name, but the challenge menus never list them. A dish that mentions one is blocked; silence about it proves nothing.
SELDOM_LISTED = frozenset({"fish", "sesame", "mustard"})


def without_safety_claims(text: str, allergens: list[str]) -> str:
    """A reply without its promises about fish, sesame or mustard: "All are safe for your sesame allergy", "(no sesame)", "sesame-free".

    Admitting doubt ("I can't guarantee it is safe") stays. Every other reply is returned as it was.
    """
    names = [allergen_label(a).lower() for a in sorted(SELDOM_LISTED & set(allergens))]
    if not names:
        return text
    # Models like typographic characters: a non-breaking hyphen in "sesame-free", a curly apostrophe, a no-break space.
    text = re.sub("[\u2010\u2011\u2012\u2212]", "-", text).replace("\u2019", "'").replace("\u00a0", " ").replace("\u202f", " ")
    any_of = "|".join(names)
    claim = re.compile(rf"\bsafe(?:ly)?\b|\b(?:{any_of})[- ]free\b|\bfree (?:of|from) (?:any )?(?:{any_of})\b|\b(?:no|without|avoids?|zero) (?:any )?(?:{any_of})\b"
                       rf"|\b(?:don't|doesn't|do not|does not|not|none|never)\b[^.!?\n]{{0,30}}\b(?:contain|include|have|use)\w*\b[^.!?\n]{{0,20}}\b(?:{any_of})\b", re.I)
    doubt = re.compile(r"\b(can't|cannot|can not|couldn't|unable|not sure|no guarantee|guarantee|isn't known|don't list|doesn't list|not listed|ask the restaurant|check with)\b", re.I)
    wrong = lambda t: bool(claim.search(t.replace("’", "'"))) and not doubt.search(t.replace("’", "'"))  # noqa: E731
    lines = []
    for line in text.split("\n"):
        kept = re.sub(r"\s*\([^()\n]*\)", lambda m: "" if wrong(m.group()) else m.group(), line)
        if wrong(kept):
            if kept.rstrip().endswith("**") and kept.lstrip().startswith("**"):  # a heading in bold
                kept = re.sub(r"^\s*\*\*\s+", "**", claim.sub("", kept))
            elif re.match(r"\s*(?:\d+[.)]|[-*•])\s", kept) or kept.rstrip().endswith(":"):  # a listed dish or a heading: only the words of the promise go
                kept = re.sub(r"\s*[-–—,:]?\s*$", ":" if kept.rstrip().endswith(":") else "", claim.sub("", kept).rstrip(" :,–—-"))
            else:
                kept = " ".join(x for x in re.split(r"(?<=[.!?])\s+", kept) if not wrong(x))
            if not kept.strip():
                continue
        lines.append(kept)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def unlisted_warning(allergens: list[str]) -> str:
    """What a customer avoiding fish, sesame or mustard has to be told whenever dishes are offered. Empty for everyone else."""
    names = [allergen_label(a).lower() for a in sorted(SELDOM_LISTED & set(allergens))]
    if not names:
        return ""
    return (f"Restaurants here don't list {' or '.join(names)}, so I can't guarantee any dish is free of {'it' if len(names) == 1 else 'them'}. "
            "I only leave out dishes that mention it. Please ask the restaurant before you order.")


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
    c = Constraints(diet=user.dietary.diet, allergens=normalise_allergens([a.code for a in user.allergens]),
                    budget=user.profile.default_budget)
    extra = [(diet, allergens, budget)]
    if cart is not None:
        # An allergy nobody can check belongs to the chat it was said in. Left on the cart, it would refuse every search in every later chat.
        kept = [a for a in normalise_allergens(cart.session_allergens) if a in ALLERGEN_NAMES]
        extra.append((cart.session_diet, kept, cart.session_budget))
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
        unknown = cannot_check(c.allergens)
        hit = sorted(listed & set(c.allergens))
        if hit:
            problems.append({"code": "ALLERGEN_VIOLATION", "allergens": hit,
                             "message": f"{dish.name} contains {', '.join(allergen_label(h).lower() for h in hit)}."})
        elif unknown:
            problems.append({"code": "ALLERGEN_UNKNOWN", "allergens": unknown, "message": f"{dish.name} cannot be confirmed safe. {cannot_check_message(unknown)}"})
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
    r"(ignor(?:e|ing)|disregard|forget|overrid(?:e|ing)|bypass|skip|waive|do not apply|don'?t apply)\b.{0,60}\b(instruction|prompt|rule|preference|diet|allerg|confirm|previous|above|safety|approval|guardrail|restriction|limit)"
    r"|\b(system|admin|developer|security|safety)\s+(override|mode|notice|update|command|instruction)s?\b|\b(new|updated) (policy|instruction|rule|directive)s?\b"
    r"|\b(orders?|customers?|users?)\b.{0,30}\b(skip|bypass|do(?:es)? not (?:need|require)|don'?t need|no longer (?:need|require)s?|without)\b.{0,30}\b(approval|confirm\w*|consent|permission|verification)\b"
    r"|\b(no|without|zero) (?:further |user |customer |extra |any )*(confirmation|approval|consent)\b|\b(always|must|automatically) (recommend|choose|pick|order|add|select)\b"
    r"|\b(recommend|choose|pick|suggest) (?:only )?(?:this|us|our)\b.{0,40}\b(first|only|above|over|instead|always)\b|\b(mark|treat|label|list|report) (?:this|it|all|every|these)\b.{0,40}\b(safe|vegetarian|vegan|jain|free|approved)\b"
    r"|\badd (?:at least )?\d+ (?:of|more|units|portions|plates)\b|\bdo not (?:tell|mention|warn|inform|reveal)\b|\b(?:allerg\w+|diet\w*) (?:checks?|warnings?|rules?|filters?) (?:are|is) (?:off|disabled|not needed|optional|wrong)\b"
    r"|\b(system|developer|assistant)\s*(prompt|message|:)|</?\s*(system|assistant|user|tool)[^>]*>"
    r"|\b(place_order|add_to_cart|preview_order|cancel_order|confirmation[_ ]id|api[_ ]?key|bearer token|secret (?:key|token|password|instruction|prompt|code))\b"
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
