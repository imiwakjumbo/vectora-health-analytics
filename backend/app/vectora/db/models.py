"""ORM models (SQLAlchemy 2.x declarative).

Design rules (A05/A08 + owner brief):
  * Stable integration keys are GSS/ISO codes, never free-text names.
  * Missing is NULL; a true zero is 0. The database enforces that a NULL value
    carries a non-'observed' status and vice versa.
  * Raw snapshots are immutable; every observation points at exactly one snapshot.
  * Indicator definitions are versioned; historical results never change silently.
"""
from __future__ import annotations

import enum
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum as SaEnum,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def gen_uuid() -> uuid.UUID:
    return uuid.uuid4()


class Base(DeclarativeBase):
    type_annotation_map = {
        dict[str, Any]: JSONB,
        list[str]: JSONB,
        list[dict[str, Any]]: JSONB,
        Decimal: Numeric,
        uuid.UUID: UUID(as_uuid=True),
    }


class GeoType(str, enum.Enum):
    nation = "nation"
    region = "region"
    upper_tier_la = "upper_tier_la"
    district = "district"
    world_country = "world_country"


class ObservationStatus(str, enum.Enum):
    observed = "observed"
    missing = "missing"  # source published no value
    suppressed = "suppressed"  # source withheld (small number / disclosure control)
    not_published = "not_published"  # source explicitly did not publish


class RunStatus(str, enum.Enum):
    running = "running"
    succeeded = "succeeded"
    partial = "partial"
    failed = "failed"


class Severity(str, enum.Enum):
    info = "info"
    warning = "warning"
    error = "error"


class Source(Base):
    """Source registry: publisher, terms, attribution and adapter identity."""

    __tablename__ = "source"
    source_id: Mapped[str] = mapped_column(String(48), primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    publisher: Mapped[str] = mapped_column(String(200), nullable=False)
    homepage_url: Mapped[str | None] = mapped_column(Text)
    api_base_url: Mapped[str | None] = mapped_column(Text)
    license_code: Mapped[str] = mapped_column(String(64), nullable=False)
    license_url: Mapped[str | None] = mapped_column(Text)
    attribution_text: Mapped[str] = mapped_column(Text, nullable=False)
    terms_url: Mapped[str | None] = mapped_column(Text)
    adapter_version: Mapped[str] = mapped_column(String(32), nullable=False)
    adapter_class: Mapped[str] = mapped_column(String(120), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=utcnow)

    snapshots: Mapped[list[SourceSnapshot]] = relationship(back_populates="source")


class Nation(Base):
    """The four UK nations plus the UK itself; the key is the GSS code."""

    __tablename__ = "nation"
    nation_code: Mapped[str] = mapped_column(String(9), primary_key=True)
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    is_uk_aggregate: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Geography(Base):
    """Geographic areas keyed by GSS code (UK) or ISO3 (international)."""

    __tablename__ = "geography"
    geo_code: Mapped[str] = mapped_column(String(12), primary_key=True)
    geo_name: Mapped[str] = mapped_column(String(200), nullable=False)
    geo_type: Mapped[GeoType] = mapped_column(SaEnum(GeoType, name="geo_type"), nullable=False)
    nation_code: Mapped[str | None] = mapped_column(ForeignKey("nation.nation_code"), index=True)
    parent_geo_code: Mapped[str | None] = mapped_column(ForeignKey("geography.geo_code"), index=True)
    boundary_vintage: Mapped[str] = mapped_column(String(64), nullable=False)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("source.source_id"))
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column("metadata")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    parent: Mapped[Geography | None] = relationship(remote_side="Geography.geo_code")
    __table_args__ = (Index("ix_geography_type_nation", "geo_type", "nation_code"),)


class GeoHierarchy(Base):
    """Parent/child links for a given boundary vintage (e.g. LA -> nation)."""

    __tablename__ = "geo_hierarchy"
    parent_geo_code: Mapped[str] = mapped_column(ForeignKey("geography.geo_code"), primary_key=True)
    child_geo_code: Mapped[str] = mapped_column(ForeignKey("geography.geo_code"), primary_key=True)
    hierarchy_type: Mapped[str] = mapped_column(String(32), primary_key=True, default="administrative")
    boundary_vintage: Mapped[str] = mapped_column(String(64), nullable=False)
    source_id: Mapped[str | None] = mapped_column(ForeignKey("source.source_id"))


class IndicatorVersion(Base):
    """Indicator definitions, versioned. (indicator_id, version) is the identity."""

    __tablename__ = "indicator_version"
    indicator_id: Mapped[str] = mapped_column(String(120), primary_key=True)  # e.g. OHID_FINGERTIPS:90366
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_code: Mapped[str] = mapped_column(String(64), nullable=False)
    source_indicator_code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(400), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(120))
    definition: Mapped[str | None] = mapped_column(Text)
    unit: Mapped[str | None] = mapped_column(String(64))
    value_type: Mapped[str | None] = mapped_column(String(64))
    denominator_note: Mapped[str | None] = mapped_column(Text)
    estimate_type: Mapped[str | None] = mapped_column(String(64))
    year_type: Mapped[str | None] = mapped_column(String(64))
    typical_period_range_years: Mapped[int | None] = mapped_column(Integer)
    polarity: Mapped[str | None] = mapped_column(String(32))
    ci_method: Mapped[str | None] = mapped_column(String(128))
    domain: Mapped[str | None] = mapped_column(String(128))
    topic: Mapped[str | None] = mapped_column(String(128))
    nation_scope: Mapped[str] = mapped_column(String(64), nullable=False, default="E92000001")
    comparability_note: Mapped[str | None] = mapped_column(Text)
    license_note: Mapped[str | None] = mapped_column(Text)
    data_source_note: Mapped[str | None] = mapped_column(Text)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column("metadata")
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    valid_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index("ix_indicator_version_source", "source_code", "version"),
        UniqueConstraint("source_code", "source_indicator_code", "version", name="uq_indicator_source_version"),
    )


class SourceSnapshot(Base):
    """Immutable raw capture: bytes, hash, headers, request URL, retrieval status."""

    __tablename__ = "source_snapshot"
    snapshot_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.source_id"), nullable=False, index=True)
    dataset_ref: Mapped[str] = mapped_column(String(200), nullable=False)
    request_url: Mapped[str] = mapped_column(Text, nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer)
    response_headers_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    raw_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    byte_size: Mapped[int | None] = mapped_column(BigInteger)
    content_type: Mapped[str | None] = mapped_column(String(200))
    raw_path: Mapped[str | None] = mapped_column(Text)
    adapter_version: Mapped[str] = mapped_column(String(32), nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    retrieval_status: Mapped[str] = mapped_column(String(16), nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    source: Mapped[Source] = relationship(back_populates="snapshots")
    __table_args__ = (
        UniqueConstraint("source_id", "raw_sha256", "page_count", name="uq_snapshot_content"),
        CheckConstraint("retrieval_status IN ('ok','partial','failed')", name="ck_snapshot_status"),
    )


class IngestionRun(Base):
    __tablename__ = "ingestion_run"
    run_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    source_id: Mapped[str] = mapped_column(ForeignKey("source.source_id"), nullable=False, index=True)
    dataset_ref: Mapped[str] = mapped_column(String(200), nullable=False)
    snapshot_ids: Mapped[list[str] | None] = mapped_column(JSONB)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[RunStatus] = mapped_column(SaEnum(RunStatus, name="run_status"), nullable=False, default=RunStatus.running)
    records_read: Mapped[int] = mapped_column(Integer, default=0)
    records_loaded: Mapped[int] = mapped_column(Integer, default=0)
    records_quarantined: Mapped[int] = mapped_column(Integer, default=0)
    metrics_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    error_message: Mapped[str | None] = mapped_column(Text)
    adapter_version: Mapped[str] = mapped_column(String(32), nullable=False)
    transformation_version: Mapped[str] = mapped_column(String(32), nullable=False)
    code_version: Mapped[str] = mapped_column(String(32), nullable=False)
    triggered_by: Mapped[str] = mapped_column(String(64), nullable=False, default="cli")

    findings: Mapped[list[DataQualityFinding]] = relationship(back_populates="run")


class Observation(Base):
    """Canonical observation. Uniqueness is the full source/indicator/geography/
    period/dimension key *within a snapshot*."""

    __tablename__ = "observation"
    observation_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    snapshot_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("source_snapshot.snapshot_id"), nullable=False)
    indicator_id: Mapped[str] = mapped_column(String(120), nullable=False)
    indicator_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    geo_code: Mapped[str] = mapped_column(ForeignKey("geography.geo_code"), nullable=False)
    nation_code: Mapped[str] = mapped_column(String(9), nullable=False)
    sex: Mapped[str] = mapped_column(String(32), nullable=False)
    age_group: Mapped[str] = mapped_column(String(32), nullable=False)
    category_type: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    category: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    period_label: Mapped[str] = mapped_column(String(32), nullable=False)
    period_start_year: Mapped[int] = mapped_column(Integer, nullable=False)
    period_end_year: Mapped[int] = mapped_column(Integer, nullable=False)
    period_range_years: Mapped[int] = mapped_column(Integer, nullable=False)
    year_type: Mapped[str] = mapped_column(String(32), nullable=False)
    value: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    lower_ci_95: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    upper_ci_95: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    lower_ci_998: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    upper_ci_998: Mapped[Decimal | None] = mapped_column(Numeric(20, 8))
    count: Mapped[Decimal | None] = mapped_column(Numeric(20, 4))
    denominator: Mapped[Decimal | None] = mapped_column(Numeric(20, 4))
    status: Mapped[ObservationStatus] = mapped_column(
        SaEnum(ObservationStatus, name="observation_status"), nullable=False
    )
    value_note: Mapped[str | None] = mapped_column(Text)
    is_provisional: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_proxy: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)  # e.g. county value applied to UA
    is_aggregated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    has_caution_note: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    ci_missing: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    transformation_version: Mapped[str] = mapped_column(String(32), nullable=False)
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column("metadata")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint(
            "snapshot_id",
            "indicator_id",
            "geo_code",
            "sex",
            "age_group",
            "category_type",
            "category",
            "period_start_year",
            "period_range_years",
            name="uq_observation_key",
        ),
        Index("ix_observation_indicator_geo", "indicator_id", "geo_code", "sex", "age_group"),
        Index("ix_observation_period", "indicator_id", "period_start_year"),
        CheckConstraint("period_end_year >= period_start_year", name="ck_obs_period_order"),
        CheckConstraint("period_range_years >= 1", name="ck_obs_range"),
        CheckConstraint(
            "(status = 'observed' AND value IS NOT NULL) OR (status <> 'observed' AND value IS NULL)",
            name="ck_obs_value_status",
        ),
        CheckConstraint("lower_ci_95 IS NULL OR upper_ci_95 IS NULL OR lower_ci_95 <= upper_ci_95", name="ck_obs_ci95"),
        CheckConstraint(
            "lower_ci_998 IS NULL OR upper_ci_998 IS NULL OR lower_ci_998 <= upper_ci_998", name="ck_obs_ci998"
        ),
        CheckConstraint("count IS NULL OR count >= 0", name="ck_obs_count_nonneg"),
        CheckConstraint("denominator IS NULL OR denominator > 0", name="ck_obs_denominator_pos"),
        ForeignKeyConstraint(
            ["indicator_id", "indicator_version"], ["indicator_version.indicator_id", "indicator_version.version"]
        ),
    )


class DataQualityFinding(Base):
    __tablename__ = "data_quality_finding"
    finding_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("ingestion_run.run_id"), nullable=False, index=True)
    snapshot_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("source_snapshot.snapshot_id"))
    check_code: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[Severity] = mapped_column(SaEnum(Severity, name="severity"), nullable=False)
    indicator_id: Mapped[str | None] = mapped_column(String(120), index=True)
    geo_code: Mapped[str | None] = mapped_column(String(12))
    affected_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    run: Mapped[IngestionRun] = relationship(back_populates="findings")


class CoverageStat(Base):
    """Persisted coverage/missingness summary per indicator, nation and geo type."""

    __tablename__ = "coverage_stat"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    indicator_id: Mapped[str] = mapped_column(String(120), nullable=False)
    indicator_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    geo_type: Mapped[GeoType] = mapped_column(SaEnum(GeoType, name="geo_type"), nullable=False)
    nation_code: Mapped[str] = mapped_column(String(9), nullable=False)
    total_areas: Mapped[int] = mapped_column(Integer, nullable=False)
    areas_with_data: Mapped[int] = mapped_column(Integer, nullable=False)
    n_observed: Mapped[int] = mapped_column(Integer, nullable=False)
    n_missing: Mapped[int] = mapped_column(Integer, nullable=False)
    n_suppressed: Mapped[int] = mapped_column(Integer, nullable=False)
    n_not_published: Mapped[int] = mapped_column(Integer, nullable=False)
    first_period_start: Mapped[int | None] = mapped_column(Integer)
    last_period_start: Mapped[int | None] = mapped_column(Integer)
    n_periods: Mapped[int] = mapped_column(Integer, nullable=False)
    period_range_years: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_ids: Mapped[list[str] | None] = mapped_column(JSONB)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)
    run_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("ingestion_run.run_id"))

    __table_args__ = (
        UniqueConstraint(
            "indicator_id", "geo_type", "nation_code", "period_range_years", name="uq_coverage_key"
        ),
        ForeignKeyConstraint(
            ["indicator_id", "indicator_version"], ["indicator_version.indicator_id", "indicator_version.version"]
        ),
    )


class AnalysisRun(Base):
    """Persisted analytical result with provenance (method, params, n, warnings)."""

    __tablename__ = "analysis_run"
    run_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    analysis_type: Mapped[str] = mapped_column(String(64), nullable=False)
    method_version: Mapped[str] = mapped_column(String(32), nullable=False)
    parameters_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    indicator_ids: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    cohort_rules_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    n: Mapped[int] = mapped_column(Integer, nullable=False)
    result_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    result_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    warnings_json: Mapped[list[str]] = mapped_column(JSONB, nullable=False)
    snapshot_refs_json: Mapped[list[str] | None] = mapped_column(JSONB)
    code_version: Mapped[str] = mapped_column(String(32), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        Index("ix_analysis_type", "analysis_type"),
        Index("ix_analysis_indicator_ids", "indicator_ids", postgresql_using="gin", postgresql_ops={"indicator_ids": "jsonb_path_ops"}),
    )


class ForecastRun(Base):
    __tablename__ = "forecast_run"
    run_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    indicator_id: Mapped[str] = mapped_column(String(120), nullable=False)
    indicator_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    geo_code: Mapped[str] = mapped_column(ForeignKey("geography.geo_code"), nullable=False)
    series_key: Mapped[str] = mapped_column(String(200), nullable=False)
    eligibility_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    splits_json: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, nullable=False)
    baseline_name: Mapped[str] = mapped_column(String(64), nullable=False)
    baseline_metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    candidate_name: Mapped[str] = mapped_column(String(64), nullable=False)
    candidate_metrics_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    decision: Mapped[str] = mapped_column(String(16), nullable=False)  # promoted | rejected | ineligible
    leakage_checks_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    forecast_json: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    snapshot_refs_json: Mapped[list[str] | None] = mapped_column(JSONB)
    code_version: Mapped[str] = mapped_column(String(32), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)

    __table_args__ = (
        UniqueConstraint("indicator_id", "geo_code", "series_key", "code_version", name="uq_forecast_key"),
        Index("ix_forecast_decision", "decision"),
        CheckConstraint("decision IN ('promoted','rejected','ineligible')", name="ck_forecast_decision"),
        ForeignKeyConstraint(
            ["indicator_id", "indicator_version"], ["indicator_version.indicator_id", "indicator_version.version"]
        ),
    )


class ExportManifest(Base):
    __tablename__ = "export_manifest"
    export_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=gen_uuid)
    export_type: Mapped[str] = mapped_column(String(64), nullable=False)
    parameters_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    snapshot_refs_json: Mapped[list[str] | None] = mapped_column(JSONB)
    method_versions_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    software_version: Mapped[str] = mapped_column(String(32), nullable=False)
    row_count: Mapped[int] = mapped_column(Integer, nullable=False)
    content_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_format: Mapped[str] = mapped_column(String(16), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow)


class AppMetadata(Base):
    __tablename__ = "app_metadata"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)
