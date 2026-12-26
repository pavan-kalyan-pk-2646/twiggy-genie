from __future__ import annotations

import threading
import time
from collections import deque
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..errors import DomainError
from ..models import User
from ..services.users import resolve_token

# scope="function" commits before the response is sent. By default FastAPI commits afterwards, and a client that follows up at once
# (register, then load the cart) could arrive before its own data was saved.
Db = Annotated[Session, Depends(get_db, scope="function")]
_bearer = HTTPBearer(auto_error=False)
Creds = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


def current_user(db: Db, creds: Creds) -> User:
    found = resolve_token(db, creds.credentials if creds else None)
    if not found:
        raise DomainError("UNAUTHENTICATED", "Sign in to continue.", 401)
    return found[0]


CurrentUser = Annotated[User, Depends(current_user)]


class RateLimiter:
    """Sliding window, in memory and per process. Put a shared limiter in front when running several workers."""

    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window: float = 60) -> None:
        t = time.monotonic()
        with self._lock:
            if len(self._hits) > 20_000:
                self._hits = {k: v for k, v in self._hits.items() if v and v[-1] > t - window}
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= t - window:
                q.popleft()
            if len(q) >= limit:
                raise DomainError("RATE_LIMITED", "Too many requests. Wait a minute and try again.", 429)
            q.append(t)

    def reset(self) -> None:
        self._hits.clear()


limiter = RateLimiter()


def client_ip(request: Request) -> str:
    """Only trust X-Forwarded-For entries added by our own proxies; anything further left is client-controlled."""
    n = get_settings().trusted_proxy_count
    if n > 0:
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(chain) >= n:
            return chain[-n]
    return request.client.host if request.client else "unknown"


def auth_limit(request: Request) -> None:
    limiter.check(f"auth:{client_ip(request)}", get_settings().auth_rate_limit_per_minute)


def eval_limit(request: Request) -> None:
    limiter.check(f"eval:{client_ip(request)}", get_settings().eval_rate_limit_per_minute)


def agent_limit(user: CurrentUser) -> None:
    limiter.check(f"agent:{user.id}", get_settings().agent_rate_limit_per_minute)
