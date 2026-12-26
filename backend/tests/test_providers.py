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
