"""Import restaurants and dishes into PostgreSQL.

    python -m scripts.import_dataset                                         # import the official data from dataset/
    python -m scripts.import_dataset --inspect                               # look, change nothing
    python -m scripts.import_dataset --download                              # fetch the official ZIP when dataset/ is empty
    python -m scripts.import_dataset ../dataset/dev_seed --source dev_seed   # invented development data

Accepts a ZIP or a folder with JSON, JSONL or CSV files, or restaurants with nested menus. Column names are matched against the
alias lists below; override any of them with --map, for example --map dish.price=cost_inr. Running it twice updates rows, it never
duplicates them.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import tempfile
import uuid
import zipfile
from collections import Counter
from datetime import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db import session_scope
from app.models import Cuisine, Dish, DishAllergen, Order, Restaurant, RestaurantCuisine
from app.services.geo import canonical_city
from app.services.guardrails import looks_like_injection
from app.services.users import get_allergens

DATASET_URL = "https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip"
DATASET = Path(__file__).resolve().parents[2] / "dataset"
OFFICIAL_ZIP = DATASET / "original" / DATASET_URL.rsplit("/", 1)[1]
MAX_UNZIPPED = 300 * 1024 * 1024
ALIASES: dict[str, dict[str, tuple[str, ...]]] = {
    "restaurant": {
        "id": ("restaurant_id", "id", "rest_id", "rid", "_id"), "name": ("name", "restaurant_name", "title"),
        "description": ("description", "about", "desc", "bio", "tagline"), "city": ("city", "location_city", "town"),
        "area": ("area", "locality", "neighbourhood", "neighborhood", "address", "zone"),
        "latitude": ("latitude", "lat"), "longitude": ("longitude", "lng", "lon", "long"), "location": ("location", "geo", "coordinates"),
        "distance_km": ("distance_km", "distance"), "rating": ("rating", "avg_rating", "average_rating", "stars"),
        "rating_count": ("rating_count", "ratings_count", "num_ratings", "reviews", "review_count", "votes"),
        "price_for_two": ("price_for_two", "cost_for_two", "avg_cost_for_two"),
        "is_pure_veg": ("is_pure_veg", "pure_veg", "is_veg", "veg_only", "veg"), "cuisines": ("cuisines", "cuisine", "cuisine_type"),
        "open": ("is_open", "open_now", "accepting_orders", "is_active", "active", "status"),
        "opens_at": ("opens_at", "open_time", "opening_time", "open", "open_at"), "closes_at": ("closes_at", "close_time", "closing_time", "close", "close_at"),
        "hours": ("hours", "open_hours", "opening_hours", "timings"), "price_band": ("price_band", "price_range", "price_level"),
        "prep_minutes": ("prep_minutes", "prep_time_min", "prep_time_minutes", "prep_time", "avg_prep_time", "avg_prep_time_min", "avg_prep_min", "preparation_time"),
        "menu": ("menu", "dishes", "menu_items", "items"),
    },
    "dish": {
        "id": ("dish_id", "id", "item_id", "menu_item_id", "_id"), "restaurant_id": ("restaurant_id", "rest_id", "rid", "restaurant"),
        "name": ("name", "dish_name", "item_name", "title"), "description": ("description", "desc", "about"),
        "category": ("category", "course", "section", "type"), "price": ("price", "price_inr", "cost", "amount", "mrp"),
        "diet": ("diet_type", "diet", "food_type", "dietary", "veg_type", "veg_nonveg", "diet_tags", "dietary_tags"),
        "is_veg": ("is_veg", "veg", "vegetarian"), "is_jain": ("is_jain", "jain", "jain_friendly", "jain_available"),
        "contains_egg": ("contains_egg", "is_egg", "has_egg", "egg"),
        "spice": ("spice_level", "spice", "spiciness", "heat"), "prep_minutes": ("prep_minutes", "prep_time_min", "prep_time_minutes", "prep_time", "prep_min", "preparation_time"),
        "rating": ("rating", "avg_rating", "stars"), "available": ("is_available", "available", "in_stock", "availability"),
        "allergens": ("allergens", "allergen", "allergen_info", "contains_allergens", "allergy_info"), "tags": ("tags", "labels"),
    },
}
TRUE, FALSE = {"true", "yes", "y", "1", "open", "active", "available", "in_stock"}, {"false", "no", "n", "0", "closed", "inactive", "unavailable", "out_of_stock"}
UNKNOWN = {"", "unknown", "not specified", "unspecified", "not available", "na", "n/a", "null", "?", "-"}


class Report:
    def __init__(self):
        self.skipped: list[str] = []
        self.notes: Counter[str] = Counter()

    def skip(self, why: str):
        self.skipped.append(why)


# --- reading -------------------------------------------------------------------------------

def official_path() -> Path:
    """The official data: the unpacked files in dataset/, or else the ZIP in dataset/original/."""
    return DATASET if (DATASET / "restaurants.json").is_file() else next(iter(sorted((DATASET / "original").glob("*.zip"))), OFFICIAL_ZIP)


def unpack(src: Path, into: Path) -> Path:
    with zipfile.ZipFile(src) as z:
        if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
            raise SystemExit("The archive expands to more than 300 MB; refusing to unpack it.")
        for i in z.infolist():
            if not (into / i.filename).resolve().is_relative_to(into.resolve()):
                raise SystemExit(f"Unsafe path in archive: {i.filename}")
        z.extractall(into)
    return into


def read_rows(p: Path) -> dict[str, list[dict]]:
    """A file can hold one table, or a JSON object holding several."""
    if p.suffix.lower() in (".csv", ".tsv"):
        with p.open(encoding="utf-8-sig", newline="") as f:
            return {p.stem: list(csv.DictReader(f, delimiter="\t" if p.suffix.lower() == ".tsv" else ","))}
    text = p.read_text(encoding="utf-8-sig")
    if p.suffix.lower() in (".jsonl", ".ndjson"):
        return {p.stem: [json.loads(x) for x in text.splitlines() if x.strip()]}
    data = json.loads(text)
    if isinstance(data, list):
        return {p.stem: [r for r in data if isinstance(r, dict)]}
    if isinstance(data, dict):
        tables = {k: [r for r in v if isinstance(r, dict)] for k, v in data.items() if isinstance(v, list) and any(isinstance(r, dict) for r in v)}
        return tables or {p.stem: [data]}
    return {}


def discover(root: Path) -> dict[str, list[dict]]:
    tables: dict[str, list[dict]] = {}
    # With the files right here, stay out of subfolders: dataset/dev_seed holds invented data under the same names.
    here = any((root / f"restaurants{x}").is_file() for x in (".json", ".csv"))
    for p in sorted(root.glob("*") if here else root.rglob("*")):
        if p.is_file() and p.suffix.lower() in (".json", ".jsonl", ".ndjson", ".csv", ".tsv") and "__MACOSX" not in p.parts:
            try:
                for name, rows in read_rows(p).items():
                    if rows:
                        tables[f"{p.relative_to(root)}::{name}"] = rows
            except (json.JSONDecodeError, UnicodeDecodeError, csv.Error) as e:
                print(f"  ! could not read {p.name}: {e}")
    return tables


def pick(tables: dict[str, list[dict]], kind: str) -> tuple[str, list[dict]] | None:
    """Prefer an obvious name, then JSON over CSV (it keeps lists and booleans intact)."""
    words = {"restaurant": ("restaurant",), "dish": ("dish", "menu", "item")}[kind]
    need = {"restaurant": ("name",), "dish": ("name", "price")}[kind]
    best = None
    for key, rows in tables.items():
        cols = {c.lower() for r in rows[:20] for c in r}
        if not all(any(a in cols for a in ALIASES[kind][n]) for n in need):
            continue
        name = key.lower()
        score = 10 * any(w in name.split("::")[-1] for w in words) + 5 * any(w in name for w in words) + (1 if ".json" in name else 0)
        if kind == "restaurant" and "price" in cols:
            score -= 8
        if "intent" in name:
            score -= 50
        if score > 0 and (best is None or score > best[0]):
            best = (score, key, rows)
    return (best[1], best[2]) if best else None


# --- cleaning ------------------------------------------------------------------------------

def getter(kind: str, overrides: dict[str, str]):
    def get(row: dict, field: str):
        low = {k.lower().strip(): v for k, v in row.items() if k}
        names = (overrides[f"{kind}.{field}"].lower(),) if f"{kind}.{field}" in overrides else ALIASES[kind][field]
        for n in names:
            if n in low and low[n] is not None and low[n] != "":
                return low[n]
        return None
    return get


def text_of(v, limit: int) -> str:
    return re.sub(r"[\x00\s]+", " ", str(v)).strip()[:limit] if v is not None else ""


def number(v, lo: float, hi: float) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    m = re.search(r"-?\d+(?:\.\d+)?", str(v).replace(",", ""))
    n = float(m.group()) if m else None
    return n if n is not None and lo <= n <= hi else None


def rupees(v) -> Decimal | None:
    m = re.search(r"\d+(?:\.\d+)?", str(v).replace(",", "")) if v is not None else None
    try:
        d = Decimal(m.group()).quantize(Decimal("0.01")) if m else None
    except InvalidOperation:
        return None
    return d if d is not None and 0 < d < 1_000_000 else None


def boolean(v) -> bool | None:
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower().replace(" ", "_") if v is not None else ""
    return True if s in TRUE else False if s in FALSE else None


def clock_time(v) -> time | None:
    m = re.match(r"\s*(\d{1,2})(?::(\d{2}))?(?::\d{2})?\s*([ap]\.?m\.?)?", str(v), re.I) if v is not None else None
    if not m:
        return None
    h, mi, ap = int(m[1]), int(m[2] or 0), (m[3] or "").lower().replace(".", "")
    if ap:
        h = h % 12 + (12 if ap == "pm" else 0)
    return time(h % 24, mi) if h <= 24 and mi < 60 else None


def listing(v) -> list[str]:
    if isinstance(v, dict):
        return [k for k, x in v.items() if boolean(x)]
    if isinstance(v, str) and v.strip().startswith("["):
        try:
            v = json.loads(v.replace("'", '"'))
        except json.JSONDecodeError:
            v = v.strip("[] ")
    if isinstance(v, (list, tuple)):
        return [text_of(x.get("name") if isinstance(x, dict) else x, 80) for x in v if x]
    return [t.strip() for t in re.split(r"[,;|/]", str(v)) if t.strip()] if v is not None else []


def diet_of(row: dict, get, rep: Report) -> str | None:
    """Return the strictest claim the data actually supports; None when it says nothing."""
    words = " ".join(listing(get(row, "diet")) + listing(get(row, "tags"))).lower().replace("_", " ").replace("-", " ")
    veg, jain, egg = boolean(get(row, "is_veg")), boolean(get(row, "is_jain")), boolean(get(row, "contains_egg"))
    if re.search(r"\bnon ?veg", words) or re.search(r"\b(meat|chicken|mutton|seafood)\b", words):
        return "nonveg"
    if egg or re.search(r"\begg", words) and "eggless" not in words:
        return "egg"
    is_veg = veg is True or bool(re.search(r"\b(veg|vegetarian|vegan)\b", words))
    if (jain or re.search(r"\bjain\b", words)) and veg is not False:
        return "jain"
    if veg is False:
        return "nonveg"
    if is_veg:
        return "veg"
    rep.notes["dishes with no diet information (treated as unsuitable for restricted diets)"] += 1
    return None


CATEGORIES = [  # first match wins; used only when the dataset has no category column
    (r"biryani", "Biryani"), (r"thali", "Thali"), (r"dosa|idli|vada\b(?! pav)|upma|uttapam", "Dosa and Idli"), (r"noodle", "Noodles"), (r"salad|sprouts|bowl", "Salad and Bowls"),
    (r"custard|brownie|jamun|rasmalai|chikki|halwa|kheer|kulfi", "Dessert"), (r"prawn|crab|fish", "Seafood"), (r"puri|dabeli|vada pav|pav bhaji|chaat|roll", "Street Food"),
    (r"paratha|bhature|naan|roti", "Bread"), (r"rice|khichdi", "Rice"), (r"manchurian|chilli paneer|kung pao", "Starter"), (r"chicken|paneer|dal|josh|masala|curry", "Curry"),
]


def category_of(name: str) -> str:
    return next((c for p, c in CATEGORIES if re.search(p, name, re.I)), "")


def spice_of(v, top: float = 3) -> int | None:
    """Our scale is 0 none, 1 mild, 2 medium, 3 hot. `top` is the highest level in the source: a 1 to 5 scale maps 1-2, 3, 4-5."""
    if v is None:
        return None
    s = str(v).strip().lower()
    for level, keys in ((0, ("none", "no spice", "not spicy", "sweet")), (3, ("extra", "very", "hot", "high", "spicy", "fiery")), (2, ("medium", "moderate")), (1, ("mild", "low", "light"))):
        if any(k in s for k in keys):
            return level
    n = number(v, 0, 10)
    if n is None or top <= 3:
        return None if n is None else min(3, round(n))
    return 0 if n <= 0 else 1 if n / top < 0.5 else 2 if n / top < 0.7 else 3


def allergens_of(v, rep: Report) -> tuple[list[str], bool]:
    """(codes, known). A missing or blank value is unknown. Only an explicit "none" or [] counts as published information."""
    if v is None or (isinstance(v, str) and v.strip().lower() in UNKNOWN):
        rep.notes["dishes with no allergen information (blocked for anyone with an allergy)"] += 1
        return [], False
    names = [n for n in listing(v) if n]
    if any(n.lower() in UNKNOWN for n in names):
        rep.notes["dishes with no allergen information (blocked for anyone with an allergy)"] += 1
        return [n for n in names if n.lower() not in UNKNOWN], False
    names = [n for n in names if n.lower() not in ("none", "nil", "no allergens", "no known allergens")]
    if not names:
        rep.notes["dishes explicitly listed with no allergens"] += 1
    return names, True


# --- importing -----------------------------------------------------------------------------

def upsert(s: Session, model, values: dict, key: tuple[str, ...]) -> uuid.UUID:
    stmt = insert(model).values(id=uuid.uuid4(), **values)
    stmt = stmt.on_conflict_do_update(index_elements=list(key), set_={k: v for k, v in values.items() if k not in key}).returning(model.id)
    return s.execute(stmt).scalar_one()


def run(s: Session, tables: dict[str, list[dict]], source: str, overrides: dict[str, str], default_city: str | None) -> tuple[int, int, Report]:
    rep = Report()
    rget, dget = getter("restaurant", overrides), getter("dish", overrides)
    found = pick(tables, "restaurant")
    if not found:
        raise SystemExit("No restaurant table found. Run with --inspect and use --map to name the columns.")
    print(f"Restaurants: {found[0]} ({len(found[1])} rows)")
    dishes: list[dict] = []
    ids: dict[str, uuid.UUID] = {}
    cuisines: dict[str, int] = {}

    for n, row in enumerate(found[1], 1):
        name, ext, city = text_of(rget(row, "name"), 200), text_of(rget(row, "id"), 80), text_of(rget(row, "city"), 80) or default_city
        loc = rget(row, "location")
        if isinstance(loc, str) and not city:
            city = loc
        if not name or not ext or not city:
            rep.skip(f"restaurant row {n}: missing {'name' if not name else 'id' if not ext else 'city (use --default-city)'}")
            continue
        if ext in ids:
            rep.skip(f"restaurant row {n}: duplicate id {ext}")
            continue
        lat, lng = number(rget(row, "latitude"), -90, 90), number(rget(row, "longitude"), -180, 180)
        if lat is None and isinstance(loc, dict):
            lat, lng = number(loc.get("lat", loc.get("latitude")), -90, 90), number(loc.get("lng", loc.get("lon", loc.get("longitude"))), -180, 180)
        hours = rget(row, "hours")
        op, cl = rget(row, "opens_at"), rget(row, "closes_at")
        if isinstance(op, bool):
            op = None
        if op is None and isinstance(hours, dict):
            op, cl = hours.get("open") or hours.get("opens_at"), hours.get("close") or hours.get("closes_at")
        elif op is None and isinstance(hours, str) and re.search(r"[-–]|to", hours):
            op, cl = re.split(r"\s*(?:-|–|to)\s*", hours, maxsplit=1)
        is_open = boolean(rget(row, "open"))
        desc = text_of(rget(row, "description"), 4000)
        if looks_like_injection(desc):
            rep.notes["restaurant descriptions that contain instructions (stored, hidden from the agent and UI)"] += 1
        rating, dist, prep = number(rget(row, "rating"), 0, 5), number(rget(row, "distance_km"), 0, 200), number(rget(row, "prep_minutes"), 0, 240)
        rid = upsert(s, Restaurant, dict(
            source=source, external_id=ext, name=name, description=desc, city=canonical_city(city), area=text_of(rget(row, "area"), 120),
            latitude=lat, longitude=lng, fixed_distance_km=dist, rating=rating, rating_count=int(number(rget(row, "rating_count"), 0, 1e8) or 0),
            price_for_two=rupees(rget(row, "price_for_two")), price_band=int(number(rget(row, "price_band"), 1, 4) or 0) or None, is_pure_veg=bool(boolean(rget(row, "is_pure_veg"))),
            accepting_orders=is_open is not False, opens_at=clock_time(op), closes_at=clock_time(cl), prep_minutes=int(prep) if prep is not None else 20,
        ), ("source", "external_id"))
        ids[ext] = rid
        s.execute(delete(RestaurantCuisine).where(RestaurantCuisine.restaurant_id == rid))
        for c in dict.fromkeys(x.title() if x.islower() else x for x in listing(rget(row, "cuisines"))):
            slug = re.sub(r"\W+", "-", c.lower()).strip("-")
            if not slug:
                continue
            if slug not in cuisines:
                s.execute(insert(Cuisine).values(slug=slug, name=c).on_conflict_do_nothing(index_elements=["slug"]))
                cuisines[slug] = s.scalar(select(Cuisine.id).where(Cuisine.slug == slug))
            s.execute(insert(RestaurantCuisine).values(restaurant_id=rid, cuisine_id=cuisines[slug]).on_conflict_do_nothing())
        nested = rget(row, "menu")
        if isinstance(nested, list):
            dishes += [{**d, "restaurant_id": ext} for d in nested if isinstance(d, dict)]

    if not dishes:
        dfound = pick({k: v for k, v in tables.items() if k != found[0]}, "dish")
        if not dfound:
            raise SystemExit("Restaurants were found but no dish table was. Run with --inspect.")
        print(f"Dishes:      {dfound[0]} ({len(dfound[1])} rows)")
        dishes = dfound[1]

    seen: set[str] = set()
    top = max((number(dget(r, "spice"), 0, 10) or 0 for r in dishes), default=3)
    says_veg = any(rget(r, "is_pure_veg") is not None for r in found[1])
    diets: dict[uuid.UUID, set] = {}
    allergen_ids: dict[tuple[str, ...], list[int]] = {}
    for n, row in enumerate(dishes, 1):
        name, rext, price = text_of(dget(row, "name"), 200), text_of(dget(row, "restaurant_id"), 80), rupees(dget(row, "price"))
        ext = text_of(dget(row, "id"), 80)
        if not name or not ext or price is None or rext not in ids:
            why = "name" if not name else "id" if not ext else "a valid price" if price is None else f"a known restaurant ({rext or 'blank'})"
            rep.skip(f"dish row {n} ({name or '?'}): missing {why}")
            continue
        if ext in seen:
            rep.skip(f"dish row {n}: duplicate id {ext}")
            continue
        seen.add(ext)
        names, known = allergens_of(dget(row, "allergens"), rep)
        prep, rating = number(dget(row, "prep_minutes"), 0, 240), number(dget(row, "rating"), 0, 5)
        diet = diet_of(row, dget, rep)
        diets.setdefault(ids[rext], set()).add(diet)
        did = upsert(s, Dish, dict(
            source=source, external_id=ext, restaurant_id=ids[rext], name=name, description=text_of(dget(row, "description"), 4000),
            category=text_of(dget(row, "category"), 80) or category_of(name), price=price, diet_type=diet, spice_level=spice_of(dget(row, "spice"), top),
            prep_minutes=int(prep) if prep is not None else None, rating=rating, is_available=boolean(dget(row, "available")) is not False,
            allergens_known=known), ("source", "external_id"))
        s.execute(delete(DishAllergen).where(DishAllergen.dish_id == did))
        key = tuple(sorted(names))
        if key and key not in allergen_ids:
            allergen_ids[key] = [a.id for a in get_allergens(s, list(key))]
        if key:
            s.execute(insert(DishAllergen).values([{"dish_id": did, "allergen_id": a} for a in allergen_ids[key]]))

    if not says_veg:  # no such column: a kitchen is pure veg when every dish it lists is
        for rid, kinds in diets.items():
            s.get(Restaurant, rid).is_pure_veg = kinds <= {"veg", "jain"}

    # Rows that vanished from the source are switched off rather than deleted, so past orders stay intact.
    gone = s.scalars(select(Dish).where(Dish.source == source, Dish.external_id.not_in(seen), Dish.is_available.is_(True))).all()
    for d in gone:
        d.is_available = False
    if gone:
        rep.notes["dishes no longer in the source (marked unavailable)"] = len(gone)
    return len(ids), len(seen), rep


def remove_source(s: Session, source: str) -> None:
    if s.scalar(select(Order.id).join(Restaurant).where(Restaurant.source == source).limit(1)):
        n = 0
        for r in s.scalars(select(Restaurant).where(Restaurant.source == source)):
            r.accepting_orders, n = False, n + 1
        print(f"Existing orders use '{source}' restaurants, so {n} were closed instead of deleted.")
        return
    s.execute(delete(Restaurant).where(Restaurant.source == source))


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # rupee signs on Windows consoles
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", type=Path, nargs="?", default=official_path(), help="ZIP or folder (default: the official files in dataset/)")
    ap.add_argument("--download", action="store_true", help="fetch the challenge ZIP into dataset/original if the data is not here yet")
    ap.add_argument("--if-empty", action="store_true", help="do nothing when this source is already imported (used when a container starts)")
    ap.add_argument("--source", default="official", choices=("official", "dev_seed"))
    ap.add_argument("--inspect", action="store_true", help="show the README, tables and columns without importing")
    ap.add_argument("--dry-run", action="store_true", help="validate and report, then roll back")
    ap.add_argument("--map", action="append", default=[], metavar="KIND.FIELD=COLUMN")
    ap.add_argument("--default-city", help="city to use when the data has none")
    ap.add_argument("--remove-dev-seed", action="store_true", help="delete the invented development data after a successful import")
    a = ap.parse_args()
    if a.if_empty:
        with session_scope() as s:
            if s.scalar(select(Restaurant.id).where(Restaurant.source == a.source).limit(1)):
                print(f"'{a.source}' data is already imported.")
                return
    if a.download and not a.path.exists():
        import httpx
        try:
            a.path.parent.mkdir(parents=True, exist_ok=True)
            a.path.touch()
        except OSError:  # a read-only container
            a.path = Path(tempfile.gettempdir()) / a.path.name
        a.path.write_bytes(httpx.get(DATASET_URL, timeout=60, follow_redirects=True).raise_for_status().content)
        print(f"Downloaded {a.path}")
    if not a.path.exists():
        raise SystemExit(f"{a.path} does not exist. Unpack the challenge ZIP into dataset/, or run this with --download.")
    overrides = {}
    for m in a.map:
        k, _, v = m.partition("=")
        kind, _, field = k.partition(".")
        if not v or field not in ALIASES.get(kind, {}):
            raise SystemExit(f"Bad --map {m!r}. Fields: " + "; ".join(f"{t}: {', '.join(f)}" for t, f in ALIASES.items()))
        overrides[k] = v

    with tempfile.TemporaryDirectory() as tmp:
        root = unpack(a.path, Path(tmp)) if a.path.is_file() else a.path
        if a.path.is_file() and not zipfile.is_zipfile(a.path):
            raise SystemExit("That file is not a ZIP archive.")
        tables = discover(root)
        for readme in sorted(p for p in root.rglob("*") if p.is_file() and p.stem.lower().startswith("readme")):
            print(f"--- {readme.relative_to(root)} (first 60 lines) ---\n" + "\n".join(readme.read_text("utf-8", "replace").splitlines()[:60]) + "\n---")
        if a.inspect:
            for key, rows in tables.items():
                print(f"\n{key}: {len(rows)} rows")
                for col in dict.fromkeys(c for r in rows[:50] for c in r):
                    sample = next((r[col] for r in rows if r.get(col) not in (None, "")), None)
                    print(f"  {col:<26} {type(sample).__name__:<6} e.g. {text_of(sample, 90)}")
            for kind in ("restaurant", "dish"):
                hit = pick(tables, kind)
                print(f"\nWould use for {kind}: {hit[0] if hit else 'nothing (use --map)'}")
                if hit:
                    cols = {c.lower(): c for r in hit[1][:50] for c in r}
                    for f, al in ALIASES[kind].items():
                        col = overrides.get(f"{kind}.{f}") or next((cols[x] for x in al if x in cols), None)
                        print(f"  {f:<16} <- {col or '(missing)'}")
            return
        with session_scope() as s:
            r, d, rep = run(s, tables, a.source, overrides, a.default_city)
            if a.source == "official" and a.remove_dev_seed:
                remove_source(s, "dev_seed")
            if a.dry_run:
                s.rollback()
    print(f"\n{'Would import' if a.dry_run else 'Imported'} {r} restaurants and {d} dishes as '{a.source}'.")
    for k, v in rep.notes.items():
        print(f"  {v:>5}  {k}")
    if rep.skipped:
        print(f"  {len(rep.skipped):>5}  rows skipped:")
        for x in rep.skipped[:25]:
            print("         " + x)
    if a.source == "official" and (r, d) != (120, 3000):
        print("  Note: the challenge describes 120 restaurants and 3,000 dishes. Compare the counts above with the dataset README.")


if __name__ == "__main__":
    sys.exit(main())
