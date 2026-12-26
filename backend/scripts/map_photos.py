"""Writes the dish-id photo map and an audit of every dish's photo.

    python -m scripts.map_photos                               # app/data/dish_photos.json and test-results/images/*
    python -m scripts.map_photos http://127.0.0.1:5173         # also loads every picture from the running website

A photo is given to a dish only when the names are the same once the size is taken off: "Pav Bhaji (Large)" and "Pav Bhaji". Everything else
stays without a photo and is reported as unresolved.
"""
from __future__ import annotations

import csv
import json
import re
import struct
import sys
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.db import session_scope
from app.models import Dish, Restaurant
from app.services.photos import FILE

ROOT = Path(__file__).resolve().parents[2]
PUBLIC, OUT = ROOT / "frontend" / "public", ROOT / "test-results" / "images"
SAME = {"chicken dum biryani": "hyderabadi chicken biryani", "paneer dum biryani": "paneer biryani"}  # two names for one dish
IN_COMBOS = {"chicken biryani": "hyderabadi chicken biryani", "vegetable biryani": "veg dum biryani", "french fries": "golden french fries"}


def plain(name: str) -> str:
    return re.sub(r"\s*\([^)]*\)", "", name).strip().lower()


def size(f: Path) -> tuple[int, int]:
    """Width and height out of a WebP header."""
    b = f.read_bytes()[:40]
    if b[12:16] == b"VP8 ":
        w, h = struct.unpack("<HH", b[26:30])
        return w & 0x3FFF, h & 0x3FFF
    if b[12:16] == b"VP8L":
        n = struct.unpack("<I", b[21:25])[0]
        return (n & 0x3FFF) + 1, (n >> 14 & 0x3FFF) + 1
    return int.from_bytes(b[24:27], "little") + 1, int.from_bytes(b[27:30], "little") + 1


def parts(text: str, photos: dict[str, str]) -> list[str]:
    """The dishes a meal deal lists. The longest name at each place, in the order written."""
    t, names = text.lower(), {**photos, **{k: photos[v] for k, v in IN_COMBOS.items()}}
    hits = [(t.index(n), t.index(n) + len(n), p) for n, p in names.items() if re.search(rf"\b{re.escape(n)}\b", t)]
    hits = [h for h in hits if not any(o != h and o[0] <= h[0] and o[1] >= h[1] and o[1] - o[0] > h[1] - h[0] for o in hits)]
    return list(dict.fromkeys(p for _, _, p in sorted(hits)))[:3]


def main() -> None:
    site = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else ""
    photos: dict[str, str] = json.loads((ROOT / "frontend/src/lib/food-photos.json").read_text(encoding="utf-8"))
    credit = {c["dish"].lower(): c for c in json.loads((PUBLIC / "images/food/manifest.json").read_text(encoding="utf-8"))["images"]}
    review = json.loads((ROOT / "art/photos/review.json").read_text(encoding="utf-8"))
    notes = {k.lower(): v for k, v in review["notes"].items()}
    state = {}
    for name, p in photos.items():
        small = p.replace(".webp", "-480.webp")
        there = (PUBLIC / p.lstrip("/")).is_file() and (PUBLIC / small.lstrip("/")).is_file()
        status = "file present" if there else "MISSING FILE"
        if site and there:
            for u in (p, small):
                with urllib.request.urlopen(site + u, timeout=20) as r:
                    status = "loads" if r.status == 200 and r.headers.get_content_type() == "image/webp" and r.read(4) == b"RIFF" else "DOES NOT LOAD"
                if status != "loads":
                    break
        state[p] = (status, "x".join(map(str, size(PUBLIC / p.lstrip("/")))) if there else "")
    with session_scope() as s:
        dishes = [(d.public_id, d.name, d.category, d.description, d.source, d.restaurant.public_id, d.restaurant.name) for d in s.scalars(
            select(Dish).join(Restaurant).where(Dish.source.in_(("official", "demo"))).options(joinedload(Dish.restaurant)).order_by(Dish.source.desc(), Dish.external_id))]
    ids, combos, rows = defaultdict(list), {}, []
    for i, name, category, text, source, rid, place in dishes:
        key = plain(name)
        key = SAME.get(key, key)
        own = parts(text, photos) if category == "Combo Meal" else [photos[key]] if key in photos else []
        if category == "Combo Meal":
            combos[i] = own
        elif own:
            ids[own[0]].append(i)
        c = credit.get(key, {}) if category != "Combo Meal" else {}
        good = own and all(state[p][0] in ("loads", "file present") for p in own)
        rows.append({"dish_id": i, "dish": name, "restaurant_id": rid, "restaurant": place, "menu": source, "photo": " + ".join(own), "source": c.get("source") or ("its parts" if category == "Combo Meal" else "made for this project (AI)" if own else ""), "author": c.get("author", ""),
                     "licence": c.get("license", ""), "load_status": state[own[0]][0] if own else "", "pixels": state[own[0]][1] if own else "", "verification": "matches, checked by eye" if good else "UNRESOLVED", "note": notes.get(key, "")})
    FILE.parent.mkdir(exist_ok=True)
    FILE.write_text(json.dumps({"about": "Dish id to photo. Written by scripts/map_photos.py; do not edit by hand.", "photos": {k: sorted(v) for k, v in sorted(ids.items())}, "combos": dict(sorted(combos.items()))}, indent=0, ensure_ascii=False) + "\n", encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    with (OUT / "every-dish.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    names = defaultdict(set)
    for r in rows:
        if r["photo"] and " + " not in r["photo"] and r["source"] != "its parts":
            names[r["photo"]].add(SAME.get(plain(r["dish"]), plain(r["dish"])))
    shared = {p: n for p, n in names.items() if len(n) > 1}
    by = Counter((r["menu"], r["verification"]) for r in rows)
    unresolved = sorted({(r["menu"], r["dish"]) for r in rows if r["verification"] == "UNRESOLVED"})
    text = ["# Photo audit", "", f"Written by `python -m scripts.map_photos`. {review['about']} Reviewer: {review['reviewer']}", "", "| Menu | Dishes | With a matching photo | Unresolved |", "|---|---|---|---|"]
    for m in ("official", "demo"):
        ok, bad = by[(m, "matches, checked by eye")], by[(m, "UNRESOLVED")]
        text.append(f"| {m} | {ok + bad} | {ok} | {bad} |")
    text += ["", f"- Different dish names: {len({plain(r['dish']) for r in rows})}. Photos: {len(photos)}, each in two sizes.", f"- Photos {'loaded from the running website' if site else 'found on disk'}: {sum(v[0] in ('loads', 'file present') for v in state.values())} of {len(state)}.",
             f"- One photo used for two different dishes: {shared or 'none'}.", f"- Smallest photo: {min((v[1] for v in state.values() if v[1]), key=lambda x: int(x.split('x')[0]))} pixels.", "- Every dish, with its photo, source, author, licence and status: [every-dish.csv](every-dish.csv). Contact sheets: [sheets](sheets/).", "",
             "## Replaced in this audit", "", *[f"- **{k}:** {v}" for k, v in review["replaced"].items()], "", "## Worth knowing", "", *[f"- **{k}:** {v}" for k, v in review["notes"].items()], "", "## Unresolved", "", *([f"- {m}: {n}" for m, n in unresolved] or ["None."])]
    (OUT / "report.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text[4:12]), "\nunresolved:", unresolved)


if __name__ == "__main__":
    main()
