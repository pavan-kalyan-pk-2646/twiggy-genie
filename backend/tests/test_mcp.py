"""The MCP server over real HTTP, driven by the official SDK client."""
import socket
import threading
import time
from contextlib import asynccontextmanager

import anyio
import httpx
import pytest
import uvicorn

EIGHT = {"search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order", "place_order", "track_order", "cancel_order"}


@pytest.fixture(scope="module")
def base():
    from app.main import create_app
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(create_app(), host="127.0.0.1", port=port, log_level="warning"))
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    while not server.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    t.join(5)


def token(base, **kw):
    return httpx.post(f"{base}/api/eval/token", json={"diet": "nonveg", "allergens": [], "city": "Hyderabad", "budget": None, **kw}).json()["token"]


@asynccontextmanager
async def session(base, tok):
    from mcp.client.session import ClientSession
    from mcp.client.streamable_http import streamable_http_client
    from mcp.shared._httpx_utils import create_mcp_http_client
    async with create_mcp_http_client(headers={"Authorization": f"Bearer {tok}"}) as http:
        async with streamable_http_client(f"{base}/mcp", http_client=http) as streams:
            async with ClientSession(streams[0], streams[1]) as s:
                await s.initialize()
                yield s


def run(fn):
    return anyio.run(fn)


def test_exactly_the_eight_tools_with_schemas(base, world):
    async def go():
        async with session(base, token(base)) as s:
            return (await s.list_tools()).tools
    tools = run(go)
    assert {t.name for t in tools} == EIGHT and len(tools) == 8
    for t in tools:
        assert t.description and t.input_schema["type"] == "object" and t.output_schema["type"] == "object"
    by = {t.name: t for t in tools}
    assert by["place_order"].input_schema["required"] == ["confirmation_id"]
    assert by["search_restaurants"].input_schema["properties"]["query"]["description"]


def test_whole_order_over_mcp_and_shared_state_with_rest(base, world):
    tok = token(base, diet="veg", allergens=["peanuts"], budget=500)

    async def go():
        async with session(base, tok) as s:
            async def call(n, **a):
                r = await s.call_tool(n, a)
                assert not r.is_error, r.content
                return r.structured_content
            found = await call("search_restaurants", query="paneer")
            dish = found["restaurants"][0]["matching_dishes"][0]
            menu = await call("get_menu", restaurant_id=found["restaurants"][0]["restaurant_id"])
            assert "Peanut Chaat" not in [d["name"] for d in menu["dishes"]] and menu["hidden_for_safety"] > 0
            await call("add_to_cart", dish_id=dish["dish_id"], quantity=2)
            rest = httpx.get(f"{base}/api/cart", headers={"Authorization": f"Bearer {tok}"}).json()
            assert rest == await call("view_cart")  # one service layer, one cart
            p = await call("preview_order")
            o = await call("place_order", confirmation_id=p["confirmation_id"])
            assert (await call("track_order", order_id=o["code"]))["status"] == "PLACED"
            return await call("cancel_order", order_id=o["code"])
    assert run(go)["status"] == "CANCELLED"


def test_errors_come_back_as_tool_errors(base, world):
    async def go():
        async with session(base, token(base, diet="veg")) as s:
            out = []
            for n, a in [("add_to_cart", {"dish_id": str(world.d["Chicken Curry"])}), ("place_order", {"confirmation_id": "cnf_invented"}), ("preview_order", {}), ("add_to_cart", {"dish_id": "not-a-uuid"}), ("track_order", {})]:
                r = await s.call_tool(n, a)
                assert r.is_error
                out.append(r.content[0].text)
            return out
    a, b, c, d, e = run(go)
    assert "DIET_VIOLATION" in a and "CONFIRMATION_INVALID" in b and "EMPTY_CART" in c and "NOT_FOUND" in d and "not-a-uuid" in d and "NOT_FOUND" in e


def test_one_users_token_cannot_use_anothers_order_or_confirmation(base, world):
    a, b = token(base), token(base)

    async def mine():
        async with session(base, a) as s:
            await s.call_tool("add_to_cart", {"dish_id": str(world.d["Dal Tadka"])})
            p = (await s.call_tool("preview_order", {})).structured_content
            return p["confirmation_id"]
    cid = run(mine)

    async def theirs():
        async with session(base, b) as s:
            assert (await s.call_tool("view_cart", {})).structured_content["items"] == []
            return (await s.call_tool("place_order", {"confirmation_id": cid})).content[0].text
    assert "CONFIRMATION_INVALID" in run(theirs)


@pytest.mark.parametrize("header", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "Basic abc"}])
def test_requests_without_a_valid_token_get_401(base, header):
    r = httpx.post(f"{base}/mcp", headers={"Accept": "application/json, text/event-stream", **header}, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401


def test_revoked_token_stops_working(base, world):
    tok = token(base)
    httpx.post(f"{base}/api/auth/logout", headers={"Authorization": f"Bearer {tok}"})
    r = httpx.post(f"{base}/mcp", headers={"Accept": "application/json, text/event-stream", "Authorization": f"Bearer {tok}"}, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code == 401


def test_foreign_host_header_is_refused(base):
    r = httpx.post(f"{base}/mcp", headers={"Host": "evil.example", "Authorization": f"Bearer {token(base)}", "Accept": "application/json, text/event-stream"}, json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert r.status_code in (403, 421)
