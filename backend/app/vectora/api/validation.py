"""Shared request validation rules.

Indicator ids are 'SOURCE:code' (e.g. OHID_FINGERTIPS:90366); the same pattern is
applied to query strings and path parameters so a malformed id is always a 422
and a well-formed unknown id is always a 404.
"""

from __future__ import annotations

import re

from fastapi import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from vectora.api.errors import ApiError
from vectora.db.models import Geography

INDICATOR_PATTERN = r"^[A-Z_]+:[A-Za-z0-9_.\-]+$"
INDICATOR_ID_RE = re.compile(INDICATOR_PATTERN)
NATION_PATTERN = r"^[EWSN]9\d{7}$"

IndicatorPath = Path(pattern=INDICATOR_PATTERN, description="Indicator id: 'SOURCE:code', e.g. OHID_FINGERTIPS:90366")


def is_indicator_id(value: str) -> bool:
    return INDICATOR_ID_RE.match(value or "") is not None


def require_known_geographies(session: Session, codes: list[str]) -> list[str]:
    """Geography codes must exist in the register: an unknown code is a 422 (validation),
    a well-formed code without data is a 404 (handled by each service)."""
    known = set(session.execute(select(Geography.geo_code).where(Geography.geo_code.in_(codes))).scalars().all())
    unknown = [c for c in codes if c not in known]
    if unknown:
        raise ApiError(
            "VALIDATION_ERROR",
            f"Unknown geography code(s): {unknown[:5]}",
            details={"unknown": unknown[:20]},
        )
    return codes
