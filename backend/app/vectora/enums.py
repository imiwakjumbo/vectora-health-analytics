"""Shared domain enumerations (StrEnum so values serialise as plain strings)."""

from __future__ import annotations

from enum import StrEnum


class ObservationStatus(StrEnum):
    observed = "observed"
    missing = "missing"  # source published no value
    suppressed = "suppressed"  # source withheld the value (small number / disclosure control)
    not_published = "not_published"  # source explicitly did not publish


class RetrievalStatus(StrEnum):
    ok = "ok"
    partial = "partial"
    failed = "failed"


class GeoType(StrEnum):
    nation = "nation"
    region = "region"
    upper_tier_la = "upper_tier_la"
    district = "district"
    world_country = "world_country"


class RunStatus(StrEnum):
    running = "running"
    succeeded = "succeeded"
    partial = "partial"
    failed = "failed"


class Severity(StrEnum):
    info = "info"
    warning = "warning"
    error = "error"


class ForecastDecision(StrEnum):
    promoted = "promoted"
    rejected = "rejected"
    ineligible = "ineligible"
