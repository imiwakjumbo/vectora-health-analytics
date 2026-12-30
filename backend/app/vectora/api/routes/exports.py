"""CSV exports with reproducibility manifests. Each response carries the manifest id
and content hash in headers; the manifest can be retrieved afterwards."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, Query, Response
from sqlalchemy.orm import Session

from vectora import __version__
from vectora.api.app import SessionDep
from vectora.api.errors import ApiError
from vectora.api.validation import INDICATOR_PATTERN, require_known_geographies
from vectora.schemas.api import ExportManifestOut
from vectora.services import exports

router = APIRouter(tags=["exports"])


def _respond(session: Session, content: bytes, meta: dict[str, Any], filename: str) -> Response:
    row = exports.persist_manifest(session, meta, content)
    session.commit()
    headers = {
        "Content-Disposition": f'attachment; filename="{filename}"',
        "X-Export-Id": str(row.export_id),
        "X-Content-SHA256": row.content_sha256,
        "X-Software-Version": __version__,
        "Cache-Control": "no-store",
    }
    return Response(content=content, media_type="text/csv; charset=utf-8", headers=headers)


@router.get(
    "/exports/observations.csv", operation_id="exportObservations", summary="Export observations as CSV (+manifest)"
)
def export_observations(
    indicator_id: str = Query(..., pattern=INDICATOR_PATTERN),
    geo_codes: str | None = Query(None),
    sex: str | None = Query(None, max_length=32),
    age_group: str | None = Query(None, max_length=32),
    period_range: int | None = Query(None, ge=1, le=10),
    year_from: int | None = Query(None, ge=1900, le=2100),
    year_to: int | None = Query(None, ge=1900, le=2100),
    session: Session = SessionDep,
) -> Response:
    codes = [c.strip() for c in geo_codes.split(",") if c.strip()] if geo_codes else None
    if codes and len(codes) > 25:
        raise ApiError("QUERY_TOO_LARGE", "At most 25 geography codes per export")
    if codes:
        require_known_geographies(session, codes)
    content, meta = exports.export_observations(
        session, indicator_id, codes, sex, age_group, period_range, year_from, year_to
    )
    return _respond(session, content, meta, f"vectora_observations_{indicator_id.replace(':', '_')}.csv")


@router.get("/exports/trend.csv", operation_id="exportTrend", summary="Export one area time series (+statistics)")
def export_trend(
    indicator_id: str = Query(..., pattern=INDICATOR_PATTERN),
    geo_code: str = Query(..., max_length=12),
    sex: str | None = Query(None, max_length=32),
    age_group: str | None = Query(None, max_length=32),
    period_range: int | None = Query(None, ge=1, le=10),
    session: Session = SessionDep,
) -> Response:
    require_known_geographies(session, [geo_code])
    content, meta = exports.export_trend(session, indicator_id, geo_code, sex, age_group, period_range)
    return _respond(session, content, meta, f"vectora_trend_{indicator_id.replace(':', '_')}_{geo_code}.csv")


@router.get(
    "/exports/comparison.csv",
    operation_id="exportComparison",
    summary="Export one-period cross-area values (+ranks, notes)",
)
def export_comparison(
    indicator_id: str = Query(..., pattern=INDICATOR_PATTERN),
    period_start: int = Query(..., ge=1900, le=2100),
    period_range: int | None = Query(None, ge=1, le=10),
    nation: str = Query("E92000001", pattern=r"^[EWSN]9\d{7}$"),
    sex: str | None = Query(None, max_length=32),
    age_group: str | None = Query(None, max_length=32),
    session: Session = SessionDep,
) -> Response:
    content, meta = exports.export_comparison(session, indicator_id, period_start, period_range, nation, sex, age_group)
    return _respond(session, content, meta, f"vectora_comparison_{indicator_id.replace(':', '_')}_{period_start}.csv")


@router.get(
    "/exports/association.csv", operation_id="exportAssociation", summary="Export paired area values (+statistics)"
)
def export_association(
    indicator_x: str = Query(..., pattern=INDICATOR_PATTERN),
    indicator_y: str = Query(..., pattern=INDICATOR_PATTERN),
    period_start: int = Query(..., ge=1900, le=2100),
    period_range: int | None = Query(None, ge=1, le=10),
    nation: str = Query("E92000001", pattern=r"^[EWSN]9\d{7}$"),
    session: Session = SessionDep,
) -> Response:
    content, meta = exports.export_association(session, indicator_x, indicator_y, period_start, period_range, nation)
    return _respond(session, content, meta, f"vectora_association_{period_start}.csv")


@router.get("/exports/forecasts.csv", operation_id="exportForecasts", summary="Export forecast evaluation records")
def export_forecasts(
    decision: str | None = Query(None, pattern="^(promoted|rejected|ineligible)$"),
    session: Session = SessionDep,
) -> Response:
    content, meta = exports.export_forecasts(session, decision)
    return _respond(session, content, meta, "vectora_forecasts.csv")


@router.get(
    "/exports/coverage.csv", operation_id="exportCoverage", summary="Export coverage statistics for one indicator"
)
def export_coverage(
    indicator_id: str = Query(..., pattern=INDICATOR_PATTERN),
    session: Session = SessionDep,
) -> Response:
    content, meta = exports.export_coverage(session, indicator_id)
    return _respond(session, content, meta, f"vectora_coverage_{indicator_id.replace(':', '_')}.csv")


@router.get(
    "/exports/manifests/{export_id}",
    response_model=ExportManifestOut,
    operation_id="exportManifest",
    summary="Reproducibility manifest for an export",
)
def export_manifest(export_id: str, session: Session = SessionDep) -> ExportManifestOut:
    try:
        uid = UUID(export_id)
    except ValueError:
        raise ApiError("VALIDATION_ERROR", "export_id must be a UUID") from None
    row = exports.get_manifest(session, uid)
    if row is None:
        raise ApiError("NOT_FOUND", f"Unknown export '{export_id}'", status=404)
    return ExportManifestOut(
        export_id=str(row.export_id),
        export_type=row.export_type,
        parameters=row.parameters_json,
        snapshot_refs=row.snapshot_refs_json,
        method_versions=row.method_versions_json,
        software_version=row.software_version,
        row_count=row.row_count,
        content_sha256=row.content_sha256,
        file_format=row.file_format,
        generated_at=row.generated_at.isoformat(),
    )
