"""Optional hosting of the built single-page application (frontend/dist) from the API process.

Enabled with VECTORA_FRONTEND_DIST. Rules:
  * only regular files inside that directory are ever served (resolved path must stay within it)
  * hashed build assets under /assets/ are immutable; the HTML shell is never cached
  * a request under /api that matches no route receives the API's JSON 404, never the shell
  * any other unknown path from a browser (Accept: text/html) receives the shell, so
    client-side routes such as /explore load directly
The API's own JSON responses are untouched; the shell gets a CSP that fits the production build
(external module scripts from 'self'; inline style attributes are used by the chart library).
"""

from __future__ import annotations

from pathlib import Path

from fastapi import Request
from fastapi.responses import FileResponse, JSONResponse, Response

APP_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
    "form-action 'self'"
)

MEDIA_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".webmanifest": "application/manifest+json",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".svg": "image/svg+xml",
    ".txt": "text/plain; charset=utf-8",
}


def frontend_root(dist: str | None) -> Path | None:
    """The directory to serve, or None when the frontend is not deployed with this process."""
    if not dist:
        return None
    root = Path(dist).resolve()
    return root if (root / "index.html").is_file() else None


def resolve_static(root: Path, request_path: str) -> Path | None:
    """File inside root for a URL path, or None when missing or outside the directory."""
    relative = request_path.lstrip("/")
    candidate = (root / (relative or "index.html")).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


def _wants_html(request: Request) -> bool:
    accept = request.headers.get("accept", "")
    return "text/html" in accept


def _not_found(request: Request, message: str) -> JSONResponse:
    rid = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=404,
        content={"error": {"code": "NOT_FOUND", "message": message, "request_id": rid, "details": None}},
    )


def frontend_response(root: Path, request: Request) -> Response:
    """Serve a built file, the shell for a client-side route, or the API's JSON 404."""
    path = request.url.path
    if request.method not in ("GET", "HEAD"):
        return JSONResponse(
            status_code=405,
            content={
                "error": {
                    "code": "METHOD_NOT_ALLOWED",
                    "message": "GET only",
                    "request_id": getattr(request.state, "request_id", None),
                    "details": None,
                }
            },
            headers={"Allow": "GET, HEAD"},
        )
    file = resolve_static(root, path)
    if file is not None:
        media = MEDIA_TYPES.get(file.suffix.lower())
        headers = {"X-Content-Type-Options": "nosniff"}
        if file.name == "index.html" or file.suffix == ".html":
            headers["Cache-Control"] = "no-cache"
        return FileResponse(file, media_type=media, headers=headers)
    if path == "/api" or path.startswith("/api/"):
        return _not_found(request, "Unknown API path.")
    if _wants_html(request):
        return FileResponse(
            root / "index.html",
            media_type=MEDIA_TYPES[".html"],
            headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"},
        )
    return _not_found(request, "Not found.")


__all__ = ["APP_CSP", "MEDIA_TYPES", "frontend_response", "frontend_root", "resolve_static"]
