"""Search accuracy over the official menus: every dish name in every city, misspelt names, other names, and dishes a city does not sell.

    EVAL_DATABASE_URL=postgresql://.../twiggy_eval python -m scripts.check_search [report-name]

Runs the three real paths: the search_restaurants tool, the website's dish search, and Genie. Expected answers are written here by hand or come
from the database, never from the search code. The database must hold the official dataset; it only gains evaluator accounts and chats.
"""
from __future__ import annotations

import json
import os
import re
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

URL = os.environ.get("EVAL_DATABASE_URL", "")
if "eval" not in URL.rsplit("/", 1)[-1]:
    sys.exit("Set EVAL_DATABASE_URL to a scratch database whose name contains 'eval'.")
os.environ.update(DATABASE_URL=URL, LLM_PROVIDER="offline", AGENT_RATE_LIMIT_PER_MINUTE="100000", EVAL_RATE_LIMIT_PER_MINUTE="100000", LOG_LEVEL="ERROR")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.db import session_scope  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Dish, Restaurant  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "test-results" / "search"
# What counts as a genuinely similar dish. Judged by hand from the 47 dish names.
KIN = [
    {"Paneer Butter Masala", "Kadai Paneer", "Chilli Paneer", "Paneer Biryani", "Paneer Tikka Salad", "Dal Makhani"},
    {"Butter Chicken", "Rogan Josh", "Chettinad Chicken", "Kung Pao Chicken", "Kadai Paneer"},
    {"Hyderabadi Chicken Biryani", "Mutton Biryani", "Egg Biryani", "Veg Dum Biryani", "Paneer Biryani"},
    {"Egg Fried Rice", "Schezwan Fried Rice", "Jeera Rice", "Lemon Rice", "Veg Hakka Noodles"},
    {"Veg Hakka Noodles", "Schezwan Fried Rice", "Veg Manchurian", "Chilli Paneer"},
    {"Kung Pao Chicken", "Chettinad Chicken", "Butter Chicken", "Grilled Chicken Bowl", "Chicken Kathi Roll", "Veg Manchurian"},
    {"Fish Fry", "Prawn Curry", "Crab Masala"},
    {"Masala Dosa", "Mysore Masala Dosa", "Idli Sambar", "Medu Vada", "Rava Upma"},
    {"Pani Puri", "Bhel Puri", "Dabeli", "Vada Pav", "Pav Bhaji", "Sprouts Chaat"},
    {"Gulab Jamun", "Rasmalai", "Fruit Custard", "Chocolate Brownie", "Peanut Chikki"},
    {"Quinoa Salad", "Paneer Tikka Salad", "Sprouts Chaat", "Grilled Chicken Bowl", "Millet Khichdi"},
    {"Aloo Paratha", "Chole Bhature", "Dal Makhani"}, {"Dal Makhani", "Jeera Rice", "Kadai Paneer", "Paneer Butter Masala", "Millet Khichdi"},
    {"Veg Thali", "Veg Thali (Coastal)"}, {"Rogan Josh", "Mutton Biryani"}, {"Aloo Paratha", "Pav Bhaji", "Vada Pav"}, {"Jeera Rice", "Lemon Rice", "Veg Dum Biryani"},
]
ALIASES = {"chicken dum biryani": "Hyderabadi Chicken Biryani", "chicken biryani": "Hyderabadi Chicken Biryani", "vegetable biryani": "Veg Dum Biryani", "prawn masala curry": "Prawn Curry", "paneer makhani": "Paneer Butter Masala",
           "chicken makhani": "Butter Chicken", "golgappa": "Pani Puri", "chana bhatura": "Chole Bhature", "idly sambhar": "Idli Sambar", "medu wada": "Medu Vada", "veg chowmein": "Veg Hakka Noodles", "szechuan fried rice": "Schezwan Fried Rice",
           "chilly paneer": "Chilli Paneer", "potato paratha": "Aloo Paratha", "ras malai": "Rasmalai", "karahi paneer": "Kadai Paneer", "veg fried rice": "Schezwan Fried Rice", "shrimp curry": "Prawn Curry", "crab curry": "Crab Masala", "lamb biryani": "Mutton Biryani", "daal makhni": "Dal Makhani"}
NOT_SOLD = ["sushi", "coke", "momos", "chicken burger", "mango milkshake", "tacos", "butter naan", "pasta alfredo"]


def plain(n: str) -> str:
    return n if n == "Veg Thali (Coastal)" else re.sub(r"\s*\([^)]*\)", "", n).strip()


def misspell(n: str) -> str:
    """The longest word, once with a letter missing: "Paneer Butter Masala" -> "Paneer Buter Masala" style."""
    w = max(n.split(), key=len)
    k = len(w) // 2
    return n.replace(w, w[:k] + w[k + 1:]).lower()


def menus() -> dict[str, set[str]]:
    sold: dict[str, set[str]] = defaultdict(set)
    with session_scope() as s:
        for city, name in s.execute(select(Restaurant.city, Dish.name).join(Dish, Dish.restaurant_id == Restaurant.id).where(Restaurant.source == "official", Restaurant.accepting_orders, Dish.is_available)):
            sold[city].add(plain(name))
    return sold


def check(city: str) -> list[dict]:
    sold = menus()
    names = sorted(set().union(*sold.values()))
    rows: list[dict] = []
    with TestClient(create_app()) as c:
        def ask(h, text):
            r = c.post("/api/genie/chat", headers=h, json={"message": text})
            return next(json.loads(b.split("data: ", 1)[1])["text"] for b in r.text.split("\n\n") if b.startswith("event: done"))

        for city in [city]:
            token = c.post("/api/eval/token", json={"id": f"search-{city.lower()}", "diet": "nonveg", "allergens": [], "city": city, "budget": 5000}).json()["token"]
            h = {"Authorization": f"Bearer {token}"}

            def site(q):
                return [plain(d["name"]) for d in c.get("/api/dishes", headers=h, params={"q": q}).json()["dishes"]]

            def tool(q):
                return [plain(d["name"]) for r in c.get("/api/restaurants", headers=h, params={"q": q}).json()["restaurants"] for d in r["matching_dishes"][:1]]

            def put(kind, path, q, want, got, ok):
                rows.append({"kind": kind, "path": path, "city": city, "query": q, "expected": want, "got": got[:3] if isinstance(got, list) else got[:400], "ok": bool(ok)})

            asked = [("exact", n, n) for n in sorted(sold[city])] + [("misspelt", misspell(n), n) for n in sorted(sold[city])] + [("other name", a, n) for a, n in ALIASES.items() if n in sold[city]]
            for kind, q, want in asked:
                for path, f in (("website", site), ("tool", tool)):
                    got = f(q)
                    put(kind, path, q, want, got, got and plain(got[0]) == plain(want).replace(" (Coastal)", "") or got and got[0] == want)
                if kind != "exact" or city in ("Hyderabad", "Delhi"):
                    said = ask({**h}, f"Find {q}")
                    offered = re.findall(r"\*\*([^*]+)\*\* from", said)
                    put(kind, "genie", f"Find {q}", want, said, offered and plain(offered[0]).split(" (")[0] == want.split(" (")[0])
            for q in [n for n in names if n not in sold[city]] + NOT_SOLD:
                kin = set().union(*[k for k in KIN if q in k]) if q in names else set()
                if q == "chicken burger":
                    kin = {"Chicken Kathi Roll", "Vada Pav"}
                if q.endswith("Biryani") and not any(n.endswith("Biryani") for n in sold[city]):
                    kin |= {"Egg Fried Rice", "Schezwan Fried Rice", "Jeera Rice", "Lemon Rice"} - ({"Egg Fried Rice"} if q in ("Veg Dum Biryani", "Paneer Biryani") else set())
                if q == "momos":
                    kin = {"Veg Manchurian", "Chilli Paneer", "Kung Pao Chicken", "Veg Hakka Noodles"}
                if q == "Millet Khichdi":
                    kin |= {"Jeera Rice", "Lemon Rice"}
                if q == "butter naan":
                    kin = {"Aloo Paratha", "Chole Bhature"}
                got = site(q)
                put("not sold here", "website", q, "nothing passed off as it", got, q not in got and all(g in kin for g in got))
                said = ask(h, f"Find {q}")
                offered = [plain(x) for x in re.findall(r"\*\*([^*]+)\*\* from", said)]
                honest = re.search(r"couldn't find|doesn't sell|isn't sold|not (?:available|sold)|no .*sells|don't have", said, re.I)
                put("not sold here", "genie", f"Find {q}", "says so; similar dishes only", said, honest and all(o in kin for o in offered))
    return rows


def main() -> None:
    sold = menus()
    names = sorted(set().union(*sold.values()))
    with ProcessPoolExecutor(3) as pool:  # three cities at a time
        rows = [r for part in pool.map(check, sorted(sold)) for r in part]
    by = defaultdict(lambda: [0, 0])
    for r in rows:
        by[(r["kind"], r["path"])][0] += r["ok"]
        by[(r["kind"], r["path"])][1] += 1
    good = sum(r["ok"] for r in rows)
    lines = ["# Search accuracy", "", f"Written by `python -m scripts.check_search`. {len(names)} dish names, {len(sold)} cities, {len(rows)} searches on the official dataset.", "", "| Search | Path | Right | Of |", "|---|---|---|---|"]
    lines += [f"| {k} | {p} | {a} | {b} |" for (k, p), (a, b) in by.items()] + [f"| **All** | | **{good}** | **{len(rows)}** |", "", "## Wrong answers", ""]
    lines += [f"- {r['city']}, {r['path']}, {r['kind']}: “{r['query']}”, expected {r['expected']}, got {r['got']}".replace("\n", " ") for r in rows if not r["ok"]] or ["None."]
    OUT.mkdir(parents=True, exist_ok=True)
    name = sys.argv[1] if len(sys.argv) > 1 else "accuracy"
    (OUT / f"{name}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (OUT / f"{name}.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("\n".join(lines[4: 4 + len(by) + 3]))


if __name__ == "__main__":
    main()
