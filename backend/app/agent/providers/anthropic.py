"""Anthropic Messages API adapter."""
from __future__ import annotations

import json
import logging
from collections.abc import Iterator

import httpx

from .base import Event, ProviderError, TextDelta, ToolCall, Usage

log = logging.getLogger("twiggy.llm")


class Anthropic:
    name = "anthropic"

    def __init__(self, model: str, api_key: str, base_url: str, timeout: float):
        self.model, self.key, self.url, self.timeout = model, api_key, (base_url or "https://api.anthropic.com").rstrip("/"), timeout

    @staticmethod
    def _messages(messages):
        out: list[dict] = []
        for m in messages:
            if m["role"] == "tool":
                role, blocks = "user", [{"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]}]
            else:
                role = m["role"]
                blocks = [{"type": "text", "text": m["content"]}] if m["content"] else []
                blocks += [{"type": "tool_use", "id": c.id, "name": c.name, "input": c.args} for c in m.get("tool_calls") or []]
            if not blocks:
                continue
            if out and out[-1]["role"] == role:  # roles must alternate; several tool results share one user turn
                out[-1]["content"] += blocks
            else:
                out.append({"role": role, "content": blocks})
        return out

    def complete(self, system, messages, tools, state) -> Iterator[Event]:
        body = {"model": self.model, "max_tokens": 2048, "system": system, "stream": True, "messages": self._messages(messages),
                "tools": [{"name": t["name"], "description": t["description"], "input_schema": t["schema"]} for t in tools]}
        blocks: dict[int, dict] = {}
        try:
            with httpx.stream("POST", f"{self.url}/v1/messages", json=body, timeout=self.timeout,
                              headers={"x-api-key": self.key, "anthropic-version": "2023-06-01"}) as r:
                if r.status_code >= 400:
                    r.read()
                    log.error("model endpoint returned %s: %s", r.status_code, r.text[:500])
                    raise ProviderError(f"The language model rejected the request (HTTP {r.status_code}). Check LLM_MODEL and LLM_API_KEY.")
                for line in r.iter_lines():
                    if not line.startswith("data:"):
                        continue
                    e = json.loads(line[5:])
                    kind = e.get("type")
                    if kind == "message_start":
                        yield Usage(e["message"]["usage"].get("input_tokens", 0), 0)
                    elif kind == "message_delta":
                        yield Usage(0, (e.get("usage") or {}).get("output_tokens", 0))
                    elif kind == "content_block_start" and e["content_block"]["type"] == "tool_use":
                        blocks[e["index"]] = {"id": e["content_block"]["id"], "name": e["content_block"]["name"], "json": ""}
                    elif kind == "content_block_delta":
                        d = e["delta"]
                        if d["type"] == "text_delta":
                            yield TextDelta(d["text"])
                        elif d["type"] == "input_json_delta" and e["index"] in blocks:
                            blocks[e["index"]]["json"] += d["partial_json"]
                    elif kind == "error":
                        log.error("model stream error: %s", e)
                        raise ProviderError("The language model stopped with an error. Try again in a moment.")
        except httpx.HTTPError as e:
            log.error("model endpoint unreachable: %r", e)
            raise ProviderError("The language model could not be reached. Try again in a moment.") from None
        for _, b in sorted(blocks.items()):
            try:
                args = json.loads(b["json"] or "{}")
            except json.JSONDecodeError:
                args = {"_malformed": True}
            yield ToolCall(b["id"], b["name"], args)
