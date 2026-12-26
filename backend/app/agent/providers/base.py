"""Provider-neutral model interface. Messages use one internal shape; each adapter translates it."""
from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class ToolCall:
    id: str
    name: str
    args: dict[str, Any]
    extra: dict[str, Any] = field(default_factory=dict)  # provider data that must be echoed back


@dataclass
class Phase:
    """A step of thinking that really happened between tools, such as comparing the dishes that were just read."""
    name: str
    summary: str


@dataclass
class TextDelta:
    text: str


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0


class ProviderError(Exception):
    """Safe to show to the customer."""


WAITS = 3


def patience(status: int, retry_after: str | None, body: str, tried: int, limit: float) -> float | None:
    """Seconds to wait before asking the model again, or None to give up. Covers short rate limits, passing server trouble and a garbled tool call."""
    if tried >= WAITS:
        return None
    if status == 400 and "tool_use_failed" in body:
        return 0
    if status == 429:
        try:
            wait = float(retry_after or 2 ** tried)
        except ValueError:
            wait = 2.0 ** tried
        return wait if wait <= limit else None
    return min(limit, 1 + tried) if status in (500, 502, 503, 529) else None


Event = TextDelta | ToolCall | Usage | Phase


class Provider(Protocol):
    name: str
    model: str

    def complete(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], state: dict[str, Any]) -> Iterator[Event]:
        """messages: {"role": "user"|"assistant"|"tool", "content": str, "tool_calls": [ToolCall], "tool_call_id": str, "name": str}"""
        ...
