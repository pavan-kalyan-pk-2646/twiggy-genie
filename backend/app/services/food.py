"""What a customer means by a food word. One place for spelling, other names, how well a dish answers a search, and which dishes are alike.

The website's search, the search_restaurants tool and Genie all use this, so they give the same answer. Nothing here invents a dish: it only
reads and orders names that come from the database.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from difflib import SequenceMatcher
from functools import lru_cache

_WORD = re.compile(r"[a-z0-9]+")
SIZES = {"large", "regular", "small", "combo", "special", "medium", "mini", "half", "full", "jumbo", "coastal"}
# Words that describe without naming another dish: "chicken dum biryani" and "Hyderabadi chicken biryani" are both chicken biryani.
STYLE = {"dum", "hyderabadi", "style", "classic", "homemade", "authentic", "golden", "steamed", "crispy", "traditional", "plate", "dish", "dishes", "and", "with", "the", "of", "a"}
# Whole names for the same dish. Both sides of a comparison go through this table.
_PHRASES = {
    "paneer makhani": "paneer butter masala", "paneer makhanwala": "paneer butter masala", "butter paneer masala": "paneer butter masala", "butter paneer": "paneer butter masala", "paneer butter masla": "paneer butter masala",
    "murgh makhani": "butter chicken", "chicken makhani": "butter chicken", "chicken butter masala": "butter chicken", "makhani chicken": "butter chicken",
    "gol gappe": "pani puri", "gol gappa": "pani puri", "golgappa": "pani puri", "golgappe": "pani puri", "golgappas": "pani puri", "puchka": "pani puri", "phuchka": "pani puri", "panipuri": "pani puri", "bhelpuri": "bhel puri", "vadapav": "vada pav", "vada pao": "vada pav", "wada pao": "vada pav", "pao bhaji": "pav bhaji", "wadapav": "vada pav",
    "chana bhatura": "chole bhature", "chola bhatura": "chole bhature", "chole bhatura": "chole bhature", "chana bhature": "chole bhature", "chow mein": "hakka noodles", "chowmein": "hakka noodles", "chow mien": "hakka noodles",
    "ras malai": "rasmalai", "gulab jamoon": "gulab jamun", "crab curry": "crab masala", "prawn masala curry": "prawn curry", "prawns masala": "prawn curry", "prawn masala": "prawn curry", "shrimp masala": "prawn curry",
    "fish fried": "fish fry", "fried fish": "fish fry", "potato chips": "french fries", "finger chips": "french fries", "coca cola": "coke", "cottage cheese": "paneer", "momo dumplings": "momos", "french fry": "french fries",
}
_SAME = {
    "biriyani": "biryani", "briyani": "biryani", "biriani": "biryani", "beriani": "biryani", "chiken": "chicken", "chikan": "chicken", "murgh": "chicken", "murg": "chicken", "panir": "paneer", "panner": "paneer", "paner": "paneer",
    "vegetable": "veg", "veggie": "veg", "vegetarian": "veg", "chili": "chilli", "chilly": "chilli", "chile": "chilli", "mirchi": "chilli", "idly": "idli", "idlis": "idli", "dosai": "dosa", "thosai": "dosa", "sambhar": "sambar", "sambhaar": "sambar",
    "wada": "vada", "vadai": "vada", "kati": "kathi", "kadhai": "kadai", "karahi": "kadai", "kadhi": "kadhi", "szechuan": "schezwan", "sichuan": "schezwan", "schezuan": "schezwan", "shezwan": "schezwan", "makhni": "makhani", "makhanwala": "makhani",
    "daal": "dal", "dhal": "dal", "gosht": "mutton", "lamb": "mutton", "shrimp": "prawn", "jhinga": "prawn", "machli": "fish", "machhi": "fish", "macchi": "fish", "anda": "egg", "potato": "aloo", "potatoe": "aloo", "alu": "aloo", "parantha": "paratha", "prantha": "paratha",
    "parathe": "paratha", "poori": "puri", "puris": "puri", "currie": "curry", "gobhi": "gobi", "cauliflower": "gobi", "roghan": "rogan", "milk shake": "milkshake", "shake": "milkshake", "chaval": "rice", "chawal": "rice", "khichri": "khichdi", "bhatura": "bhature", "chola": "chole",
    "manchuria": "manchurian", "chat": "chaat", "jamoon": "jamun", "noodel": "noodle", "sandwhich": "sandwich", "berger": "burger",
}
_PHRASE = re.compile(r"\b(" + "|".join(sorted((re.escape(p) for p in _PHRASES), key=len, reverse=True)) + r")\b")
# Real food words that must never be "corrected" into something that is on sale.
_KNOWN = set("""paneer butter masala chicken mutton fish prawn crab egg veg biryani rice fried fry noodle hakka schezwan manchurian chilli kung pao dosa idli vada sambar upma uttapam medu mysore rava lemon jeera
curry kadai dal makhani rogan josh chettinad tikka tikki tandoori kebab korma kofta mutter matar palak saag aloo gobi bhindi baingan rajma chana chole bhature paratha naan roti kulcha puri pani bhel pav bhaji dabeli chaat samosa kachori
kathi roll wrap sandwich burger pizza pasta momo spring soup salad bowl quinoa millet khichdi sprout grilled thali gulab jamun rasmalai custard fruit brownie chocolate chikki peanut cake cheesecake ice cream kulfi kheer halwa
jalebi ladoo lassi coffee tea latte mojito juice soda milkshake smoothie coke cola pepsi sprite fanta water mango orange watermelon strawberry oreo mint lime sushi taco burrito ramen steak ham bacon pork beef turkey tofu mushroom
corn cheese garlic bread nacho nugget wing fries french peri loaded waffle pancake donut toast omelette pulao raita papad pickle papdi falafel hummus shawarma lasagna risotto margherita farmhouse
south north indian chinese italian coastal seafood street food healthy dessert snack beverage drink starter sweet combo meal fast jain spicy crispy sour hot cold creamy cheesy crunchy""".split())
MEAT = {"chicken", "mutton", "fish", "prawn", "crab", "beef", "pork", "ham", "bacon", "turkey", "seafood", "nugget", "wing"}
_SEA = {"fish", "prawn", "crab", "seafood", "lobster", "squid"}


def known(w: str) -> bool:
    """An ordinary food word, not somebody's name."""
    return w in _KNOWN


def _singular(w: str) -> str:
    if w == "fries":
        return w  # "frie" would also begin "fried rice"
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


@lru_cache(maxsize=16384)
def words(text: str) -> tuple[str, ...]:
    """Plain words, singular, with other names and spellings brought to one form."""
    t = _PHRASE.sub(lambda m: _PHRASES[m.group(1)], " ".join(_WORD.findall(text.lower())))
    out = []
    for w in t.split():
        w = _SAME.get(w, w)
        w = _singular(w)
        out.append(_SAME.get(w, w))
    return tuple(out)


@lru_cache(maxsize=16384)
def base(name: str) -> str:
    """The dish without its size: "Pav Bhaji (Large)" -> "Pav Bhaji"."""
    return re.sub(r"\s*\([^)]*\)", "", name).strip()


def _near(w: str, vocabulary: set[str]) -> str | None:
    best, score = None, 0.0
    for v in vocabulary:
        if v[:1] != w[:1] or abs(len(v) - len(w)) > 2 or len(v) < 3 or v.isdigit():
            continue
        r = SequenceMatcher(None, w, v).ratio()
        if sorted(v) == sorted(w):
            r = max(r, 0.9)  # two letters swapped
        if r > score or r == score and best and v < best:
            best, score = v, r
    return best if score >= 0.8 else None


def read(text: str, names: Iterable[str] = ()) -> tuple[str, ...]:
    """The words of a search, with misspellings put right against the food words we know and the names on sale."""
    out = words(text)
    vocabulary = _KNOWN | {w for n in names for w in words(n)}
    fixed = []
    for w in out:
        if w in vocabulary or w in STYLE or w in SIZES or len(w) < 3 or w.isdigit() or any(v.startswith(w) for v in vocabulary):
            fixed.append(w)
        else:
            fixed.append(_near(w, vocabulary) or w)
    return words(" ".join(fixed))


def _lands(w: str, among: Iterable[str]) -> bool:
    """A whole word, or the start of one while it is still being typed. Never the middle: "egg" is not in "veggie"."""
    return w in among or len(w) >= 3 and not w.isdigit() and any(x.startswith(w) for x in among)


EXACT, NAME, KIND, TEXT, NONE = 4, 3, 2, 1, 0


def fit(want: tuple[str, ...], name: str, category: str = "", diet: str | None = None, cuisines: str = "", description: str = "") -> int:
    """How well one dish answers a search. EXACT: this dish. NAME: every word is in its name. KIND: with its category, cuisine or diet.
    TEXT: with its description. NONE: some word is nowhere, so it is not an answer."""
    if not want:
        return NONE
    core = [w for w in want if w not in STYLE] or list(want)
    full, mine = words(name), words(base(name))
    if set(core) - SIZES == {w for w in mine if w not in STYLE} and all(w in full for w in core):
        return EXACT
    veg = {"veg"} if diet in ("veg", "jain") else set()
    if all(_lands(w, full) or w in veg for w in core) and any(_lands(w, full) for w in core):
        return NAME
    extra = {*words(category), *words(cuisines), *veg, *({diet} if diet else ())}
    if all(_lands(w, full) or _lands(w, extra) for w in core):
        return KIND
    if description and all(_lands(w, full) or _lands(w, extra) or _lands(w, words(description)) for w in core):
        return TEXT
    return NONE


def closeness(want: tuple[str, ...], name: str) -> float:
    """Between two dishes that both fit, the one with fewer words nobody asked for."""
    mine = words(base(name))
    return sum(w in mine for w in want) / max(1, len({*want, *mine}))


# --- dishes that are alike ---

_FAMILY = [
    ("biryani", r"biryani|pulao"), ("rice", r"\brice|pulao"), ("plain rice", r"(?:jeera|lemon|curd|steamed) rice|khichdi|pulao"), ("wok", r"noodle|fried rice|schezwan"), ("curry", r"curry|makhani|kadai|korma|josh|kofta|butter (?:masala|chicken)|chettinad|(?:crab|prawn|fish|paneer|chicken|mutton) masala|\bdal\b|palak|rajma"),
    ("chinese", r"manchurian|chilli|kung pao|noodle|spring roll|momo"), ("south", r"dosa|idli|vada\b(?! pav)|upma|uttapam"), ("chaat", r"\bpuri|chaat|\bpav\b|dabeli|bhel|samosa|kachori"),
    ("sweet", r"jamun|rasmalai|custard|brownie|chikki|cake|cheesecake|ice cream|kheer|halwa|kulfi|jalebi|ladoo|waffle|donut|dessert|sweet"), ("salad", r"salad|bowl|sprout"), ("bread", r"paratha|naan|roti\b|kulcha|bhature"), ("thali", r"thali"),
    ("handheld", r"burger|sandwich|wrap|kathi|shawarma|\btaco|burrito|vada pav"), ("pizza", r"pizza"), ("fried", r"fries\b|nacho|nugget|wing|cheese ball|garlic bread"),
    ("drink", r"milkshake|juice|coffee|\btea\b|latte|soda|mojito|smoothie|lassi|lagoon|coke|cola|pepsi|sprite|fanta|limca|drink|beverage"), ("sea", r"fish|prawn|crab|seafood"),
]
# What to look for when a dish is not sold, by family. These are words that search understands.
_LOOK = {"biryani": ["biryani", "rice"], "rice": ["rice"], "plain rice": ["rice"], "wok": ["noodles", "fried rice"], "curry": ["curry"], "chinese": ["chinese", "noodles"], "south": ["south indian", "dosa"], "chaat": ["street food", "chaat"], "sweet": ["dessert"], "salad": ["salad"], "bread": ["bread"], "thali": ["thali"],
         "handheld": ["burger", "wrap", "roll"], "pizza": ["pizza"], "fried": ["fries"], "drink": ["beverages"], "sea": ["seafood"]}


@lru_cache(maxsize=4096)
def _traits(text: str) -> tuple[frozenset, str, bool]:
    w = words(base(text))
    joined = " ".join(w)
    families = frozenset(k for k, p in _FAMILY if re.search(rf"\b(?:{p})", joined))  # from the start of a word: there is no latte in "platter"
    main = "sea" if set(w) & _SEA else next((p for p in ("chicken", "mutton", "paneer", "egg") if p in w), "")
    if "josh" in w:
        main = "mutton"
    return families, main, bool(set(w) & MEAT) or main == "mutton"


def likeness(asked: str, name: str, diet: str | None = None) -> int:
    """How alike two dishes are; 0 means no. A meat dish is never offered in place of one without meat."""
    fa, pa, meat = _traits(asked)
    fb, pb, _ = _traits(name)
    if "combo" in words(name) and "combo" not in words(asked) and "(" not in name:
        return 0  # a meal deal is not a kind of drink
    if not meat and diet in ("nonveg", "egg") and not (diet == "egg" and "sweet" in fa) and pa != "egg":
        return 0
    if (pa == "sea") != (pb == "sea") and (pa == "sea" or meat):
        return 0
    shared, same = len(fa & fb), bool(pa) and pa == pb
    if shared:
        return 2 + 2 * same + shared + len(set(words(asked)) & set(words(base(name))))  # mango milkshake: a mango smoothie before an iced tea
    if "biryani" in fa and "rice" in fb:
        return 1  # where nobody makes biryani, another rice dish is the nearest thing
    # Paneer in another form is still close. Biryani is a meal of its own, so other meats only cross over between non-rice dishes.
    # A burger or a pizza is about its form, so the same meat in a curry is no substitute.
    return 1 if same and not fa & {"handheld", "pizza", "fried", "drink", "sweet"} and (pa == "paneer" or not {"biryani", "rice"} & (fa | fb)) else 0


def closest(asked: str, dishes: Iterable[tuple[str, str | None]]) -> dict[tuple[str, str | None], int]:
    """Only the dishes really alike. The weakest sort, sharing just an ingredient, counts only when there is nothing better."""
    score = {d: likeness(asked, *d) for d in dishes}
    least = 2 if any(n >= 2 for n in score.values()) else 1
    return {d: n for d, n in score.items() if n >= least}


def look_for(asked: str) -> list[str]:
    """Searches that can turn up something alike: the main ingredient, then the kind of dish. Empty when we don't know the food."""
    families, main, _ = _traits(asked)
    out = [{"sea": "seafood"}.get(main, main)] if main else []
    for k, _ in _FAMILY:
        if k in families:
            out += _LOOK[k]
    return list(dict.fromkeys(x for x in out if x))[:3]
