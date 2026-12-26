from __future__ import annotations

import asyncio
import contextlib
import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import make_url, text
from sqlalchemy.exc import OperationalError

from .api import accounts, commerce, discover, evaluation, genie
from .config import get_settings
from .db import session_scope
from .errors import DomainError
from .mcp_server import build_mcp
from .services import activity, orders
from .website import Website

log = logging.getLogger("twiggy")


def _tick() -> int:
    with session_scope() as s:
        return orders.advance_all(s)


async def _simulator(interval: float) -> None:
    """Moves orders along. While the database is away it says so once, waits longer between tries, and catches up afterwards:
    each stage has a fixed time, so no order loses its place."""
    wait, away = interval, False
    while True:
        try:
            await run_in_threadpool(_tick)
            if away:
                log.warning("Database is back. The order simulator is running again.")
            wait, away = interval, False
        except OperationalError:
            if not away:
                url = make_url(get_settings().database_url)
                log.error("Cannot reach PostgreSQL at %s:%s. Orders are paused and nothing is lost. If it runs in Docker, open Docker Desktop, then: docker start twiggy-db", url.host, url.port)
            wait, away = min(wait * 2, 30.0), True
        except Exception:
            log.exception("simulator tick failed; retrying")
        await asyncio.sleep(wait)


def create_app() -> FastAPI:
    cfg = get_settings()
    logging.basicConfig(level=cfg.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    mcp, mcp_app = build_mcp()

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        async with mcp.session_manager.run():
            task = asyncio.create_task(_simulator(cfg.simulator_interval_seconds))
            try:
                yield
            finally:
                task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(title="Twiggy Genie API", version="1.0.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=cfg.cors_list, allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type", "Mcp-Protocol-Version", "Mcp-Session-Id"], expose_headers=["Mcp-Session-Id", "X-Request-Id"])

    @app.middleware("http")
    async def request_log(request: Request, call_next):
        rid, t = uuid.uuid4().hex[:12], time.perf_counter()
        request.state.rid = rid
        response = await call_next(request)
        response.headers["X-Request-Id"] = rid
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        if request.scope.get("website"):
            return response  # pictures and scripts would drown the API figures
        # Path only: query strings and headers can carry personal data or tokens.
        ms = (time.perf_counter() - t) * 1000
        route = request.scope.get("route")
        activity.api.add(request.method, "/mcp" if request.url.path.startswith("/mcp") else getattr(route, "path", None) or "(unknown path)", response.status_code, ms)
        log.info("%s %s %s %.0fms rid=%s", request.method, request.url.path, response.status_code, ms, rid)
        return response

    @app.exception_handler(DomainError)
    async def domain(_: Request, e: DomainError):
        return JSONResponse({"error": e.as_dict()}, e.status, headers={"WWW-Authenticate": "Bearer"} if e.status == 401 else None)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, e: RequestValidationError):
        fields = [{"field": ".".join(str(p) for p in x["loc"][1:]), "message": x["msg"].removeprefix("Value error, ")} for x in e.errors()]
        msg = "; ".join(f"{f['field']}: {f['message']}" if f["field"] else f["message"] for f in fields)
        return JSONResponse({"error": {"code": "INVALID_INPUT", "message": msg, "details": {"fields": fields}}}, 422)

    @app.exception_handler(Exception)
    async def crash(request: Request, e: Exception):
        log.exception("unhandled error rid=%s", getattr(request.state, "rid", "-"), exc_info=e)
        return JSONResponse({"error": {"code": "INTERNAL_ERROR", "message": "Something went wrong on our side.", "details": {}}}, 500)

    @app.get("/health", tags=["ops"])
    def health() -> dict:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["ops"])
    def ready():
        try:
            with session_scope() as s:
                n = s.execute(text("SELECT count(*) FROM restaurants")).scalar_one()
        except Exception:
            log.exception("readiness check failed")
            return JSONResponse({"status": "unavailable", "database": False}, 503)
        return {"status": "ready", "database": True, "restaurants": n}

    for r in (accounts.router, discover.router, commerce.router, genie.router, evaluation.router):
        app.include_router(r)
    # Last: only /mcp, its auth metadata and, with WEB_DIR, the website fall through to here.
    app.mount("/", Website(cfg.web_dir, mcp_app) if cfg.web_dir else mcp_app)
    return app


app = create_app()
