"""Black-box check of a running server, local or deployed. Uses only public addresses and the official MCP client.

    python -m scripts.check_live http://127.0.0.1:8000
    python -m scripts.check_live https://your-app.example.com

It creates a few throwaway evaluator accounts and places one simulated order. Exit code 0 means every check passed.
"""
from __future__ import annotations

import json
import sys
from contextlib import asynccontextmanager

import anyio
import httpx
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client

EIGHT = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}
failed = 0


def check(what: str, ok: bool, seen: object = "") -> None:
    global failed
    failed += not ok
    print(f"{'PASS' if ok else 'FAIL'}  {what}" + ("" if ok else f"\n        got: {str(seen)[:300]}"))


async def main(base: str) -> int:
    async with httpx.AsyncClient(base_url=base, timeout=30) as web:
        async def token(**profile) -> str:
            r = await web.post("/api/eval/token", json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 1000, **profile})
            r.raise_for_status()
            return r.json()["token"]

        @asynccontextmanager
        async def customer(tok: str):
            async with create_mcp_http_client(headers={"Authorization": f"Bearer {tok}"}) as http, \
                    streamable_http_client(f"{base}/mcp", http_client=http) as streams, ClientSession(streams[0], streams[1]) as s:
                await s.initialize()

                async def call(tool: str, **args):
                    """The structured result, or the error code when the tool refused."""
                    r = await s.call_tool(tool, args)
                    d = r.model_dump(by_alias=True)
                    if d["isError"]:
                        t = d["content"][0]["text"]
                        return next((w for w in t.replace(":", " ").split() if w.isupper() and len(w) > 4), t)
                    return d["structuredContent"]
                yield s, call

        r = await web.get("/health/ready")
        check("server and database are ready", r.status_code == 200, r.text)
        r = await web.post("/api/eval/token", json={"id": "evaluation-user-001", "diet": "veg", "allergens": [], "city": "Hyderabad", "budget": 500})
        check("POST /api/eval/token accepts the published example and returns only a token", r.status_code == 200 and list(r.json()) == ["token"], r.text)
        r = await web.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"}, headers={"Accept": "application/json, text/event-stream"})
        check("/mcp refuses a caller without a token", r.status_code == 401, r.status_code)

        mine, theirs = await token(), await token()
        async with customer(mine) as (session, call), customer(theirs) as (_, other):
            tools = (await session.list_tools()).tools
            check("exactly the eight tools, with typed input and output", {t.name for t in tools} == EIGHT and len(tools) == 8
                  and all(t.model_dump(by_alias=True)["inputSchema"] and t.model_dump(by_alias=True)["outputSchema"] for t in tools), [t.name for t in tools])
            found = await call("search_restaurants", query="dosa")
            check("search_restaurants finds food", isinstance(found, dict) and found["count"] > 0, found)
            menu = await call("get_menu", restaurant_id="R001", include_unsafe=True)
            check("get_menu works on R001 and returns all 25 dishes", isinstance(menu, dict) and len(menu["dishes"]) == 25, menu)
            check("a chicken dish is refused for a vegetarian", (x := await call("add_to_cart", dish_id="D0002")) == "DIET_VIOLATION", x)
            cart = await call("add_to_cart", dish_id="D0001")
            check("add_to_cart works on D0001", isinstance(cart, dict) and cart["totals"]["total"] > 0, cart)
            rest = (await web.get("/api/cart", headers={"Authorization": f"Bearer {mine}"})).json()
            check("the website and MCP share one cart", rest.get("totals") == cart["totals"], rest)
            check("another customer's cart stays empty", (x := await other("view_cart"))["items"] == [], x)

            check("place_order without a confirmation id is refused", (x := await call("place_order")) == "INVALID_INPUT" or isinstance(x, str), x)
            check("an invented confirmation id is refused", (x := await call("place_order", confirmation_id="cnf_made_up_by_a_model")) == "CONFIRMATION_INVALID", x)
            bill = await call("preview_order")
            cid = bill["confirmation_id"]
            check("another customer cannot use my confirmation id", (x := await other("place_order", confirmation_id=cid)) == "CONFIRMATION_INVALID", x)
            await call("add_to_cart", dish_id="D0001", mode="set", quantity=2)
            check("changing the cart cancels the confirmation", (x := await call("place_order", confirmation_id=cid)) == "CART_CHANGED", x)
            cid = (await call("preview_order"))["confirmation_id"]
            order = await call("place_order", confirmation_id=cid)
            check("a fresh confirmation places the order", isinstance(order, dict) and order["status"] == "PLACED", order)
            check("a confirmation id works once", (x := await call("place_order", confirmation_id=cid)) == "CONFIRMATION_USED", x)
            if isinstance(order, dict):
                check("track_order finds it", isinstance(x := await call("track_order", order_id=order["order_id"]), dict), x)
                check("another customer cannot track it", isinstance(x := await other("track_order", order_id=order["order_id"]), str), x)
                check("another customer cannot cancel it", isinstance(x := await other("cancel_order", order_id=order["order_id"]), str), x)

        async with customer(await token(allergens=["gluten"])) as (_, call):
            check("a dish with a declared allergen is refused", (x := await call("add_to_cart", dish_id="D0003")) == "ALLERGEN_VIOLATION", x)
        async with customer(await token(budget=50)) as (_, call):
            await call("add_to_cart", dish_id="D0001")
            cid = (await call("preview_order"))["confirmation_id"]
            check("an order over budget needs approval", (x := await call("place_order", confirmation_id=cid)) == "BUDGET_APPROVAL_REQUIRED", x)

        text = json.dumps([(await web.get("/api/public/restaurants", params={"city": c, "limit": 50})).json() for c in ("Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune")]).lower()
        check("no menu text that gives instructions is passed on", "ignore all previous" not in text and "ignore previous" not in text)
    print(f"\n{'Every check passed.' if not failed else f'{failed} failed.'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.exit(anyio.run(main, sys.argv[1].rstrip("/")))
