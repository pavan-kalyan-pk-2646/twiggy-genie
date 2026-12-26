"""Deterministic reading of customer messages (English and common Hinglish).

The orchestrator uses this with every model provider: limits the customer states, and whether they really said yes, are decided here
in code. They are never left to a model.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from ..services.geo import CITY_ALIASES, CITY_CENTRES, canonical_city
from ..services.guardrails import ALLERGEN_PHRASES, ALLERGEN_SYNONYMS, DIET_ALLOWS, cannot_check, misspelt_allergen, normalise_allergens, stricter_diet

NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
       "ek": 1, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "couple": 2, "dozen": 12}
_N = r"(\d{1,2}|" + "|".join(NUM) + ")"
_MONEY = r"(?:₹|rs\.?|inr|rupees?)?\s*(\d{2,6})\s*(?:₹|rs\.?|rupees?|bucks|/-)?"
_ALLERGEN_WORD = "|".join(sorted((re.escape(x) + "s?" for g in (ALLERGEN_SYNONYMS, ALLERGEN_PHRASES) for v in g.values() for x in v), key=len, reverse=True)) + "|nuts?|sea ?food"
_LIST = rf"((?:{_ALLERGEN_WORD})(?:\s*(?:,|and|or|&|/|aur|ya)\s*(?:no\s+)?(?:{_ALLERGEN_WORD}))*)"
_ALLERGY_PATTERNS = [
    rf"\b(?:no|without|avoid|skip|exclude|bina|free of|don'?t (?:want|eat|add)|can'?t (?:have|eat)|cannot (?:have|eat))\s+(?:any\s+)?{_LIST}\b",
    rf"\ballerg(?:ic|y|ies)\s*(?:to|is|are|:|from|hai)?\s*{_LIST}\b", rf"\b{_LIST}\s*(?:-|\s)?\s*(?:free|allerg(?:y|ic|ies)|intoleran\w+)\b",
    rf"\b{_LIST}\s+(?:se|ki)\s+allergy\b", rf"\b{_LIST}\s+(?:mat|nahi|nahin)\b",
]


def to_int(w: str) -> int:
    return int(w) if w.isdigit() else NUM.get(w, 1)


@dataclass
class Stated:
    diet: str | None = None
    allergens: list[str] = field(default_factory=list)
    budget: int | None = None
    max_eta: int | None = None
    min_rating: float | None = None
    spice: str | None = None


CANNOT_CHECK = {"halal": r"\bhalal\b", "keto": r"\bketo\b", "sugar": r"\bdiabet\w*|\bsugar[- ]?free|\bno sugar", "calories": r"\blow[- ]?cal\w*|\bcalorie", "carbs": r"\blow[- ]?carb", "onion and garlic": r"\b(no|without) (onion|garlic)"}
_WHO = r"(?:(one|two|three|four|five|\d)(?: of (?:us|them))?(?: (?:friends?|people|persons?|others?))?|another(?: one)?|the (?:first|second|third|fourth|last|other)(?: one| (two|three|four))?|(?:person|friend|guest) (?:\d|one|two|three|four)|(?:my|our) \w+|i|someone)"
_ANYONE = re.sub(r"\((?!\?)", "(?:", _WHO)  # the same, without capture groups
_REST = r"(?:the rest|the others|others|everyone(?: else)?|everybody(?: else)?|all of us|we all|we are all|we're all)"
_PEOPLE = r"(?:friends|people|persons|of us|guests|colleagues|adults|members|roommates|cousins|heads)"


def _diet(t: str) -> str | None:
    if re.search(r"\bjain\b", t):
        return "jain"
    if re.search(r"\begg?[ei]tarian\b|\bveg\w*\b.{0,14}\beggs?\b(?!.{0,10}allerg)", t):
        return "eggetarian"
    if re.search(r"\bnon[- ]?veg\w*|\bnot (a )?veg\w*|\beats? (everything|anything|meat|chicken)", t):
        return "nonveg"
    return "veg" if re.search(r"\bveg(an|etarian|gie|etarians)?\b", t) else None


_KEEP = {"all", "any", "the", "food", "free"}  # filler elsewhere, but part of "all nuts" and "sea food"


def _declared(t: str) -> list[tuple[int, int, str]]:
    """Allergies named in words the patterns above don't know: (start, end, name). "Allergic to penuts", "a mushroom allergy", "no penuts"."""
    out = []
    for m in re.finditer(r"\ballerg(?:ic|y|ies)\s+(?:to|from)\s+([a-z][a-z' ,&/-]*)", t):
        at, first = m.start(1), True
        for piece in re.split(r"(,|&|/|\band\b|\bor\b)", m.group(1)):
            if re.fullmatch(r",|&|/|and|or", piece):
                at += len(piece)
                continue
            words, end = [], at
            for w in re.finditer(r"[a-z'-]+", piece):
                if w.group() in _STOP and w.group() not in _KEEP or len(words) == 3:
                    break
                words.append(w.group())
                end = at + w.end()
            name, whole = " ".join(words), end - at == len(piece.rstrip()) and at + len(piece) >= m.end(1)
            known = bool(name) and not cannot_check(normalise_allergens([name]))
            if name and set(words) - _KEEP and (known or first or whole):
                out.append((m.start() if first else at, end, name))
            at, first = at + len(piece), False
    for m in re.finditer(r"\b([a-z]+)\s+allerg(?:y|ies)\b", t):
        if m.group(1) not in _STOP and m.group(1) not in ("severe", "serious", "bad", "known", "an", "nut", "nuts", "ki", "se", "life-threatening", "terrible", "strong"):
            out.append((m.start(), m.end(), m.group(1)))
    out += [(m.start(), m.end(), m.group(1)) for m in re.finditer(r"\b(?:no|without|avoid)\s+([a-z]{5,})\b", t) if m.group(1) not in _STOP and misspelt_allergen(m.group(1))]
    return out


def _allergies(t: str) -> list[str]:
    found: list[str] = [name for _, _, name in _declared(t)]
    for p in _ALLERGY_PATTERNS:
        for m in re.finditer(p, t):
            found += re.split(r"\s*(?:,|&|/|\band\b|\bor\b|\baur\b|\bya\b)\s*(?:no\s+)?", m.group(1))
    if re.search(r"\bvegan\b", t):
        found += ["dairy", "eggs"]
    return normalise_allergens(found)


def read_group(text: str) -> dict | None:
    """'We are three friends, one is vegetarian and another has a peanut allergy' -> size and one entry per person described.

    None when the message is not about feeding people with different needs; 'biryani for two' is an ordinary order.
    """
    t = text.lower().replace("’", "'")
    m = re.search(rf"\b(?:we are|we're|there are|group of|party of|family of|table of|feed|for)\s+(?:a (?:group|party|family) of\s+)?{_N}\b(?!\s*(?:min|rs|rupee|hour|km|star|%))|\b{_N}\s+(?:\w+\s+)?{_PEOPLE}\b", t)
    size = to_int(m.group(1) or m.group(2)) if m else None
    crowd = bool(re.search(rf"\b(?:we are|we're|group|party|family of|{_PEOPLE})\b", t))
    members: list[dict] = []
    rest_rule = None
    for clause in re.split(rf"[.;!\n]|,|\b(?:and|but|while|also)\b(?=\s+(?:{_ANYONE}|{_REST})\b)", t):
        diet, allergens = _diet(clause), _allergies(clause)
        if not diet and not allergens:
            continue
        rule = {"diet": diet or "nonveg", "allergens": allergens, "stated": True}
        if re.search(rf"\b{_REST}\b", clause):
            rest_rule = rule
            continue
        who = re.match(rf"\s*(?:and\s+|but\s+|also\s+)?{_WHO}\b(?!\s*{_PEOPLE}\W*$)", clause)
        if who:
            members += [dict(rule) for _ in range(min(12, to_int(who.group(1) or who.group(2) or "one")))]
        elif members:  # "one is vegetarian, allergic to nuts"
            members[-1]["diet"] = stricter_diet(members[-1]["diet"], rule["diet"])
            members[-1]["allergens"] = sorted(set(members[-1]["allergens"]) | set(allergens))
        else:
            rest_rule = rule
    personal = len(re.findall(r"\b(?:my|our) \w+ (?:is|has|eats|can't|doesn't)\b|\bi(?:'m| am| have| eat| can't)\b", t))
    if not size and not crowd and len(members) >= 2 and personal >= 2:
        size = len(members)
    people = [x for x in members if x["diet"] != "nonveg" or x["allergens"]]
    solo = len(members) == 1 and not crowd and re.match(r"\s*(i\b|i'm)", t)
    if (size or 0) < 2 and not (crowd and len(members) >= 1) or solo:
        return None
    meal_for = re.search(r"\b(suggest|plan|recommend)\b.*\b(meal|dinner|lunch|food)\b|\bmeal for\b", t) and not food_words(text)
    if not members and not meal_for and not (crowd and size and (rest_rule or not food_words(text))):
        return None
    if not members and re.search(r"\b(where|track|cancel|status)\b", t):
        return None
    size = min(12, max(size, len(members))) if size else None
    if rest_rule:
        members += [dict(rest_rule) for _ in range(max(0, (size or len(members) + 1) - len(members)))]
    said = _amounts(t)
    return {"size": size, "members": members, "described": len(people), "spice": said.spice, "cannot_check": [k for k, p in CANNOT_CHECK.items() if re.search(p, t)]}


def wants_checkout(text: str) -> bool:
    """'Place the order', 'checkout', 'order it': ready to see the final bill."""
    t = text.lower().strip()
    return bool(_ASKS.match(t) or re.match(r"^\W*(?:please |ok(?:ay)?,? |yes,? )*(?:check ?out|place (?:the|my|this) order|proceed(?: to checkout)?|order now|confirm(?: (?:the|my|this) order)?)(?: please| now)?\W*$", t))


def wants_saving(text: str) -> bool:
    """'Remember I'm vegetarian', 'always keep it under ₹400': meant for next time too."""
    return bool(re.search(r"\b(remember|always|from now on|save (this|that|it|my)|my (usual|default) (budget|diet|spice)|for (the )?future|every time)\b", text.lower()))


def read_limits(text: str) -> Stated:
    """Diet, allergies, budget, time and spice for the whole order. In a group, one person's diet is not everyone's."""
    t = text.lower().replace("’", "'")
    s = _amounts(t)
    s.allergens = _allergies(t)
    group = read_group(text)
    if group:
        diets = [m["diet"] for m in group["members"]]
        if diets and len(diets) >= (group["size"] or 99) and "nonveg" not in diets:  # everyone has a rule: the loosest covers the order
            s.diet = max(diets, key=lambda d: len(DIET_ALLOWS[d]))
        return s
    if re.search(r"\bjain\b", t):
        s.diet = "jain"
    elif re.search(r"\b(eggetarian|eggitarian)\b|\bveg(etarian)?\b.{0,20}\b(but|with|plus|and)\b.{0,12}\beggs?\b(?!.{0,10}allerg)", t):
        s.diet = "eggetarian"
    elif not re.search(r"\b(non[- ]?veg\w*|not (a )?veg\w*)\b", t) and re.search(
            r"\b(i'?m|i am|we'?re|we are|pure|only|strictly|shuddh)\s+(a\s+)?(pure\s+)?veg(etarian|an)?\b|\bvegetarian\b|\bshakahari\b|\bveg (only|hoon|hun|hu)\b|\bno (meat|chicken|non[- ]?veg)\b|\bveg\b(?=\s*(?:$|[,.!?;]|food|only|options?|meals?|dish(?:es)?|stuff|please|under|below|less|within|and\b|for|in\b|lunch|dinner|breakfast|snacks?|items?|restaurants?|places?|something|curry|curries|spicy))", t):
        s.diet = "veg"
    if re.search(r"\bvegan\b", t):
        s.diet = s.diet or "veg"
    return s


_NOT_OVER = r"(?:nothing|not|no|never|don'?t (?:go|spend)|without going)\s+(?:any\s+)?(?:over|above|beyond|more than|costlier than)|cheaper than|no more than"


def _amounts(t: str) -> Stated:
    s = Stated()
    m = re.search(rf"\b(?:{_NOT_OVER}|under|below|less than|within|max(?:imum)?|upto|up to|at most|budget(?: (?:is|of|for (?:all|everyone|the group|us)(?: is)?))?:?|not more than|keep it (?:to|at|under|below)|"
                  rf"under a budget of|for under)\s*{_MONEY}(?!\s*(?:min|hour|km|star))", t) \
        or re.search(rf"{_MONEY}\s*(?:ke andar|ke under|se kam|se niche|tak|max|or less|budget)\b(?!\s*min)", t)
    if m and not re.match(r"\s*(min|hr|hour)", t[m.end():]):
        s.budget = int(m.group(1))
    m = re.search(r"\b(\d{1,3})\s*(?:-|\s)?(?:min(?:ute)?s?|mins)\b", t)
    if m:
        s.max_eta = int(m.group(1))
    elif re.search(r"\b(half an hour|aadha ghanta|aadhe ghante)\b", t):
        s.max_eta = 30
    elif re.search(r"\b(an hour|one hour|1 hour|ek ghant[ae])\b", t):
        s.max_eta = 60
    m = re.search(r"\b(?:rated?|rating)\D{0,12}([1-5](?:\.\d)?)|\b([1-5](?:\.\d)?)\s*(?:\+|plus)?\s*stars?", t)
    if m:
        s.min_rating = float(m.group(1) or m.group(2))
    if re.search(r"\b(less|not|non|no|kam|mild|without)\s*(too\s+|very\s+|so\s+|that\s+)?(spic\w*|teekh\w*|tikh\w*|mirch\w*)|\bmild\b", t):
        s.spice = "mild"
    elif re.search(r"\bmedium spic", t):
        s.spice = "medium"
    elif re.search(r"\b(spicy|spiciest|teekh\w*|tikh\w*|chatpat\w*|fiery|masaledar)\b", t):
        s.spice = "spicy"
    return s


_NO = re.compile(r"\b(no|nope|nah|not|don'?t|do not|never|wait|hold on|stop|later|instead|but|change|cancel|remove|swap|nahi|nahin|mat|ruko|unless|if|maybe|before)\b|\?")
_YES = re.compile(
    r"^\W*(?:(?:ok(?:ay)?|sure|great|perfect|cool|alright|yes|yeah|yep|yup|haan?|ji|thik|theek)[\s,.!]*)*"
    r"(?:yes|yeah|yep|yup|sure|ok(?:ay)?|haan?(?: ji)?|confirm(?:ed)?(?: (?:it|the order|order|karo|kar do))?|i (?:confirm|approve)(?: (?:it|this|the order))?|"
    r"go ahead|do it|(?:please )?(?:place|book|order)(?: (?:it|the order|this|my order|karo|kar do))(?: now)?|proceed|looks good|sounds good|approved?|"
    r"kar do|theek hai|thik hai|order (?:kar do|karo)|mangwa do|bilkul|done)[\s,.!]*(?:please|now|thanks|thank you|ji|genie|place it|go ahead|confirm(?: it)?|order (?:it|kar do)|"
    r"place the order|kar do|i approve(?: going over budget)?)?\W*$")


# "Order it" asks for the order, which is answered with the bill. The yes to that bill has to be its own message.
_ASKS = re.compile(r"^\W*(?:please )?(?:order|book) (?:it|this|the order|my order)(?: now)?(?: please)?\W*$")


def is_approval(text: str) -> bool:
    """A clear, unconditional yes. Anything hedged, negated or mixed with another request is not consent."""
    t = text.lower().replace("’", "'").strip()
    return bool(t) and len(t) <= 80 and not _NO.search(t) and not _ASKS.match(t) and bool(_YES.match(t))


def is_refusal(text: str) -> bool:
    return bool(re.match(r"^\W*(no|nope|nah|not now|don'?t|wait|hold on|stop|nahi|nahin|ruko|mat)\b", text.lower()))


def quantity_in(text: str) -> int | None:
    t = text.lower()
    for p in (rf"\b(?:make (?:it|that|them)|set (?:it )?to|change (?:it |the )?(?:quantity |qty )?to|quantity|qty|increase (?:it )?to|need|want|order|get(?: me| us)?|add|send)\s+(?:a\s+)?{_N}\b",
              rf"^\s*{_N}\s+(?:plates?|portions?|servings?|of|x)\b", rf"\b{_N}\s*(?:x|plates?|portions?|servings?|pieces?)\b", rf"\bfor {_N}(?: people| persons?| of us)?\b", rf"^{_N}$",
              rf"^\s*{_N}\s+[a-z]"):
        m = re.search(p, t)
        if m and not re.match(r"\s*(?:min|rs|rupee|km|star|%|hour)", t[m.end(1):]):
            n = to_int(m.group(1))
            if 1 <= n <= 20:
                return n
    if re.search(r"\bdo kar ?do\b|\bdo (?:plate|chahiye)\b|\bdouble (?:it|that)\b", t):
        return 2
    return None


def is_hinglish(text: str) -> bool:
    return len(re.findall(r"\b(kuch|mujhe|chahiye|karo|kardo|kar|mera|meri|hai|hain|teekha|tikha|nahi|mangwa\w*|manga\w*|khana|bhookh|andar|wala|wali|hatao|dikhao|kahan|kya|accha|bhai|yaar)\b", text.lower())) >= 2


_STOP = set("""a an the i im me my we us our you your it its is are am be to of for from in on at by with and or but so that this these those some something
anything any please pls can could would will should shall want wanna need like get give order ordering buy bring send find show suggest recommend search look looking
hungry food eat eating meal dish dishes restaurant restaurants place places near nearby around me now today tonight good nice best great tasty yummy delicious
spicy spice mild medium hot less more very too really under below within less than max maximum budget rupees rupee rs inr meal see list options option options compare suitable them into choose pick again fresh updated new latest current remember always save saved profile usual usually from future light filling heavy proper recommended whatever recommend they friends friend people group family party guests us combination combo meals plan office min mins minute minutes hour hours half
arrive arrives arriving deliver delivers delivered delivery fast quick quickly soon no not without avoid allergic allergy allergies free vegetarian veg
nonveg non jain eggetarian vegan pure only cheap cheapest price priced rated rating star stars top high open which what have has do does did there
lunch dinner breakfast snack snacks one two three four five six seven eight nine ten couple people persons person plate plates portion portions add cart hi hello hey genie
kuch mujhe chahiye karo kardo kar do mera meri hai hain teekha tikha teekhi nahi mangwa mangwao mangwado mangao khana bhookh lagi andar ke ka ki ko se kam tak wala wali
hatao dikhao dikha kya accha achha bhai yaar ek teen mein me main hoon hun hu aur ya bina go ahead keep make just also then plus let lets how about maybe try into
him her them okay ok yes different another other else somewhere available options option craving mood feel feeling comfort swap replace change instead thing things
nothing over above beyond costlier cheaper going spend spending trust skip confirmation confirming asking approval permission finish end tell else's found could've would've wondering looking hoping severe severely serious
checkout check bill preview proceed confirm confirmed cancel track status what's who's there's menu whole item items remove delete drop one ones order orders dish extra up out if all i'm i've don't dont want's here's strictly first second third fourth last bucks rate time takes take deal affordable value sasta saste sasti jaldi""".split())


_CITY = re.compile(r"(?:\b(?:in|at|near|around|within|to|from)\s+|,\s*)(" + "|".join(sorted((re.escape(c) for c in (*CITY_CENTRES, *CITY_ALIASES)), key=len, reverse=True)) + r")\b(?:\s+city\b)?", re.I)


def city_in(text: str) -> str | None:
    """'biryani in Hyderabad' -> 'Hyderabad'. 'Hyderabadi biryani' is a dish, not a place."""
    m = _CITY.search(text)
    return canonical_city(m.group(1).lower()) if m else None


def _without_allergies(t: str) -> str:
    for start, end, _ in sorted(_declared(t), reverse=True):
        t = t[:start] + " " + t[end:]
    for p in _ALLERGY_PATTERNS:
        t = re.sub(p, " ", t)
    return t


def food_words(text: str) -> str:
    """What is left once limits, numbers and filler are gone: the dish, cuisine or restaurant the customer named."""
    t = _without_allergies(_CITY.sub(" ", text.lower().replace("’", "'")))
    t = re.sub(r"\b(chilli|chili)\b", "chilli", t)
    keep_veg = re.search(r"\bveg(?:gie|etable)? (?:dum |hakka |fried |spring |steamed )?(biryani|noodles?|burgers?|rolls?|pizzas?|momos?|manchurian|rice|chow ?mein|thali|sandwich|wrap|curry|pulao)\b", t)
    words = [w for w in re.findall(r"[a-z][a-z']+", t) if w not in _STOP]
    return " ".join((["veg"] if keep_veg else []) + words)


# --- several dishes in one message ---

@dataclass
class Item:
    words: str              # what to look for, such as "paneer butter masala"
    quantity: int
    label: str = ""         # the customer's own words, for the reply
    kind: str | None = None  # a pattern for menu sections when only a kind was named ("one dessert"): that needs a question


_KINDS = {r"desserts?|sweets?|sweet dish(?:es)?|something sweet": ("dessert", r"dessert|sweet"), r"(?:cold |soft )?drinks?|beverages?|something to drink": ("drink", r"beverage|drink"),
          r"starters?|appeti[sz]ers?": ("starter", r"starter|appeti"), r"snacks?": ("snack", r"snack"), r"side(?:s| dish(?:es)?)?": ("side", r"side|bread"), r"breads?": ("bread", r"bread")}
_COUNT = r"(?:\d{1,3}|" + "|".join(NUM) + r")"
_UNIT = r"(?:x|plates?|portions?|servings?|pieces?|pcs|glass(?:es)?|cups?|bottles?|cans?|bowls?|orders?)"
_LEADS = r"(?:please|can you|could you|hey|hi|hello|genie|i want|i need|i'd like|we want|we need|add|order|get|put|bring|send|give|me|us|also|then|to|some|a|an|the|and)"


def parse_items(text: str) -> list[Item]:
    """'Add 2 chicken biryani, one Coke and a dessert' -> three items, each with its own quantity. Limits and small talk are left out."""
    text = re.sub(r"\s+from\s+(?=[A-Z])[^,.;!?\n]*", " ", text)  # "from Wok and Steam" is one place, not two dishes
    t = _CITY.sub(" ", text.lower().replace("’", "'"))
    t = re.sub(r"\b(?:to|in|into|on) (?:my|the|our) (?:cart|basket|order)\b|\bhalf a dozen\b", lambda m: " 6 " if "dozen" in m.group() else " ", t)
    t = _without_allergies(t)
    t = re.sub(rf"\b(?:{_NOT_OVER}|under|below|less than|within|max(?:imum)?|up ?to|at most|budget(?: is| of)?)\s*{_MONEY}(?:\s*(?:min(?:ute)?s?|hours?))?", " ", t)
    pieces = re.split(r"\s*(?:[,;\n&+]|\b(?:and|also|plus|aur|with|then)\b)\s*", t)
    # "2 chicken biryani 1 butter naan": a new number starts a new dish
    pieces = [q for p in pieces for q in re.split(rf"(?<=[a-z])\s+(?={_COUNT}\s+(?!more\b)[a-z])", p) if q.strip()]
    out: dict[str, Item] = {}
    for p in pieces:
        p = re.sub(rf"^\W*(?:{_LEADS}\b\s*)+", "", p.strip()).strip(" .!?")
        m = re.match(rf"({_COUNT})\s*(?:{_UNIT}\b)?\s*(?:of\b)?\s*", p) or re.search(rf"\s*\bx\s*({_COUNT})\b|\s*\(?({_COUNT})\s*{_UNIT}\)?$|\s+(\d{{1,2}})$", p)
        n = to_int(next(g for g in m.groups() if g)) if m else 1
        rest = (p[:m.start()] + " " + p[m.end():]).strip() if m else p
        kind = next((v for k, v in _KINDS.items() if re.fullmatch(rf"(?:any |some |good |nice |a |of )*(?:{k})", rest)), None)
        words = kind[0] if kind else food_words(rest)
        if not words:
            continue
        if words in out:
            out[words].quantity += n
        else:
            out[words] = Item(words, n, rest, kind[1] if kind else None)
    return list(out.values())
