"""Checks every record of the official dataset, compares it with the database, and reports photo coverage. Changes nothing.

    python -m scripts.audit_dataset                 # print
    python -m scripts.audit_dataset --write         # also save docs/DATASET_REPORT.md
"""
from __future__ import annotations

import csv
import json
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db import session_scope
from app.models import Dish, Restaurant
from app.services.guardrails import looks_like_injection, normalise_allergens
from scripts.import_dataset import DATASET

ROOT = Path(__file__).resolve().parents[2]
VEG = {"veg", "egg", "nonveg"}


def load(name: str) -> list[dict]:
    return json.loads((DATASET / f"{name}.json").read_text("utf-8"))


def doubles(values) -> list:
    return [v for v, n in Counter(values).items() if n > 1]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    R, D, I = load("restaurants"), load("dishes"), load("intents")
    ids = {r["id"] for r in R}
    bad_r = [r["id"] for r in R if not r["name"] or not 1 <= r["rating"] <= 5 or not (6 < r["lat"] < 38 and 68 < r["lng"] < 98) or r["price_band"] not in (1, 2, 3, 4)]
    bad_d = [d["id"] for d in D if not d["name"] or d["price"] <= 0 or d["veg_type"] not in VEG or not 0 <= d["spice_level"] <= 5 or d["prep_minutes"] <= 0 or not isinstance(d["allergens"], list)
             or d["jain_friendly"] and d["veg_type"] != "veg"]
    orphans = [d["id"] for d in D if d["restaurant_id"] not in ids]
    with (DATASET / "dishes.csv").open(encoding="utf-8-sig", newline="") as f:
        csv_rows = {r["id"]: r for r in csv.DictReader(f)}
    csv_diff = [d["id"] for d in D if (c := csv_rows.get(d["id"])) is None or (c["restaurant_id"], c["name"], float(c["price"])) != (d["restaurant_id"], d["name"], float(d["price"]))]
    with session_scope() as s:
        db_r = {r.external_id: r for r in s.scalars(select(Restaurant).where(Restaurant.source == "official"))}
        db_d = {d.external_id: d for d in s.scalars(select(Dish).join(Restaurant).where(Restaurant.source == "official").options(selectinload(Dish.allergens), selectinload(Dish.restaurant)))}
        wrong_r = [r["id"] for r in R if (x := db_r.get(r["id"])) is None or (x.name, x.city, float(x.rating), x.latitude, x.longitude, x.accepting_orders) != (r["name"], r["city"], float(r["rating"]), r["lat"], r["lng"], r["is_open"])]
        wrong_d = []
        for d in D:
            x = db_d.get(d["id"])
            kind = "jain" if d["jain_friendly"] and d["veg_type"] == "veg" else d["veg_type"]
            if x is None or (x.restaurant.external_id, x.name, float(x.price), x.diet_type, x.prep_minutes, float(x.rating), sorted(a.code for a in x.allergens)) != (
                    d["restaurant_id"], d["name"], float(d["price"]), kind, d["prep_minutes"], float(d["rating"]), normalise_allergens(d["allergens"])):
                wrong_d.append(d["id"])
        n_r, n_d = len(db_r), len(db_d)
    photos = json.loads((ROOT / "frontend/src/lib/food-photos.json").read_text("utf-8"))
    base = [re.sub(r"\s*\([^)]*\)", "", d["name"]).lower() for d in D]
    no_photo = Counter(b for b in base if b not in photos or not (ROOT / "frontend/public" / photos[b].lstrip("/")).is_file())
    rows = [
        ("Restaurants in the file / in the database", f"{len(R)} / {n_r}", len(R) == n_r == 120), ("Dishes in the file / in the database", f"{len(D)} / {n_d}", len(D) == n_d == 3000), ("Intents", str(len(I)), len(I) == 40),
        ("Duplicate restaurant ids", str(len(doubles(r["id"] for r in R))), not doubles(r["id"] for r in R)), ("Duplicate dish ids", str(len(doubles(d["id"] for d in D))), not doubles(d["id"] for d in D)),
        ("Dishes whose restaurant does not exist", str(len(orphans)), not orphans), ("Invalid restaurants (name, rating, coordinates, price band)", str(len(bad_r)), not bad_r), ("Invalid dishes (name, price, diet, spice, time, allergens)", str(len(bad_d)), not bad_d),
        ("Dishes that differ between JSON and CSV", str(len(csv_diff)), not csv_diff), ("Restaurants that differ between the file and the database", str(len(wrong_r)), not wrong_r), ("Dishes that differ between the file and the database", str(len(wrong_d)), not wrong_d),
        ("Dishes with a photograph of that dish", f"{len(D) - sum(no_photo.values())} of {len(D)} ({len(set(base)) - len(no_photo)} of {len(set(base))} names)", not no_photo),
        ("Photographs used for two different dish names", str(len(doubles(photos.values()))), not doubles(photos.values()))]
    per = Counter(d["restaurant_id"] for d in D)
    md = ["# Dataset report", "", f"Generated {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC by `python -m scripts.audit_dataset --write`.", "", "| Check | Found | Result |", "|---|---|---|", *[f"| {a} | {b} | {'PASS' if ok else 'FAIL'} |" for a, b, ok in rows], "",
          f"- Dishes per restaurant: {min(per.values())} to {max(per.values())}.", f"- Restaurants marked closed: {sum(not r['is_open'] for r in R)}. They never take orders.",
          f"- Restaurant descriptions that contain instructions: {sum(looks_like_injection(r['description']) for r in R)}. They are withheld from Genie, MCP clients and the site.",
          f"- Same restaurant, same dish name, more than once: {sum(n - 1 for n in Counter((d['restaurant_id'], d['name']) for d in D).values() if n > 1)} extra rows. The dataset gives each its own id and price, so all are kept.",
          f"- Dishes with spice level 0: {sum(d['spice_level'] == 0 for d in D)}. The dataset's README says 1 to 5; they are read as not spicy.",
          "- The dataset has no restaurant photographs and no offers, so the site shows none. A restaurant is pictured by a dish it serves."]
    print("\n".join(md))
    if "--write" in sys.argv:
        (ROOT / "docs/DATASET_REPORT.md").write_text("\n".join(md) + "\n", "utf-8", newline="\n")
    return 0 if all(ok for *_, ok in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
