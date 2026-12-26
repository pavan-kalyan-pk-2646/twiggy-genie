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


Event = TextDelta | ToolCall | Usage | Phase


class Provider(Protocol):
    name: str
    model: str

    def complete(self, system: str, messages: list[dict[str, Any]], tools: list[dict[str, Any]], state: dict[str, Any]) -> Iterator[Event]:
        """messages: {"role": "user"|"assistant"|"tool", "content": str, "tool_calls": [ToolCall], "tool_call_id": str, "name": str}"""
        ...
