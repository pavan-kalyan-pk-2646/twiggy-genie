"""Model adapters against a local HTTP server that speaks each wire format. No real model is called."""
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from app.agent.providers.anthropic import Anthropic
from app.agent.providers.base import ProviderError, TextDelta, ToolCall, Usage
from app.agent.providers.openai_compatible import OpenAICompatible

TOOLS = [{"name": "view_cart", "description": "d", "schema": {"type": "object", "properties": {}}}]
MSGS = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "", "tool_calls": [ToolCall("a", "view_cart", {}, {"extra_content": {"sig": 1}}), ToolCall("b", "view_cart", {})]},
        {"role": "tool", "tool_call_id": "a", "name": "view_cart", "content": "{}"}, {"role": "tool", "tool_call_id": "b", "name": "view_cart", "content": "{}"}]


@pytest.fixture
def endpoint():
    box = {}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            box["body"] = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            box["headers"] = dict(self.headers)
            self.send_response(box.get("status", 200))
            self.end_headers()
            for line in box.get("lines", []):
                self.wfile.write(f"data: {line if isinstance(line, str) else json.dumps(line)}\n\n".encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    box["url"] = f"http://127.0.0.1:{srv.server_port}"
    yield box
    srv.shutdown()


def test_openai_format(endpoint):
    call = lambda i, **f: {"choices": [{"delta": {"tool_calls": [{"index": i, **f}]}}]}  # noqa: E731
    endpoint["lines"] = [{"choices": [{"delta": {"content": "Let me "}}]}, {"choices": [{"delta": {"content": "look."}}]}, call(0, id="x", function={"name": "view_cart", "arguments": '{"a"'}),
                         call(0, function={"arguments": ": 1}"}), {"choices": [], "usage": {"prompt_tokens": 7, "completion_tokens": 3}}, "[DONE]"]
    out = list(OpenAICompatible("m", "secret", endpoint["url"], 5).complete("sys", MSGS, TOOLS, {}))
    assert out == [TextDelta("Let me "), TextDelta("look."), Usage(7, 3), ToolCall("x", "view_cart", {"a": 1})]
    sent = endpoint["body"]["messages"]
    assert [m["role"] for m in sent] == ["system", "user", "assistant", "tool", "tool"] and sent[2]["tool_calls"][0]["extra_content"] == {"sig": 1}
    assert endpoint["headers"]["Authorization"] == "Bearer secret"


def test_anthropic_format(endpoint):
    endpoint["lines"] = [{"type": "message_start", "message": {"usage": {"input_tokens": 9}}}, {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
                         {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Hi"}},
                         {"type": "content_block_start", "index": 1, "content_block": {"type": "tool_use", "id": "t", "name": "view_cart", "input": {}}},
                         {"type": "content_block_delta", "index": 1, "delta": {"type": "input_json_delta", "partial_json": '{"q": 2}'}}, {"type": "message_delta", "usage": {"output_tokens": 4}}]
    out = list(Anthropic("m", "k", endpoint["url"], 5).complete("sys", MSGS, TOOLS, {}))
    assert out == [Usage(9, 0), TextDelta("Hi"), Usage(0, 4), ToolCall("t", "view_cart", {"q": 2})]
    assert [m["role"] for m in endpoint["body"]["messages"]] == ["user", "assistant", "user"] and len(endpoint["body"]["messages"][2]["content"]) == 2


@pytest.mark.parametrize("cls", [OpenAICompatible, Anthropic])
def test_failures_become_friendly_errors(cls, endpoint):
    endpoint["status"] = 401
    with pytest.raises(ProviderError, match="401"):
        list(cls("m", "bad", endpoint["url"], 5).complete("s", MSGS, TOOLS, {}))
    with pytest.raises(ProviderError, match="could not be reached"):
        list(cls("m", "k", "http://127.0.0.1:9", 2).complete("s", MSGS, TOOLS, {}))


def answer(text):
    return [{"choices": [{"delta": {"content": text}}]}, "[DONE]"]


@pytest.fixture
def scripted(monkeypatch):
    """A model endpoint that gives one prepared answer after another, and a Genie that uses it."""
    from app.config import get_settings
    box = {"script": [], "seen": []}

    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            box["seen"].append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            status, headers, body = box["script"].pop(0) if box["script"] else (500, {}, "nothing left")
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body.encode() if isinstance(body, str) else "".join(f"data: {x if isinstance(x, str) else json.dumps(x)}\n\n" for x in body).encode())

        def log_message(self, *a):
            pass

    srv = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    for k, v in {"llm_provider": "openai_compatible", "llm_model": "openai/gpt-oss-120b", "llm_api_key": "k", "llm_base_url": f"http://127.0.0.1:{srv.server_port}", "llm_max_wait_seconds": 1}.items():
        monkeypatch.setattr(get_settings(), k, v)
    yield box
    srv.shutdown()


def tool(name, **args):
    return [{"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1", "function": {"name": name, "arguments": json.dumps(args)}}]}}]}, "[DONE]"]


def test_a_short_limit_and_a_garbled_tool_call_are_tried_again(endpoint, scripted):
    from app.config import get_settings
    scripted["script"] = [(429, {"Retry-After": "0"}, "slow down"), (400, {}, '{"error": {"code": "tool_use_failed"}}'), (200, {}, answer("Hello"))]
    c = get_settings()
    assert list(OpenAICompatible(c.llm_model, "k", c.llm_base_url, 5, 1).complete("s", MSGS, TOOLS, {})) == [TextDelta("Hello")]
    assert len(scripted["seen"]) == 3 and scripted["seen"][0]["reasoning_effort"] == "low"


def test_a_second_model_is_asked_before_giving_up(endpoint, scripted):
    from app.config import get_settings
    scripted["script"] = [(429, {"Retry-After": "35"}, "tokens per minute"), (200, {}, answer("Hello from the second"))]
    c = get_settings()
    p = OpenAICompatible("openai/gpt-oss-120b", "k", c.llm_base_url, 5, 1, "openai/gpt-oss-20b")
    assert list(p.complete("s", MSGS, TOOLS, {})) == [TextDelta("Hello from the second")] and p.model == "openai/gpt-oss-20b"
    assert [b["model"] for b in scripted["seen"]] == ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]


def test_what_the_model_looked_at_is_cleared_when_the_planner_takes_over(world, customer, scripted):
    scripted["script"] = [(200, {}, tool("search_restaurants", query="curry")), (429, {"Retry-After": "3600"}, "limit")]
    r = customer().post("/api/genie/chat", json={"message": "I'm hungry"}).text
    events = [b.split("\n")[0][7:] for b in r.split("\n\n") if b]
    assert "reset" in events and "card" in events[:events.index("reset")] and "card" not in events[events.index("reset"):]


def test_a_model_over_its_limit_hands_over_to_the_planner_and_says_so(world, customer, scripted):
    from .test_agent import Chat
    scripted["script"] = [(429, {"Retry-After": "3600"}, "daily limit")]
    g = Chat(customer())
    said = g.say("add 2 dal tadka and 1 paneer tikka to my cart")
    assert g.cart() == {"Dal Tadka": 2, "Paneer Tikka": 1} and "Added" in said and len(scripted["seen"]) == 1


def test_a_reply_cut_off_after_the_cart_changed_ends_with_the_real_cart(world, customer, scripted):
    c = customer()
    dish = c.get("/api/dishes", params={"q": "dal tadka"}).json()["dishes"][0]["dish_id"]
    scripted["script"] = [(200, {}, tool("add_to_cart", dish_id=dish, quantity=1)), (429, {"Retry-After": "3600"}, "daily limit")]
    r = c.post("/api/genie/chat", json={"message": "add dal tadka to my cart"}).text
    said = next(json.loads(b.split("data: ", 1)[1])["text"] for b in r.split("\n\n") if b.startswith("event: done"))
    total = c.get("/api/cart").json()["totals"]["total"]
    assert "MODEL_UNAVAILABLE" not in r and "Done." in said and "Dal Tadka: 1 × ₹150" in said and f"{total:,.2f}".removesuffix(".00") in said
    assert [i["quantity"] for i in c.get("/api/cart").json()["items"]] == [1]   # added once, not again by the planner


def test_a_bill_cut_off_by_the_limit_still_asks_for_a_yes(world, customer, scripted):
    c = customer()
    dish = c.get("/api/dishes", params={"q": "dal tadka"}).json()["dishes"][0]["dish_id"]
    c.post("/api/cart/items", json={"dish_id": dish, "quantity": 1})
    scripted["script"] = [(200, {}, tool("preview_order")), (429, {"Retry-After": "3600"}, "limit")]
    r = c.post("/api/genie/chat", json={"message": "how much would it come to?"}).text
    assert "Do you confirm this order?" in r and c.get("/api/orders").json() == []


def test_the_cards_are_the_dishes_the_reply_recommends(world, customer, scripted):
    c = customer()
    scripted["script"] = [(200, {}, tool("search_restaurants", query="dal tadka")), (200, {}, tool("search_restaurants", query="paneer tikka")), (200, {}, answer("I'd pick the **Dal Tadka**. Shall I add it?"))]
    r = c.post("/api/genie/chat", json={"message": "something light"}).text
    last = next(json.loads(b.split("data: ", 1)[1])["cards"] for b in r.split("\n\n") if b.startswith("event: cards"))
    assert {d["name"] for card in last if card["type"] == "results" for x in card["data"]["restaurants"] for d in x["matching_dishes"]} == {"Dal Tadka"}


def test_a_total_the_model_made_up_is_followed_by_the_real_one(world, customer, scripted):
    c = customer()
    found = {d["name"]: d for q in ("dal tadka", "paneer tikka") for d in c.get("/api/dishes", params={"q": q}).json()["dishes"]}
    a, b = found["Dal Tadka"], found["Paneer Tikka"]
    scripted["script"] = [(200, {}, tool("get_menu", restaurant_id=a["restaurant_id"])), (200, {}, answer(f"Dal Tadka ₹{a['price']:g} and Paneer Tikka ₹{b['price']:g}. Total ₹{a['price'] + b['price']:g} + service fee ₹18."))]
    said = next(json.loads(x.split("data: ", 1)[1])["text"] for x in c.post("/api/genie/chat", json={"message": "something light"}).text.split("\n\n") if x.startswith("event: done"))
    for d in (a, b):
        c.post("/api/cart/items", json={"dish_id": d["dish_id"], "quantity": 1})
    real = c.get("/api/cart").json()["totals"]["total"]
    assert f"The exact bill for these is **₹{real:,.2f}".removesuffix(".00") in said


def test_the_model_reads_a_short_version_with_every_safety_fact(world, customer, scripted):
    c = customer(allergens=["peanuts"])
    place = c.get("/api/restaurants").json()["restaurants"][0]["restaurant_id"]
    scripted["script"] = [(200, {}, tool("get_menu", restaurant_id=place, include_unsafe=True)), (200, {}, answer("Here you are."))]
    c.post("/api/genie/chat", json={"message": "show me the menu"})
    sent = json.loads(scripted["seen"][1]["messages"][-1]["content"])["result"]
    full = c.get(f"/api/restaurants/{place}/menu").json()
    assert len(json.dumps(sent)) < len(json.dumps(full)) * 0.6 and "photos" not in json.dumps(sent)
    blocked = {d["dish_id"] for d in full["dishes"] if not d["safe_for_you"]}
    assert blocked <= {d["dish_id"] for d in sent["dishes"] if d.get("not_allowed_because")}
    assert all(d["price"] and d["name"] for d in sent["dishes"])
