from __future__ import annotations

from typing import Any


class DomainError(Exception):
    """A business-rule failure that is safe to show to callers (REST, MCP and the agent)."""

    def __init__(self, code: str, message: str, status: int = 400, **details: Any):
        super().__init__(message)
        self.code, self.message, self.status, self.details = code, message, status, details

    def as_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "details": self.details}


def not_found(what: str) -> DomainError:
    return DomainError("NOT_FOUND", f"{what} was not found.", 404)
