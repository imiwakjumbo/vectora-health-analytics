"""API response schemas (Pydantic v2). Typed, documented, with examples for the
OpenAPI contract that the TypeScript client is generated/checked against."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ApiError(BaseModel):
    code: str = Field(description="Stable machine-readable error code")
    message: str = Field(description="Safe, actionable message (no stack traces, no secrets)")
    request_id: str
    details: dict[str, Any] | None = None


class ApiErrorEnvelope(BaseModel):
    error: ApiError


class Pagination(BaseModel):
    page: int = 1
    page_size: int
    total: int
    pages: int


class Paged(BaseModel):
    pagination: Pagination


class Health(BaseModel):
    status: Literal["ok"]
    service: str = "vectora-api"
    version: str
    environment: str


class Readiness(BaseModel):
    status: Literal["ok", "degraded"]
    service: str = "vectora-api"
    version: str
    environment: str
    database: dict[str, Any]
    checks: dict[str, Any]


class SourceOut(BaseModel):
    source_id: str
    code: str
    name: str
    publisher: str
    license_code: str
    license_url: str | None
    attribution_text: str
    terms_url: str | None
    adapter_version: str
    enabled: bool
    notes: str | None
    observation_count: int
    last_run: dict[str, Any] | None


class IndicatorOut(BaseModel):
    indicator_id: str
    version: int
    source_code: str
    source_indicator_code: str
    name: str
    short_name: str | None
    unit: str | None
    value_type: str | None
    definition: str | None
    denominator_note: str | None
    estimate_type: str | None
    year_type: str | None
    typical_period_range_years: int | None
    polarity: str | None
    ci_method: str | None
    domain: str | None
    topic: str | None
    nation_scope: str
    comparability_note: str | None
    license_note: str | None
    data_source_note: str | None
    dimensions: dict[str, list[Any]] | None = None
    coverage: list[dict[str, Any]] | None = None


class IndicatorList(Paged):
    items: list[IndicatorOut]


class GeographyOut(BaseModel):
    geo_code: str
    geo_name: str
    geo_type: str
    nation_code: str | None
    nation_name: str | None
    parent_geo_code: str | None
    boundary_vintage: str
    valid_from: str | None
    valid_to: str | None
    succeeded_by: str | None
    status: Literal["current", "terminated"]


class GeographyList(Paged):
    items: list[GeographyOut]


class GeographyDetail(BaseModel):
    geography: GeographyOut
    parents: list[GeographyOut]
    children: list[GeographyOut] | None
    hierarchy_note: str


class ObservationOut(BaseModel):
    observation_id: int
    snapshot_id: str
    indicator_id: str
    indicator_version: int
    geo_code: str
    nation_code: str
    sex: str
    age_group: str
    category_type: str
    category: str
    period_label: str
    period_start_year: int
    period_end_year: int
    period_range_years: int
    year_type: str
    value: float | None
    lower_ci_95: float | None
    upper_ci_95: float | None
    lower_ci_998: float | None
    upper_ci_998: float | None
    count: float | None
    denominator: float | None
    status: str
    value_note: str | None
    is_provisional: bool
    is_proxy: bool
    is_aggregated: bool
    has_caution_note: bool
    ci_missing: bool
    provenance: list[dict[str, Any]]


class ObservationList(Paged):
    items: list[ObservationOut]


class IngestionRunOut(BaseModel):
    run_id: str
    status: str
    dataset_ref: str | None
    adapter_version: str | None
    transformation_version: str | None
    code_version: str | None
    triggered_by: str | None
    started_at: str
    finished_at: str | None
    records_read: int | None
    records_loaded: int | None
    records_quarantined: int | None
    content_sha256: str | None
    raw_sha256: dict[str, str | None]
    superseded_snapshots: list[str]
    quarantine_reasons: dict[str, int]
    captures: int | None
    captures_failed: int | None
    error_message: str | None


class SnapshotOut(BaseModel):
    snapshot_id: str
    source_id: str
    dataset_ref: str
    request_url: str
    retrieved_at: str
    http_status: int | None
    raw_sha256: str | None
    byte_size: int | None
    content_type: str | None
    adapter_version: str
    page_count: int
    retrieval_status: str


class SnapshotList(Paged):
    items: list[SnapshotOut]


class CoverageOut(BaseModel):
    indicator_id: str
    geo_type: str
    nation_code: str
    period_range_years: int
    total_areas: int
    areas_with_data: int
    n_observed: int
    n_missing: int
    n_suppressed: int
    n_not_published: int
    first_period_start: int | None
    last_period_start: int | None
    n_periods: int
    matrix: dict[str, Any] | None = None  # {kind, periods, cells, rows} when requested


class FindingOut(BaseModel):
    check_code: str
    severity: str
    indicator_id: str | None
    geo_code: str | None
    affected_count: int
    detail: dict[str, Any] | None
    created_at: str


class ExportManifestOut(BaseModel):
    export_id: str
    export_type: str
    parameters: dict[str, Any]
    snapshot_refs: list[str] | None
    method_versions: dict[str, Any]
    software_version: str
    row_count: int
    content_sha256: str
    file_format: str
    generated_at: str
