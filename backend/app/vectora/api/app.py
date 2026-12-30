"""FastAPI application factory.

Security/operational posture (A05/A07):
  * read-only public API; admin-only endpoints stay disabled unless a token is configured
  * request ids propagate to logs and responses
  * bounded query sizes (page size caps, parameter validation), rate limiting on
    analytics endpoints, security headers, CORS allow-list, no stack traces to clients
  * analytical code lives in services; handlers only validate and serialise
"""

from __future__ import annotations

import hmac
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response

from vectora import __version__
from vectora.api.errors import ApiError, install_handlers
from vectora.api.static import APP_CSP, frontend_response, frontend_root
from vectora.config import get_settings
from vectora.db.session import get_engine, get_session
from vectora.logging import configure_logging, get_logger, set_request_id
from vectora.schemas.api import Pagination

logger = get_logger("vectora.api")

_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)
RATE_LIMIT_PER_MINUTE = 60


def _rate_limited(key: str, limit: int = RATE_LIMIT_PER_MINUTE) -> bool:
    now = time.monotonic()
    bucket = _RATE_BUCKETS[key]
    while bucket and now - bucket[0] > 60:
        bucket.popleft()
    if len(bucket) >= limit:
        return True
    bucket.append(now)
    return False


async def rate_limit(request: Request) -> None:
    client = request.client.host if request.client else "unknown"
    if _rate_limited(f"{client}:{request.url.path}"):
        raise ApiError("RATE_LIMITED", "Too many requests; retry shortly.", status=429)


def require_admin(request: Request) -> None:
    settings = get_settings()
    if not settings.admin_token:
        raise ApiError("FORBIDDEN", "Administrative endpoints are disabled on this deployment.", status=403)
    supplied = request.headers.get("X-Admin-Token", "")
    if not supplied or not hmac.compare_digest(supplied, settings.admin_token):
        raise ApiError("UNAUTHORIZED", "Valid X-Admin-Token header required.", status=401)


AdminDep = Depends(require_admin)
RateLimitDep = Depends(rate_limit)


@asynccontextmanager
async def _lifespan(app: FastAPI):
    configure_logging()
    settings = get_settings()
    logger.info("api starting", extra={"status": f"{settings.environment} v{__version__}"})
    yield
    get_engine().dispose()


def create_app() -> FastAPI:
    from vectora.api.routes import analytics, catalog, exports, geography, health, observations

    settings = get_settings()
    configure_logging()
    app = FastAPI(
        title="VECTORA API",
        version=__version__,
        description=(
            "UK-first public-health analytics: England local-authority indicators (OHID Fingertips), "
            "ONS demographic context, Scotland/Wales coverage, World Bank international benchmarks, "
            "coverage/missingness, exploratory associations and strictly gated forecasts. "
            "Research and portfolio use only; not clinical advice; correlation is not causation."
        ),
        openapi_url="/api/v1/openapi.json",
        docs_url="/api/v1/docs",
        redoc_url=None,
        license_info={"name": "MIT (code); data under respective source licences (OGL v3 / CC BY 4.0)"},
    )
    install_handlers(app)
    # when a built frontend is deployed with the API it is served by this same process
    frontend = frontend_root(settings.frontend_dist)
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_methods=["GET", "OPTIONS"],
            allow_headers=["Content-Type", "X-Request-ID"],
            max_age=600,
        )

    @app.middleware("http")
    async def _request_context(request: Request, call_next):
        rid = set_request_id(request.headers.get("X-Request-ID") or None)
        request.state.request_id = rid
        if any(_has_control_chars(v) for v in request.query_params.values()):
            response = JSONResponse(
                status_code=422,
                content={
                    "error": {
                        "code": "VALIDATION_ERROR",
                        "message": "Control characters are not allowed in query parameters.",
                        "request_id": rid,
                        "details": None,
                    }
                },
            )
        elif len(str(request.url)) > 2000:
            response = JSONResponse(
                status_code=414,
                content={
                    "error": {
                        "code": "QUERY_TOO_LARGE",
                        "message": "Request URL too long",
                        "request_id": rid,
                        "details": None,
                    }
                },
            )
        else:
            try:
                response = await call_next(request)
            except Exception as exc:  # the catch-all handler sits outside this middleware
                logger.error("unhandled error", extra={"status": type(exc).__name__}, exc_info=exc)
                response = JSONResponse(
                    status_code=500,
                    content={
                        "error": {
                            "code": "INTERNAL_ERROR",
                            "message": "Internal error; the request id can be quoted to the maintainers.",
                            "request_id": rid,
                            "details": {"type": type(exc).__name__},
                        }
                    },
                )
        return _finalise(request, response, rid)

        return response

    for router in (
        health.router,
        catalog.router,
        geography.router,
        observations.router,
        analytics.router,
        exports.router,
    ):
        app.include_router(router, prefix="/api/v1")

    @app.get("/", include_in_schema=False)
    async def _root(request: Request) -> Response:
        # a deployed frontend takes over "/" for browsers; API clients still get the service record
        if frontend is not None and "text/html" in request.headers.get("accept", ""):
            return frontend_response(frontend, request)
        return JSONResponse(
            {
                "name": "VECTORA",
                "tagline": "Engineering Intelligence from Health Data",
                "version": __version__,
                "docs": "/api/v1/docs",
                "openapi": "/api/v1/openapi.json",
                "notice": "Research and portfolio use only. Not clinical advice.",
            }
        )

    if frontend is not None:
        logger.info("serving frontend build", extra={"status": str(frontend)})

        @app.get("/{path:path}", include_in_schema=False)
        async def _frontend(path: str, request: Request) -> Response:
            return frontend_response(frontend, request)

    return app


_CONTROL = {chr(c) for c in range(0x20)} | {"\x7f"}


def _has_control_chars(value: str) -> bool:
    # bound parameters keep SQL inert, but PostgreSQL rejects NUL in text and other
    # control characters have no legitimate use in identifiers: refuse them at the edge
    return any(ch in _CONTROL for ch in value)


def _finalise(request: Request, response: Response, rid: str) -> Response:
    """Security headers on every response, including errors raised in middleware."""
    response.headers["X-Request-ID"] = rid
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Robots-Tag"] = "noindex"
    content_type = response.headers.get("content-type", "")
    is_html = content_type.startswith("text/html")
    # errors and non-GET responses are never cached; successful GETs may be cached briefly
    if request.method == "GET" and 200 <= response.status_code < 300:
        if request.url.path.startswith("/assets/"):
            # content-hashed build files: cache for a year
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif is_html:
            response.headers["Cache-Control"] = "no-cache"
        else:
            response.headers["Cache-Control"] = "public, max-age=300"
    else:
        response.headers["Cache-Control"] = "no-store"
    if request.url.path.startswith("/api/v1/docs"):
        # interactive docs load the Swagger UI bundle from a CDN
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; script-src 'unsafe-inline' https://cdn.jsdelivr.net; "
            "style-src 'unsafe-inline' https://cdn.jsdelivr.net; img-src data: https://fastapi.tiangolo.com; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        )
    elif is_html:
        # the deployed application shell (no inline scripts; inline style attributes only)
        response.headers["Content-Security-Policy"] = APP_CSP
    else:
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    return response


def pagination_meta(page: int, page_size: int, total: int) -> Pagination:
    return Pagination(page=page, page_size=page_size, total=total, pages=max(1, -(-total // page_size)))


def require_pagination(page: int, page_size: int) -> tuple[int, int]:
    settings = get_settings()
    if page < 1:
        raise ApiError("VALIDATION_ERROR", "page must be >= 1")
    if page_size < 1 or page_size > settings.max_page_size:
        raise ApiError("VALIDATION_ERROR", f"page_size must be between 1 and {settings.max_page_size}")
    return page, page_size


SessionDep = Depends(get_session)

__all__ = ["AdminDep", "RateLimitDep", "SessionDep", "create_app", "pagination_meta", "require_pagination"]
