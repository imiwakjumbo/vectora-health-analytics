"""Source registry, snapshots, indicator catalog, coverage and data-quality findings."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vectora.api.app import AdminDep, SessionDep, pagination_meta, require_pagination
from vectora.api.errors import ApiError
from vectora.api.validation import IndicatorPath
from vectora.db.models import DataQualityFinding, IndicatorVersion, IngestionRun, Source, SourceSnapshot
from vectora.enums import GeoType
from vectora.schemas.api import (
    FindingOut,
    IndicatorList,
    IndicatorOut,
    IngestionRunOut,
    SnapshotList,
    SnapshotOut,
    SourceOut,
)
from vectora.services import queries
from vectora.services.analytics_service import dimensions_available, indicator_meta
from vectora.services.batch import headline_stats

router = APIRouter(tags=["catalog"])


def _indicator_out(session: Session, row: IndicatorVersion, with_coverage: bool) -> dict[str, Any]:
    out = {
        "indicator_id": row.indicator_id,
        "version": row.version,
        "source_code": row.source_code,
        "source_indicator_code": row.source_indicator_code,
        "name": row.name,
        "short_name": row.short_name,
        "unit": row.unit,
        "value_type": row.value_type,
        "definition": row.definition,
        "denominator_note": row.denominator_note,
        "estimate_type": row.estimate_type,
        "year_type": row.year_type,
        "typical_period_range_years": row.typical_period_range_years,
        "polarity": row.polarity,
        "ci_method": row.ci_method,
        "domain": row.domain,
        "topic": row.topic,
        "nation_scope": row.nation_scope,
        "comparability_note": row.comparability_note,
        "license_note": row.license_note,
        "data_source_note": row.data_source_note,
        "dimensions": dimensions_available(session, row.indicator_id) if with_coverage else None,
        "coverage": _coverage(session, row.indicator_id) if with_coverage else None,
    }
    return out


def _coverage(session: Session, indicator_id: str) -> list[dict[str, Any]]:
    rows = queries.coverage_for(session, indicator_id)
    return [
        {
            "geo_type": c.geo_type.value,
            "nation_code": c.nation_code,
            "period_range_years": c.period_range_years,
            "total_areas": c.total_areas,
            "areas_with_data": c.areas_with_data,
            "n_observed": c.n_observed,
            "n_missing": c.n_missing,
            "n_suppressed": c.n_suppressed,
            "n_not_published": c.n_not_published,
            "first_period_start": c.first_period_start,
            "last_period_start": c.last_period_start,
            "n_periods": c.n_periods,
        }
        for c in rows
        if c.geo_type in (GeoType.upper_tier_la, GeoType.world_country)
    ]


@router.get("/overview", operation_id="overview", summary="Landing-page counts (coverage, recency, missingness)")
def overview(session: Session = SessionDep) -> dict[str, Any]:
    stats = headline_stats(session)
    stats["sources"] = [
        {
            "source_id": s["source_id"],
            "name": s["name"],
            "last_run": s["last_run"],
            "observation_count": s["observation_count"],
        }
        for s in queries.source_health(session)
    ]
    stats["notice"] = "Research and portfolio use only; not clinical advice."
    return stats


@router.get("/sources", response_model=list[SourceOut], operation_id="listSources")
def list_sources(session: Session = SessionDep) -> list[SourceOut]:
    out = []
    for s in queries.source_health(session):
        row = session.get(Source, s["source_id"])
        out.append(
            SourceOut(
                source_id=s["source_id"],
                code=(row.code if row is not None else str(s.get("code", s["source_id"]))),
                name=s["name"],
                publisher=s["publisher"],
                license_code=s["license_code"],
                license_url=s["license_url"],
                attribution_text=s["attribution_text"],
                terms_url=s["terms_url"],
                adapter_version=s["adapter_version"],
                enabled=s["enabled"],
                notes=s["notes"],
                observation_count=s["observation_count"],
                last_run=s["last_run"],
            )
        )
    return out


@router.get("/sources/{source_id}/snapshots", response_model=SnapshotList, operation_id="listSnapshots")
def list_snapshots(
    source_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1),
    session: Session = SessionDep,
) -> SnapshotList:
    page, page_size = require_pagination(page, page_size)
    total = session.execute(select(SourceSnapshot).where(SourceSnapshot.source_id == source_id).limit(1)).first()
    if total is None and not session.get(Source, source_id):
        raise ApiError("NOT_FOUND", f"Unknown source '{source_id}'", status=404)
    rows = (
        session.execute(
            select(SourceSnapshot)
            .where(SourceSnapshot.source_id == source_id)
            .order_by(SourceSnapshot.retrieved_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    count = len(session.execute(select(SourceSnapshot).where(SourceSnapshot.source_id == source_id)).scalars().all())
    items = [
        SnapshotOut(
            snapshot_id=str(s.snapshot_id),
            source_id=s.source_id,
            dataset_ref=s.dataset_ref,
            request_url=s.request_url,
            retrieved_at=s.retrieved_at.isoformat(),
            http_status=s.http_status,
            raw_sha256=s.raw_sha256,
            byte_size=s.byte_size,
            content_type=s.content_type,
            adapter_version=s.adapter_version,
            page_count=s.page_count,
            retrieval_status=s.retrieval_status,
        )
        for s in rows
    ]
    return SnapshotList(pagination=pagination_meta(page, page_size, count), items=items)


@router.get("/sources/{source_id}/runs", response_model=list[IngestionRunOut], operation_id="listIngestionRuns")
def list_ingestion_runs(
    source_id: str, limit: int = Query(50, ge=1, le=200), session: Session = SessionDep
) -> list[IngestionRunOut]:
    """Every ingestion run of a source, newest first, with content and raw hashes: the audit
    trail behind the published state (raw bytes are kept per snapshot)."""
    if session.get(Source, source_id) is None:
        raise ApiError("NOT_FOUND", f"Unknown source '{source_id}'", status=404)
    runs = session.scalars(
        select(IngestionRun)
        .where(IngestionRun.source_id == source_id)
        .order_by(IngestionRun.started_at.desc())
        .limit(limit)
    ).all()
    return [
        IngestionRunOut(
            run_id=str(r.run_id),
            status=r.status.value,
            dataset_ref=r.dataset_ref,
            adapter_version=r.adapter_version,
            transformation_version=r.transformation_version,
            code_version=r.code_version,
            triggered_by=r.triggered_by,
            started_at=r.started_at.isoformat(),
            finished_at=r.finished_at.isoformat() if r.finished_at else None,
            records_read=r.records_read,
            records_loaded=r.records_loaded,
            records_quarantined=r.records_quarantined,
            content_sha256=(r.metrics_json or {}).get("content_sha256"),
            raw_sha256=(r.metrics_json or {}).get("raw_sha256") or {},
            superseded_snapshots=(r.metrics_json or {}).get("superseded_snapshots") or [],
            quarantine_reasons=(r.metrics_json or {}).get("quarantine_reasons") or {},
            captures=(r.metrics_json or {}).get("captures"),
            captures_failed=(r.metrics_json or {}).get("captures_failed"),
            error_message=r.error_message,
        )
        for r in runs
    ]


@router.get("/indicators", response_model=IndicatorList, operation_id="listIndicators")
def list_indicators(
    source: str | None = Query(None, description="source_id filter, e.g. OHID_FINGERTIPS"),
    nation: str | None = Query(None, description="GSS nation code, e.g. E92000001"),
    domain: str | None = None,
    unit: str | None = None,
    international: bool | None = Query(
        None, description="true = World Bank national series only; false = UK local series only"
    ),
    with_coverage: bool = Query(True),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1),
    session: Session = SessionDep,
) -> dict[str, Any]:
    page, page_size = require_pagination(page, page_size)
    sub = (
        select(IndicatorVersion.indicator_id, func.max(IndicatorVersion.version).label("v"))
        .group_by(IndicatorVersion.indicator_id)
        .subquery()
    )
    stmt = (
        select(IndicatorVersion)
        .join(sub, (IndicatorVersion.indicator_id == sub.c.indicator_id) & (IndicatorVersion.version == sub.c.v))
        .where(IndicatorVersion.valid_to.is_(None))
    )
    if source:
        stmt = stmt.where(IndicatorVersion.indicator_id.like(f"{source}:%"))
    if nation:
        stmt = stmt.where(IndicatorVersion.nation_scope == nation)
    if domain:
        stmt = stmt.where(IndicatorVersion.domain.ilike(f"%{domain}%"))
    if unit:
        stmt = stmt.where(IndicatorVersion.unit.ilike(f"%{unit}%"))
    if international is True:
        stmt = stmt.where(IndicatorVersion.indicator_id.like("WB_WDI:%"))
    if international is False:
        stmt = stmt.where(IndicatorVersion.indicator_id.notlike("WB_WDI:%"))
    all_rows = session.execute(stmt.order_by(IndicatorVersion.indicator_id)).scalars().all()
    total = len(all_rows)
    rows = all_rows[(page - 1) * page_size : (page - 1) * page_size + page_size]
    # FastAPI validates the dict against the response_model (IndicatorList)
    return {
        "pagination": pagination_meta(page, page_size, total),
        "items": [_indicator_out(session, r, with_coverage) for r in rows],
    }


@router.get(
    "/indicators/{indicator_id}",
    response_model=IndicatorOut,
    operation_id="getIndicator",
    description="Indicator definition (indicator_id is 'SOURCE:code', e.g. OHID_FINGERTIPS:90366)",
)
def get_indicator(indicator_id: str = IndicatorPath, session: Session = SessionDep) -> dict[str, Any]:
    try:
        row = indicator_meta(session, indicator_id)
    except KeyError:
        raise ApiError("NOT_FOUND", f"Unknown indicator '{indicator_id}'", status=404) from None
    return _indicator_out(session, row, True)


@router.get(
    "/indicators/{indicator_id}/coverage", response_model=list[dict[str, Any]], operation_id="indicatorCoverage"
)
def indicator_coverage(indicator_id: str = IndicatorPath, session: Session = SessionDep) -> list[dict[str, Any]]:
    try:
        indicator_meta(session, indicator_id)
    except KeyError:
        raise ApiError("NOT_FOUND", f"Unknown indicator '{indicator_id}'", status=404) from None
    return _coverage(session, indicator_id)


@router.get("/quality-findings", response_model=list[FindingOut], operation_id="listFindings")
def list_findings(
    indicator_id: str | None = None,
    severity: str | None = Query(None, pattern="^(info|warning|error)$"),
    limit: int = Query(100, ge=1, le=500),
    session: Session = SessionDep,
) -> list[FindingOut]:
    stmt = select(DataQualityFinding).order_by(DataQualityFinding.created_at.desc()).limit(limit)
    if indicator_id:
        stmt = stmt.where(DataQualityFinding.indicator_id == indicator_id)
    if severity:
        stmt = stmt.where(DataQualityFinding.severity == severity)
    return [
        FindingOut(
            check_code=f.check_code,
            severity=f.severity.value,
            indicator_id=f.indicator_id,
            geo_code=f.geo_code,
            affected_count=f.affected_count,
            detail=f.detail,
            created_at=f.created_at.isoformat(),
        )
        for f in session.execute(stmt).scalars().all()
    ]


@router.post(
    "/admin/rebuild-coverage",
    operation_id="rebuildCoverage",
    dependencies=[AdminDep],
    include_in_schema=True,
    summary="Recompute coverage statistics (admin token required)",
)
def rebuild_coverage(session: Session = SessionDep) -> dict[str, Any]:
    from vectora.ingestion.coverage import compute_coverage

    with session.begin_nested():
        rows = compute_coverage(session, None)
        session.commit()
    return {"recomputed": len(rows)}


@router.get("/analyses", operation_id="listAnalyses", summary="Persisted analysis runs (provenance)")
def list_analyses(
    analysis_type: str | None = Query(None, pattern="^(trend|comparison|association)$"),
    limit: int = Query(50, ge=1, le=200),
    session: Session = SessionDep,
) -> list[dict[str, Any]]:
    from vectora.db.models import AnalysisRun

    stmt = select(AnalysisRun).order_by(AnalysisRun.generated_at.desc()).limit(limit)
    if analysis_type:
        stmt = stmt.where(AnalysisRun.analysis_type == analysis_type)
    return [
        {
            "run_id": str(r.run_id),
            "analysis_type": r.analysis_type,
            "method_version": r.method_version,
            "parameters": r.parameters_json,
            "indicator_ids": r.indicator_ids,
            "n": r.n,
            "result_sha256": r.result_sha256,
            "snapshot_refs": r.snapshot_refs_json,
            "warnings": r.warnings_json,
            "generated_at": r.generated_at.isoformat(),
        }
        for r in session.execute(stmt).scalars().all()
    ]
