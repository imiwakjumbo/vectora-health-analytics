"""API error model and exception handlers.

Every error is {"error": {code, message, request_id, details}} with a stable code,
a safe message (never a stack trace, never a secret) and actionable details.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from vectora.logging import get_logger, redact

logger = get_logger("vectora.api")

STATUS_BY_CODE = {
    "VALIDATION_ERROR": 422,
    "NOT_FOUND": 404,
    "NOT_COMPARABLE": 409,
    "INELIGIBLE_FORECAST": 422,
    "FORBIDDEN": 403,
    "UNAUTHORIZED": 401,
    "RATE_LIMITED": 429,
    "QUERY_TOO_LARGE": 422,
    "UNSUPPORTED_MEDIA_TYPE": 415,
    "INTERNAL_ERROR": 500,
    "METHOD_NOT_ALLOWED": 405,
    "SERVICE_UNAVAILABLE": 503,
}


class ApiError(Exception):
    def __init__(
        self, code: str, message: str, *, details: dict[str, Any] | None = None, status: int | None = None
    ) -> None:
        self.code = code
        self.message = message
        self.details = details
        self.status = status or STATUS_BY_CODE.get(code, 400)
        super().__init__(message)


def _envelope(request: Request, code: str, message: str, details: dict[str, Any] | None) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": redact(message),
            "request_id": getattr(request.state, "request_id", "-"),
            "details": details,
        }
    }


def install_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(status_code=exc.status, content=_envelope(request, exc.code, exc.message, exc.details))

    @app.exception_handler(StarletteHTTPException)
    async def _http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {
            404: "NOT_FOUND",
            405: "METHOD_NOT_ALLOWED",
            403: "FORBIDDEN",
            401: "UNAUTHORIZED",
            413: "QUERY_TOO_LARGE",
        }.get(exc.status_code, f"HTTP_{exc.status_code}")
        return JSONResponse(
            status_code=exc.status_code,
            content=_envelope(request, code, str(exc.detail), None),
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [{"field": ".".join(str(p) for p in e["loc"]), "message": e["msg"]} for e in exc.errors()][:20]
        first = details[0]["field"] if details else "request"
        return JSONResponse(
            status_code=422,
            content=_envelope(
                request, "VALIDATION_ERROR", f"Invalid or missing parameter: {first}", {"errors": details}
            ),
        )

    @app.exception_handler(LookupError)
    async def _lookup(request: Request, exc: LookupError) -> JSONResponse:
        return JSONResponse(status_code=404, content=_envelope(request, "NOT_FOUND", str(exc), None))

    @app.exception_handler(KeyError)
    async def _key(request: Request, exc: KeyError) -> JSONResponse:
        return JSONResponse(
            status_code=404,
            content=_envelope(request, "NOT_FOUND", f"Unknown identifier: {exc.args[0] if exc.args else ''}", None),
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        logger.error("unhandled error", extra={"status": type(exc).__name__}, exc_info=exc)
        return JSONResponse(
            status_code=500,
            content=_envelope(
                request,
                "INTERNAL_ERROR",
                "Internal error; the request id can be quoted to the maintainers.",
                {"type": type(exc).__name__},
            ),
        )
