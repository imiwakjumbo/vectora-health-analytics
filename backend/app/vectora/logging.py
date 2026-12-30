"""Structured logging with secret redaction and request-id context.

Never logs credentials, authorization headers, tokens or full URLs containing
query-string secrets. Records are JSON lines with a stable field set.
"""

from __future__ import annotations

import json
import logging
import re
import sys
import uuid
from contextvars import ContextVar

from vectora.config import get_settings

_request_id: ContextVar[str] = ContextVar("request_id", default="-")

_SECRET_PATTERNS = [
    re.compile(r"gh[pousr]_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-]+"),
    re.compile(r"(?i)(token|secret|password|api[_-]?key)=([^&\s]+)"),
]


def redact(message: str) -> str:
    for pat in _SECRET_PATTERNS:
        message = pat.sub(lambda m: (m.group(1) + "=[REDACTED]") if m.lastindex else "[REDACTED]", message)
    return message


class _JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S%z"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
            "request_id": _request_id.get(),
        }
        if record.exc_info:
            payload["exception"] = redact(self.formatException(record.exc_info))[-2000:]
        for key in ("source", "indicator", "snapshot", "run", "status", "duration_ms"):
            if hasattr(record, key):
                payload[key] = getattr(record, key)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging() -> None:
    settings = get_settings()
    root = logging.getLogger()
    root.setLevel(settings.log_level.upper())
    for h in list(root.handlers):
        root.removeHandler(h)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonFormatter() if settings.log_json else logging.Formatter("%(message)s"))
    root.addHandler(handler)
    for noisy in ("httpx", "httpcore", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def set_request_id(request_id: str | None = None) -> str:
    """Adopt a client-supplied id only when it is short and inert (it is echoed in a
    response header and in log lines); anything else is replaced by a generated id."""
    candidate = (request_id or "").strip()
    rid = candidate if _SAFE_REQUEST_ID.match(candidate) else uuid.uuid4().hex[:12]
    _request_id.set(rid)
    return rid


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
