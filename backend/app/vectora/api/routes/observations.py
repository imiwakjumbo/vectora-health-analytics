"""Observations (paged, bounded), trends and comparisons. Handlers validate and
serialise; every number comes from the analytics service or the database."""

from __future__ import annotations

from collections import Counter, defaultdict
from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from vectora.api.app import RateLimitDep, SessionDep, pagination_meta, require_pagination
from vectora.api.errors import ApiError
from vectora.api.validation import INDICATOR_PATTERN, require_known_geographies
from vectora.config import get_settings
from vectora.db.models import Geography, Observation
from vectora.enums import GeoType, ObservationStatus
from vectora.schemas.api import CoverageOut, ObservationList, ObservationOut
from vectora.services import queries
from vectora.services.analytics_service import (
    comparison_result,
    default_dimension,
    default_range,
    indicator_meta,
    trend_result,
)

router = APIRouter(tags=["observations"])


@router.get(
    "/observations",
    response_model=ObservationList,
    operation_id="listObservations",
    description=(
        "Paged observations. 'missing' rows have value=null (never zero); 'suppressed' rows carry the source note."
    ),
)
def list_observations(
    indicator_id: str = Query(..., pattern=INDICATOR_PATTERN, description="e.g. OHID_FINGERTIPS:90366"),
    geo_code: str | None = Query(None, max_length=12),
    geo_codes: str | None = Query(None, description="comma-separated codes, max 25"),
    nation: str | None = Query(None, pattern=r"^[EWSNK]9\d{7}$"),
    geo_type: GeoType | None = GeoType.upper_tier_la,
    sex: str | None = Query(None, max_length=32),
    age_group: str | None = Query(None, max_length=32),
    period_range: int | None = Query(None, ge=1, le=10),
    year_from: int | None = Query(None, ge=1900, le=2100),
    year_to: int | None = Query(None, ge=1900, le=2100),
    status: ObservationStatus | None = None,
    include_terminated: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1),
    session: Session = SessionDep,
) -> ObservationList:
    page, page_size = require_pagination(page, page_size)
    if year_from and year_to and year_from > year_to:
        raise ApiError("VALIDATION_ERROR", "year_from must be <= year_to")
    codes: list[str] = []
    if geo_code:
        codes.append(geo_code)
    if geo_codes:
        codes += [c.strip() for c in geo_codes.split(",") if c.strip()]
    if len(codes) > 25:
        raise ApiError("QUERY_TOO_LARGE", "At most 25 geography codes per request")
    if codes:
        require_known_geographies(session, codes)
    try:
        indicator_meta(session, indicator_id)
    except KeyError:
        raise ApiError("NOT_FOUND", f"Unknown indicator '{indicator_id}'", status=404) from None
    stmt = queries.observations_query(
        session,
        indicator_id,
        geo_codes=codes or None,
        nation=nation,
        geo_type=None if codes else geo_type,
        sex=sex,
        age_group=age_group,
        period_range=period_range,
        year_from=year_from,
        year_to=year_to,
        exclude_terminated=not include_terminated,
    )
    if status:
        stmt = stmt.where(Observation.status == status)
    max_rows = get_settings().max_observation_rows
    all_count = len(session.execute(stmt.limit(max_rows + 1)).scalars().all())
    if all_count > max_rows:
        raise ApiError(
            "QUERY_TOO_LARGE", f"Result exceeds {max_rows} rows; narrow the filters", details={"max_rows": max_rows}
        )
    rows = session.execute(stmt.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    snaps = queries.snapshot_refs(session, sorted({o.snapshot_id for o in rows}))
    items = [
        ObservationOut(
            observation_id=o.observation_id,
            snapshot_id=str(o.snapshot_id),
            indicator_id=o.indicator_id,
            indicator_version=o.indicator_version,
            geo_code=o.geo_code,
            nation_code=o.nation_code,
            sex=o.sex,
            age_group=o.age_group,
            category_type=o.category_type,
            category=o.category,
            period_label=o.period_label,
            period_start_year=o.period_start_year,
            period_end_year=o.period_end_year,
            period_range_years=o.period_range_years,
            year_type=o.year_type,
            value=float(o.value) if o.value is not None else None,
            lower_ci_95=float(o.lower_ci_95) if o.lower_ci_95 is not None else None,
            upper_ci_95=float(o.upper_ci_95) if o.upper_ci_95 is not None else None,
            lower_ci_998=float(o.lower_ci_998) if o.lower_ci_998 is not None else None,
            upper_ci_998=float(o.upper_ci_998) if o.upper_ci_998 is not None else None,
            count=float(o.count) if o.count is not None else None,
            denominator=float(o.denominator) if o.denominator is not None else None,
            status=o.status.value,
            value_note=o.value_note,
            is_provisional=o.is_provisional,
            is_proxy=o.is_proxy,
            is_aggregated=o.is_aggregated,
            has_caution_note=o.has_caution_note,
            ci_missing=o.ci_missing,
            provenance=snaps,
        )
        for o in rows
    ]
    return ObservationList(pagination=pagination_meta(page, page_size, all_count), items=items)


@router.get(
    "/trends",
    operation_id="trend",
    summary="Single-area time series with gaps, change and descriptive OLS slope",
    dependencies=[RateLimitDep],
)
def trend(
    indicator_id: str = Query(..., pattern=INDICATOR_PATTERN),
    geo_code: str = Query(..., max_length=12),
    sex: str | None = Query(None, max_length=32),
    age_group: str | None = Query(None, max_length=32),
    period_range: int | None = Query(None, ge=1, le=10, description="omit for the indicator's dominant range"),
    session: Session = SessionDep,
) -> dict[str, Any]:
    require_known_geographies(session, [geo_code])
    try:
        return trend_result(session, indicator_id, geo_code, sex=sex, age_group=age_group, period_range=period_range)
    except LookupError:
        raise ApiError(
            "NOT_FOUND", f"No observations for {indicator_id} in {geo_code} with these dimensions", status=404
        ) from None


@router.get(
    "/trends/multi",
    operation_id="trendMulti",
    summary="Several areas for one indicator (max 12), same dimensions",
    dependencies=[RateLimitDep],
)
def trend_multi(
    indicator_id: str = Query(..., pattern=INDICATOR_PATTERN),
    geo_codes: str = Query(..., description="comma-separated GSS codes, max 12"),
    sex: str | None = Query(None, max_length=32),
    age_group: str | None = Query(None, max_length=32),
    period_range: int | None = Query(None, ge=1, le=10),
    session: Session = SessionDep,
) -> dict[str, Any]:
    codes = [c.strip() for c in geo_codes.split(",") if c.strip()]
    if not 1 <= len(codes) <= 12:
        raise ApiError("VALIDATION_ERROR", "Provide between 1 and 12 geography codes")
    require_known_geographies(session, codes)
    sex = sex or default_dimension(session, indicator_id)[0]
    age_group = age_group or default_dimension(session, indicator_id)[1]
    period_range = period_range or default_range(session, indicator_id)
    series = []
    meta = None
    unit = None
    for code in codes:
        try:
            t = trend_result(session, indicator_id, code, sex=sex, age_group=age_group, period_range=period_range)
            meta, unit = t["indicator"], t["unit"]
            series.append(
                {
                    "geo_code": code,
                    "geo_name": t["geography"].get("geo_name"),
                    "points": t["points"],
                    "statistics": {
                        "n_observed": t["statistics"].get("n_observed"),
                        "first": t["statistics"].get("first"),
                        "last": t["statistics"].get("last"),
                        "change_abs": t["statistics"].get("change_abs"),
                        "ols": t["statistics"].get("ols"),
                        "gaps": t["statistics"].get("gaps"),
                    },
                }
            )
        except LookupError:
            series.append({"geo_code": code, "points": [], "statistics": None, "reason": "no_observations"})
    if meta is None:
        raise ApiError("NOT_FOUND", f"No observations for {indicator_id} with these dimensions", status=404)
    return {
        "indicator": meta,
        "unit": unit,
        "sex": sex,
        "age_group": age_group,
        "period_range_years": period_range,
        "series": series,
        "warnings": ["Research use only. Gaps are not interpolated. Units: see 'unit'."],
    }


@router.get(
    "/compare",
    operation_id="compare",
    summary="Distribution of one indicator across areas for one period",
    dependencies=[RateLimitDep],
)
def compare(
    indicator_id: str = Query(..., pattern=INDICATOR_PATTERN),
    period_start: int = Query(..., ge=1900, le=2100),
    period_range: int | None = Query(None, ge=1, le=10),
    nation: str = Query("E92000001", pattern=r"^[EWSN]9\d{7}$"),
    sex: str | None = Query(None, max_length=32),
    age_group: str | None = Query(None, max_length=32),
    limit: int | None = Query(None, ge=5, le=200, description="return only top/bottom N areas (full list by default)"),
    session: Session = SessionDep,
) -> dict[str, Any]:
    try:
        res = comparison_result(
            session,
            indicator_id,
            period_start=period_start,
            period_range=period_range,
            nation=nation,
            sex=sex,
            age_group=age_group,
        )
    except KeyError:
        raise ApiError("NOT_FOUND", f"Unknown indicator '{indicator_id}'", status=404) from None
    if not res["areas"]:
        raise ApiError("NOT_FOUND", f"No observations for {indicator_id} in period starting {period_start}", status=404)
    if limit and len(res["areas"]) > 2 * limit:
        res["areas"] = (
            sorted(res["areas"], key=lambda a: -(a["value"] or -1e18))[:limit]
            + sorted(res["areas"], key=lambda a: a["value"] if a["value"] is not None else 1e18)[:limit]
        )
        res["truncated"] = True
    return res


@router.get(
    "/coverage",
    response_model=list[CoverageOut],
    operation_id="coverage",
    summary="Coverage and missingness (per period matrix available with matrix=true)",
)
def coverage(
    indicator_id: str = Query(..., pattern=INDICATOR_PATTERN),
    nation: str | None = Query(None, pattern=r"^[EWSNK]9\d{7}$"),
    matrix: bool = Query(False, description="include area x period status matrix"),
    session: Session = SessionDep,
) -> list[CoverageOut]:
    try:
        indicator_meta(session, indicator_id)
    except KeyError:
        raise ApiError("NOT_FOUND", f"Unknown indicator '{indicator_id}'", status=404) from None
    rows = [
        c
        for c in queries.coverage_for(session, indicator_id)
        if c.geo_type in (GeoType.upper_tier_la, GeoType.world_country) and (nation is None or c.nation_code == nation)
    ]
    out: list[CoverageOut] = []
    for c in rows:
        per_period: dict[str, Any] | None = None
        if matrix and c.geo_type == GeoType.upper_tier_la:
            stmt = queries.observations_query(
                session, indicator_id, nation=c.nation_code, period_range=c.period_range_years, exclude_terminated=False
            )
            cells = session.execute(
                stmt.with_only_columns(Observation.geo_code, Observation.period_start_year, Observation.status)
            ).all()
            by_area: dict[str, dict[int, str]] = defaultdict(dict)
            counts: Counter[tuple[int, str]] = Counter()
            for geo, year, status in cells:
                status_value = status.value if hasattr(status, "value") else str(status)
                by_area[geo][int(year)] = status_value
                counts[(int(year), status_value)] += 1
            periods = sorted({year for year, _ in counts})
            names = dict(
                session.execute(
                    select(Geography.geo_code, Geography.geo_name).where(Geography.geo_code.in_(by_area))
                ).all()
            )
            per_period = {
                "kind": "area_by_period",
                "periods": periods,
                # areas per (period, status): the missingness picture across time
                "cells": [
                    {"period_start_year": year, "status": status, "areas": n}
                    for (year, status), n in sorted(counts.items())
                ],
                # one row per area, statuses aligned with `periods` (None = no row for that period)
                "rows": [
                    {"geo_code": g, "geo_name": names.get(g, g), "statuses": [by_area[g].get(p) for p in periods]}
                    for g in sorted(by_area)
                ],
            }
        out.append(
            CoverageOut(
                indicator_id=c.indicator_id,
                geo_type=c.geo_type.value,
                nation_code=c.nation_code,
                period_range_years=c.period_range_years,
                total_areas=c.total_areas,
                areas_with_data=c.areas_with_data,
                n_observed=c.n_observed,
                n_missing=c.n_missing,
                n_suppressed=c.n_suppressed,
                n_not_published=c.n_not_published,
                first_period_start=c.first_period_start,
                last_period_start=c.last_period_start,
                n_periods=c.n_periods,
                matrix=per_period,
            )
        )
    return out
