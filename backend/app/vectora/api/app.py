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
from typing import Any

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from vectora import __version__
from vectora.api.errors import ApiError, install_handlers
from vectora.config import get_settings
from vectora.db.session import get_engine, get_session
from vectora.logging import configure_logging, get_logger, set_request_id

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
        if len(str(request.url)) > 2000:
            return JSONResponse(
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
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Cache-Control"] = "public, max-age=300"
        response.headers["X-Robots-Tag"] = "noindex"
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
    async def _root() -> dict[str, Any]:
        return {
            "name": "VECTORA",
            "tagline": "Engineering Intelligence from Health Data",
            "version": __version__,
            "docs": "/api/v1/docs",
            "openapi": "/api/v1/openapi.json",
            "notice": "Research and portfolio use only. Not clinical advice.",
        }

    return app


def pagination_meta(page: int, page_size: int, total: int) -> dict[str, int]:
    return {"page": page, "page_size": page_size, "total": total, "pages": max(1, -(-total // page_size))}


def require_pagination(page: int, page_size: int) -> tuple[int, int]:
    settings = get_settings()
    if page < 1:
        raise ApiError("VALIDATION_ERROR", "page must be >= 1")
    if page_size < 1 or page_size > settings.max_page_size:
        raise ApiError("VALIDATION_ERROR", f"page_size must be between 1 and {settings.max_page_size}")
    return page, page_size


SessionDep = Depends(get_session)

__all__ = ["AdminDep", "RateLimitDep", "SessionDep", "create_app", "pagination_meta", "require_pagination"]
