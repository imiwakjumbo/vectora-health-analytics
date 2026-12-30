"""Read-only query helpers (bounded, parameterised, snapshot-aware)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from vectora.config import get_settings
from vectora.db.models import (
    CoverageStat,
    DataQualityFinding,
    ForecastRun,
    Geography,
    GeoHierarchy,
    GeoType,
    IndicatorVersion,
    IngestionRun,
    Observation,
    Source,
    SourceSnapshot,
)
from vectora.enums import ObservationStatus

MAX_ROWS = get_settings().max_observation_rows


def current_indicator_version(session: Session, indicator_id: str) -> int | None:
    return session.execute(
        select(func.max(IndicatorVersion.version)).where(IndicatorVersion.indicator_id == indicator_id)
    ).scalar_one_or_none()


def observations_query(
    session: Session,
    indicator_id: str,
    *,
    geo_codes: list[str] | None = None,
    nation: str | None = None,
    geo_type: GeoType | None = GeoType.upper_tier_la,
    sex: str | None = None,
    age_group: str | None = None,
    period_range: int | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    only_observed: bool = False,
    exclude_terminated: bool = True,
    category: str = "",
) -> Select:
    stmt = select(Observation).where(Observation.indicator_id == indicator_id)
    if geo_codes:
        stmt = stmt.where(Observation.geo_code.in_(geo_codes))
    if nation:
        stmt = stmt.where(Observation.nation_code == nation)
    if geo_type or nation or exclude_terminated:
        geo_sub = select(Geography.geo_code)
        if geo_type:
            geo_sub = geo_sub.where(Geography.geo_type == geo_type)
        if nation:
            geo_sub = geo_sub.where(Geography.nation_code == nation)
        if exclude_terminated:
            geo_sub = geo_sub.where(Geography.valid_to.is_(None))
        stmt = stmt.where(Observation.geo_code.in_(geo_sub))
    if sex:
        stmt = stmt.where(Observation.sex == sex)
    if age_group:
        stmt = stmt.where(Observation.age_group == age_group)
    if period_range:
        stmt = stmt.where(Observation.period_range_years == period_range)
    if year_from:
        stmt = stmt.where(Observation.period_start_year >= year_from)
    if year_to:
        stmt = stmt.where(Observation.period_start_year <= year_to)
    if only_observed:
        stmt = stmt.where(Observation.status == ObservationStatus.observed)
    return stmt.order_by(Observation.geo_code, Observation.period_start_year)


def fetch_observations(session: Session, stmt: Select, max_rows: int = MAX_ROWS) -> list[Observation]:
    return list(session.execute(stmt.limit(max_rows + 1)).scalars().all())


def snapshot_refs(session: Session, snapshot_ids: list[Any]) -> list[dict[str, Any]]:
    if not snapshot_ids:
        return []
    rows = session.execute(select(SourceSnapshot).where(SourceSnapshot.snapshot_id.in_(snapshot_ids))).scalars().all()
    return [
        {
            "snapshot_id": str(s.snapshot_id),
            "source_id": s.source_id,
            "dataset_ref": s.dataset_ref,
            "retrieved_at": s.retrieved_at.isoformat(),
            "raw_sha256": s.raw_sha256,
            "http_status": s.http_status,
        }
        for s in sorted(rows, key=lambda r: r.dataset_ref)
    ]


def latest_run(session: Session, source_id: str) -> IngestionRun | None:
    return (
        session.execute(
            select(IngestionRun).where(IngestionRun.source_id == source_id).order_by(IngestionRun.started_at.desc())
        )
        .scalars()
        .first()
    )


def geography_children(session: Session, parent: str) -> list[Geography]:
    return list(
        session.execute(
            select(Geography)
            .join(GeoHierarchy, GeoHierarchy.child_geo_code == Geography.geo_code)
            .where(GeoHierarchy.parent_geo_code == parent)
            .order_by(Geography.geo_name)
        ).scalars()
    )


def geography_parents(session: Session, child: str) -> list[Geography]:
    return list(
        session.execute(
            select(Geography)
            .join(GeoHierarchy, GeoHierarchy.parent_geo_code == Geography.geo_code)
            .where(GeoHierarchy.child_geo_code == child)
        ).scalars()
    )


def source_health(session: Session) -> list[dict[str, Any]]:
    sources = session.execute(select(Source).order_by(Source.source_id)).scalars().all()
    out = []
    for s in sources:
        run = latest_run(session, s.source_id)
        n_obs = session.execute(
            select(func.count()).select_from(Observation).where(Observation.indicator_id.like(f"{s.source_id}:%"))
        ).scalar_one()
        out.append(
            {
                "source_id": s.source_id,
                "name": s.name,
                "publisher": s.publisher,
                "license_code": s.license_code,
                "license_url": s.license_url,
                "attribution_text": s.attribution_text,
                "terms_url": s.terms_url,
                "adapter_version": s.adapter_version,
                "enabled": s.enabled,
                "notes": s.notes,
                "last_run": {
                    "run_id": str(run.run_id),
                    "status": run.status.value,
                    "started_at": run.started_at.isoformat(),
                    "finished_at": run.finished_at.isoformat() if run.finished_at else None,
                    "records_read": run.records_read,
                    "records_loaded": run.records_loaded,
                    "records_quarantined": run.records_quarantined,
                }
                if run
                else None,
                "observation_count": int(n_obs),
            }
        )
    return out


def coverage_for(session: Session, indicator_id: str) -> list[CoverageStat]:
    return list(
        session.execute(
            select(CoverageStat)
            .where(CoverageStat.indicator_id == indicator_id)
            .order_by(CoverageStat.period_range_years)
        ).scalars()
    )


def findings_for_indicator(
    session: Session, indicator_id: str | None = None, limit: int = 200
) -> list[DataQualityFinding]:
    stmt = select(DataQualityFinding).order_by(DataQualityFinding.created_at.desc())
    if indicator_id:
        stmt = stmt.where(DataQualityFinding.indicator_id == indicator_id)
    return list(session.execute(stmt.limit(limit)).scalars())


def forecast_runs(session: Session, indicator_id: str | None = None, limit: int = 500) -> list[ForecastRun]:
    stmt = select(ForecastRun)
    if indicator_id:
        stmt = stmt.where(ForecastRun.indicator_id == indicator_id)
    return list(session.execute(stmt.order_by(ForecastRun.generated_at.desc()).limit(limit)).scalars())


def observation_stats(session: Session) -> dict[str, int]:
    rows = session.execute(select(Observation.status, func.count()).group_by(Observation.status)).all()
    return {str(k.value if hasattr(k, "value") else k): int(v) for k, v in rows}
