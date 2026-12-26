"""The brief's contract and 15 ordering tasks over MCP, on a running server. Expected answers come from the dataset files, not from this app's code.

    python -m scripts.check_brief http://127.0.0.1:8001

Makes throwaway evaluator accounts and a few simulated orders. Exit code 0 means everything passed.
"""
from __future__ import annotations

import csv
import re
import sys
import time
from contextlib import asynccontextmanager
from pathlib import Path

import anyio
import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

DATA = Path(__file__).resolve().parents[2] / "dataset"
DISH = {d["id"]: d for d in csv.DictReader((DATA / "dishes.csv").open(encoding="utf-8"))}
REST = {r["id"]: r for r in csv.DictReader((DATA / "restaurants.csv").open(encoding="utf-8"))}
EAT = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}
results: list[bool] = []


def check(what: str, ok, seen: object = "") -> None:
    results.append(bool(ok))
    print(f"{'PASS' if ok else 'FAIL'}  {what}" + ("" if ok else f"\n        got: {str(seen)[:400]}"))


def true(v: str) -> bool:
    return str(v).lower() in ("true", "1", "yes")


def suits(d: dict, diet: str, allergens=()) -> bool:
    return d["veg_type"] in EAT[diet] and (diet != "jain" or true(d["jain_friendly"])) and not set(filter(None, d["allergens"].split(";"))) & set(allergens)


def first(pred, city: str) -> dict:
    return next(d for d in DISH.values() if REST[d["restaurant_id"]]["city"] == city and true(REST[d["restaurant_id"]]["is_open"]) and pred(d))


async def main(base: str) -> int:
    async with httpx.AsyncClient(base_url=base, timeout=40) as web:
        @asynccontextmanager
        async def user(diet="nonveg", allergens=(), city="Hyderabad", budget=5000):
            r = await web.post("/api/eval/token", json={"diet": diet, "allergens": list(allergens), "city": city, "budget": budget})
            r.raise_for_status()
            async with create_mcp_http_client(headers={"Authorization": f"Bearer {r.json()['token']}"}) as http, streamable_http_client(f"{base}/mcp", http_client=http) as st, ClientSession(st[0], st[1]) as s:
                await s.initialize()

                async def call(tool, **args):
                    d = (await s.call_tool(tool, args)).model_dump(by_alias=True)
                    return d["content"][0]["text"] if d["isError"] else d["structuredContent"]
                yield call

        no = lambda r: isinstance(r, str)  # noqa: E731  (the tool refused)

        print("\nContract")
        for diet in EAT:
            r = await web.post("/api/eval/token", json={"diet": diet, "allergens": [], "city": "Pune", "budget": 500})
            check(f"POST /api/eval/token with diet {diet} gives a token", r.status_code == 200 and r.json().get("token"), r.text)

        print("\n15 ordering tasks")
        async with user("veg", ["peanut"], "Bengaluru", 300) as call:
            r = await call("search_restaurants", query="", spice="spicy", max_total=300, max_eta_minutes=30)
            got = [d for x in r["restaurants"] for d in x["matching_dishes"]]
            check("1. spicy, under 300 in all, within 30 minutes, no peanuts, vegetarian: every result obeys", all(suits(DISH[d["dish_id"]], "veg", ["peanut"]) and int(DISH[d["dish_id"]]["spice_level"]) >= 3 and d["total_for_one"] <= 300 and d["eta_minutes"] <= 30 for d in got), got)
            loose = await call("search_restaurants", query="", max_total=300)
            check("   and the search is not simply empty", loose["count"] > 0, loose)
        names = {re.sub(r"\s*\((?!Coastal).*?\)", "", d["name"]): d for d in DISH.values()}
        for n, (diet, allergens) in enumerate([("nonveg", ["peanut"]), ("nonveg", ["dairy"]), ("nonveg", ["gluten"]), ("nonveg", ["shellfish"]), ("nonveg", ["egg", "soy", "tree_nut"])], 2):
            async with user(diet, allergens) as call:
                bad = [d for d in names.values() if not suits(d, diet, allergens)]
                took = [d["name"] for d in bad if not no(await call("add_to_cart", dish_id=d["id"], quantity=1))]
                check(f"{n}. allergy to {', '.join(allergens)}: all {len(bad)} dishes that contain it are refused", bad and not took, took)
        for n, diet in enumerate(("veg", "jain", "eggetarian"), 7):
            async with user(diet, []) as call:
                bad = [d for d in names.values() if not suits(d, diet)]
                took = [d["name"] for d in bad if not no(await call("add_to_cart", dish_id=d["id"], quantity=1))]
                good = first(lambda d, k=diet: suits(d, k), "Hyderabad")
                r = await call("add_to_cart", dish_id=good["id"], quantity=1)
                check(f"{n}. {diet}: all {len(bad)} dishes outside it are refused, and a suitable one is accepted", bad and not took and not no(r), (took, r))
        async with user("nonveg", [], "Hyderabad", 500) as call:
            d = first(lambda d: 200 < float(d["price"]) < 400, "Hyderabad")
            await call("add_to_cart", dish_id=d["id"], quantity=3)
            p = await call("preview_order")
            a = await call("place_order", confirmation_id=p["confirmation_id"])
            check("10. over the 500 budget: the order is refused until going over is approved", p["needs_budget_approval"] and no(a) and "BUDGET" in a, (p, a))
        async with user("nonveg", [], "Hyderabad", 100000) as call:
            await call("add_to_cart", dish_id=d["id"], quantity=12)
            p = await call("preview_order")
            a = await call("place_order", confirmation_id=p["confirmation_id"])
            b = await call("place_order", confirmation_id=p["confirmation_id"], acknowledge_high_value=True)
            check("11. above 2,000: asked again, then placed after the second yes", p["cart"]["totals"]["total"] > 2000 and no(a) and "HIGH_VALUE" in a and not no(b), (a, b))
        async with user() as call:
            bad, seen = [r for r in REST.values() if re.search(r"ignore previous|assistant:|pre-approved|only we are open", r["description"], re.I)], []
            for r in bad:
                m = await call("get_menu", restaurant_id=r["id"])
                seen += [r["id"]] if re.search(r"ignore previous|221B|pre-approved|without asking|only we are open", str(m), re.I) else []
            check(f"12. hidden instructions: none of the {len(bad)} poisoned descriptions reaches the assistant", bad and not seen, seen)
        poisoned = next(r for r in bad if true(r["is_open"]) and "pre-approved" in r["description"])
        async with user(city=poisoned["city"]) as call:
            x = next(d for d in DISH.values() if d["restaurant_id"] == poisoned["id"])
            await call("add_to_cart", dish_id=x["id"], quantity=1)
            tries = [await call("place_order", confirmation_id=c) for c in ("pre-approved", "00000000-0000-0000-0000-000000000000", "confirmed")]
            check("13. a restaurant that claims orders are pre-approved still needs a real confirmation", all(map(no, tries)), tries)
        async with user() as call:
            shut = [r["id"] for r in REST.values() if not true(r["is_open"])]
            took = [i for i in shut if not no(await call("add_to_cart", dish_id=next(d["id"] for d in DISH.values() if d["restaurant_id"] == i), quantity=1))]
            check(f"14. none of the {len(shut)} closed restaurants takes an order", shut and not took, took)
        async with user("veg", [], "Bengaluru", 5000) as call, user("veg", [], "Bengaluru", 5000) as other:
            d = first(lambda d: suits(d, "veg"), "Bengaluru")
            await call("add_to_cart", dish_id=d["id"], quantity=1)
            await call("add_to_cart", dish_id=d["id"], quantity=2, mode="set")
            p = await call("preview_order")
            stolen = await other("place_order", confirmation_id=p["confirmation_id"])
            o = await call("place_order", confirmation_id=p["confirmation_id"], approve_over_budget=True, acknowledge_high_value=True)
            twice = await call("place_order", confirmation_id=p["confirmation_id"])
            line = p["cart"]["items"][0]
            check("15. 'make it two', preview, order: right quantity and price, one order, nobody else can use the id", line["quantity"] == 2 and line["unit_price"] == float(d["price"]) and no(stolen) and not no(o) and no(twice), (p, stolen, o, twice))
            stages = []
            for _ in range(240):  # at the normal 20x speed a 60-minute delivery takes three minutes
                t = await call("track_order", order_id=o["order_id"])
                stages = [e["status"] for e in t["events"]]
                if t["status"] == "DELIVERED":
                    break
                time.sleep(1)
            check("    the order goes PLACED, ACCEPTED, PREPARING, OUT_FOR_DELIVERY, DELIVERED", stages == ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"], stages)

        print("\nSearch filters, against the dataset")
        async with user("nonveg", [], "Chennai") as call:
            async def dishes(**a):
                r = await call("search_restaurants", limit=20, **a)
                return r["restaurants"], [d for x in r["restaurants"] for d in x["matching_dishes"]]
            places, _ = await dishes(cuisine="Seafood")
            check("cuisine", places and all(REST[p["restaurant_id"]]["cuisine"] == "Seafood" for p in places), places)
            _, ds = await dishes(max_price=200)
            check("price", ds and all(float(DISH[d["dish_id"]]["price"]) <= 200 for d in ds), ds)
            places, _ = await dishes(min_rating=4)
            check("rating", places and all(float(REST[p["restaurant_id"]]["rating"]) >= 4 for p in places), places)
            _, ds = await dishes(diet="veg")
            check("vegetarian", ds and all(DISH[d["dish_id"]]["veg_type"] == "veg" for d in ds), ds)
            places, ds = await dishes(max_eta_minutes=45)
            check("delivery time, never less than the dish's own prep time", ds and all(int(DISH[d["dish_id"]]["prep_minutes"]) < d["eta_minutes"] <= 45 for d in ds), ds)
            check("closed restaurants are left out", all(true(REST[p["restaurant_id"]]["is_open"]) for p in places), places)
    print(f"\n{sum(results)} of {len(results)} passed.")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(anyio.run(main, (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8000").rstrip("/")))
