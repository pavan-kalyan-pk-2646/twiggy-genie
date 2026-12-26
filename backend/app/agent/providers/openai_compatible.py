"""Any endpoint that speaks the OpenAI chat-completions format: OpenAI, Gemini, Groq, OpenRouter, Ollama, vLLM and others."""
from __future__ import annotations

import json
import logging
import time
import uuid
from collections.abc import Generator, Iterator

import httpx

from .base import Event, ProviderError, TextDelta, ToolCall, Usage, patience

log = logging.getLogger("twiggy.llm")


class OpenAICompatible:
    name = "openai_compatible"

    def __init__(self, model: str, api_key: str, base_url: str, timeout: float, max_wait: float = 0, backup: str = ""):
        self.max_wait, self.backup = max_wait, backup if backup != model else ""
        self.model, self.key, self.url, self.timeout = model, api_key, (base_url or "https://api.openai.com/v1").rstrip("/"), timeout

    def _messages(self, system, messages):
        out = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "tool":
                out.append({"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]})
            elif m.get("tool_calls"):
                out.append({"role": "assistant", "content": m["content"] or None, "tool_calls": [
                    {"id": c.id, "type": "function", "function": {"name": c.name, "arguments": json.dumps(c.args)}, **c.extra} for c in m["tool_calls"]]})
            else:
                out.append({"role": m["role"], "content": m["content"]})
        return out

    def complete(self, system, messages, tools, state) -> Iterator[Event]:
        body = {"model": self.model, "messages": self._messages(system, messages), "stream": True, "stream_options": {"include_usage": True},
                "tools": [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["schema"]}} for t in tools]}
        headers = {"Authorization": f"Bearer {self.key}"} if self.key else {}
        for tried in range(100):
            body["model"] = self.model
            body.pop("reasoning_effort", None)
            if "gpt-oss" in self.model:
                body["reasoning_effort"] = "low"  # quicker, and it leaves more of a small token allowance for the answer
            wait = yield from self._ask(body, headers, tried)
            if wait is None:
                return
            time.sleep(wait)

    def _ask(self, body, headers, tried) -> Generator[Event, None, float | None]:
        """One request. Returns the seconds to wait before trying again, or None when it is answered."""
        calls: dict[int, dict] = {}
        try:
            with httpx.stream("POST", f"{self.url}/chat/completions", json=body, headers=headers, timeout=self.timeout) as r:
                if r.status_code >= 400:
                    r.read()
                    log.error("model endpoint returned %s: %s", r.status_code, r.text[:500])
                    if r.status_code in (413, 429) and self.backup:
                        log.warning("%s is over its limit, asking %s", self.model, self.backup)
                        self.model, self.backup = self.backup, ""  # for the rest of this reply
                        return 0
                    if (wait := patience(r.status_code, r.headers.get("retry-after"), r.text, tried, self.max_wait)) is not None:
                        return wait
                    if r.status_code in (413, 429):
                        raise ProviderError("The language model has reached its usage limit for now. Try again later.")
                    raise ProviderError(f"The language model rejected the request (HTTP {r.status_code}). Check LLM_MODEL, LLM_API_KEY and LLM_BASE_URL.")
                for line in r.iter_lines():
                    if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                        continue
                    chunk = json.loads(line[5:])
                    if u := chunk.get("usage"):
                        yield Usage(u.get("prompt_tokens") or 0, u.get("completion_tokens") or 0)
                    for choice in chunk.get("choices") or []:
                        delta = choice.get("delta") or {}
                        if delta.get("content"):
                            yield TextDelta(delta["content"])
                        for n, c in enumerate(delta.get("tool_calls") or []):
                            slot = calls.setdefault(c.get("index", n), {"id": "", "name": "", "args": "", "extra": {}})
                            fn = c.get("function") or {}
                            slot["id"] = c.get("id") or slot["id"]
                            slot["name"] = slot["name"] or fn.get("name") or ""
                            slot["args"] += fn.get("arguments") or ""
                            if c.get("extra_content"):
                                slot["extra"]["extra_content"] = c["extra_content"]
        except httpx.HTTPError as e:
            log.error("model endpoint unreachable: %r", e)
            raise ProviderError("The language model could not be reached. Try again in a moment.") from None
        for _, c in sorted(calls.items()):
            try:
                args = json.loads(c["args"] or "{}")
            except json.JSONDecodeError:
                args = {"_malformed": True}
            yield ToolCall(c["id"] or f"call_{uuid.uuid4().hex[:12]}", c["name"], args if isinstance(args, dict) else {"_malformed": True}, c["extra"])
        return None
