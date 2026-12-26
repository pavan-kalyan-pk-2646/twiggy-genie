"""Serves the built website from the API process, so one host gives the site, the API and /mcp one address. Off unless WEB_DIR is set."""
from __future__ import annotations

from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.middleware.gzip import GZipMiddleware
from starlette.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

# These belong to the server. An unknown one is a 404, never the website's page.
SERVER = ("api", "mcp", "health", ".well-known")
# A missing file in one of these is a 404 too, so a browser never reads HTML as a script or a picture.
FILES = ("assets", "food", "images", "scene", "models", "textures", "audio")
COMPRESS = {"", ".html", ".js", ".css", ".svg", ".glb", ".json"}

# Keep in step with frontend/nginx.conf.template.
HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), geolocation=(self), microphone=(self)",
    "Content-Security-Policy": "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
                               "img-src 'self' data: blob: https://tile.openstreetmap.org; font-src 'self' data:; connect-src 'self' blob: data:; "
                               "frame-ancestors 'none'; base-uri 'self'; form-action 'self'",
}


class _Pages(StaticFiles):
    async def get_response(self, path: str, scope: Scope):
        first = path.replace("\\", "/").split("/")[0]
        try:
            response = await super().get_response(path, scope)
        except HTTPException as e:
            if e.status_code != 404 or first in FILES:
                raise
            first, response = "", await super().get_response("index.html", scope)  # the website reads the address itself
        response.headers.update(HEADERS)
        response.headers["Cache-Control"] = ("public, max-age=31536000, immutable" if first == "assets"
                                             else "public, max-age=604800" if first in FILES else "no-cache")
        return response


class Website:
    """Pages for a browser, everything else to the app behind it."""

    def __init__(self, folder: str, behind: ASGIApp) -> None:
        if not (Path(folder) / "index.html").is_file():
            raise RuntimeError(f"WEB_DIR has no index.html: {folder}. Build the website first (npm run build).")
        self.behind, self.pages = behind, _Pages(directory=folder, html=True)
        self.compressed = GZipMiddleware(self.pages)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if scope["type"] != "http" or scope["method"] not in ("GET", "HEAD") or path.split("/")[1:2] and path.split("/")[1] in SERVER:
            return await self.behind(scope, receive, send)
        scope["website"] = True
        await (self.compressed if Path(path).suffix in COMPRESS else self.pages)(scope, receive, send)
