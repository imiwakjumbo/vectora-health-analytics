"""Associations (gated), forecasts (read-only list + admin-triggered evaluation) and
the international (World Bank) view - kept separate from UK local series."""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vectora import __version__
from vectora.analytics.methods import METHOD_VERSIONS
from vectora.api.app import AdminDep, RateLimitDep, SessionDep
from vectora.api.errors import ApiError
from vectora.api.validation import INDICATOR_ID_RE as _INDICATOR_RE
from vectora.api.validation import INDICATOR_PATTERN as _INDICATOR_PATTERN
from vectora.db.models import ForecastRun, Geography, IndicatorVersion, Nation, Observation
from vectora.enums import GeoType, ObservationStatus
from vectora.services import queries
from vectora.services.analytics_service import (
    NotComparableError,
    _forecast_envelope,
    association_result,
    forecast_evaluate,
    forecast_summary,
    indicator_meta,
)
from vectora.services.batch import headline_stats

router = APIRouter(tags=["analytics"])


@router.get(
    "/associations",
    operation_id="association",
    summary="Exploratory association of two indicators across areas (fail-closed comparability gate)",
    dependencies=[RateLimitDep],
)
def association(
    indicator_x: str = Query(..., pattern=_INDICATOR_PATTERN),
    indicator_y: str = Query(..., pattern=_INDICATOR_PATTERN),
    period_start: int = Query(..., ge=1900, le=2100),
    period_range: int | None = Query(
        None, ge=1, le=10, description="omit to use each indicator's dominant range (must then match)"
    ),
    nation: str = Query("E92000001", pattern=r"^[EWSN]9\d{7}$"),
    sex: str | None = Query(None, max_length=32),
    age_group: str | None = Query(None, max_length=32),
    session: Session = SessionDep,
) -> dict[str, Any]:
    try:
        return association_result(
            session,
            indicator_x,
            indicator_y,
            period_start=period_start,
            period_range=period_range,
            nation=nation,
            sex=sex,
            age_group=age_group,
        )
    except NotComparableError as exc:
        raise ApiError(
            "NOT_COMPARABLE", "Indicators cannot be compared: " + "; ".join(exc.reasons), details=exc.detail, status=409
        ) from exc
    except KeyError:
        raise ApiError("NOT_FOUND", "Unknown indicator", status=404) from None


@router.get(
    "/forecasts", operation_id="forecasts", summary="Persisted forecast evaluations (eligibility, backtests, decisions)"
)
def forecasts(
    indicator_id: str | None = Query(None, pattern=_INDICATOR_PATTERN),
    decision: str | None = Query(None, pattern="^(promoted|rejected|ineligible)$"),
    limit: int = Query(100, ge=1, le=500),
    session: Session = SessionDep,
) -> dict[str, Any]:
    summary = forecast_summary(session)
    stmt = select(ForecastRun).order_by(ForecastRun.generated_at.desc()).limit(limit)
    if indicator_id:
        stmt = stmt.where(ForecastRun.indicator_id == indicator_id)
    if decision:
        stmt = stmt.where(ForecastRun.decision == decision)
    runs = session.execute(stmt).scalars().all()
    return {
        "method_version": METHOD_VERSIONS["forecast"],
        "rule": (
            "One-year horizon; expanding-window rolling-origin backtest; naive (LOCF) baseline vs "
            "drift (OLS trend); promoted only if MAE beats naive and wins most folds."
        ),
        "summary": {"total_runs": summary["total_runs"], "by_decision": summary["by_decision"]},
        "runs": [_full_run(r) for r in runs],
        "notice": (
            "Exploratory, non-clinical. A promoted drift forecast is a statistical extrapolation, "
            "not an official projection."
        ),
    }


def _full_run(r: ForecastRun) -> dict[str, Any]:
    return {
        **_forecast_envelope(r),
        "eligibility": r.eligibility_json,
        "baseline_name": r.baseline_name,
        "candidate_name": r.candidate_name,
        "baseline_metrics": r.baseline_metrics_json,
        "candidate_metrics": r.candidate_metrics_json,
        "folds": r.splits_json,
        "leakage_checks": r.leakage_checks_json,
        "snapshot_refs": r.snapshot_refs_json,
    }


@router.get("/forecasts/{run_id}", operation_id="forecastRun", summary="One forecast evaluation record")
def forecast_run(run_id: str, session: Session = SessionDep) -> dict[str, Any]:
    from uuid import UUID

    try:
        uid = UUID(run_id)
    except ValueError:
        raise ApiError("VALIDATION_ERROR", "run_id must be a UUID") from None
    r = session.get(ForecastRun, uid)
    if r is None:
        raise ApiError("NOT_FOUND", f"Unknown forecast run '{run_id}'", status=404)
    return _full_run(r)


@router.post(
    "/forecasts",
    operation_id="evaluateForecast",
    summary="Evaluate a series now (admin token; expensive compute is disabled publicly)",
    dependencies=[AdminDep],
)
def evaluate_forecast(
    payload: dict[str, str],
    session: Session = SessionDep,
) -> dict[str, Any]:
    indicator_id, geo_code = payload.get("indicator_id", ""), payload.get("geo_code", "")
    if not indicator_id or not geo_code:
        raise ApiError("VALIDATION_ERROR", "indicator_id and geo_code required")
    if not _INDICATOR_RE.match(indicator_id) or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in geo_code):
        raise ApiError("VALIDATION_ERROR", "indicator_id must be SOURCE:code; geo_code must be a GSS or ISO3 code")
    try:
        return forecast_evaluate(
            session, indicator_id, geo_code, sex=payload.get("sex") or None, age_group=payload.get("age_group") or None
        )
    except KeyError:
        raise ApiError("NOT_FOUND", "Unknown indicator", status=404) from None


@router.get(
    "/international",
    operation_id="international",
    summary="World Bank national series (UK + comparators). Never mixed with UK local-authority series.",
)
def international(
    indicator_id: str = Query(..., pattern=r"^WB_WDI:[A-Za-z0-9_.\-]+$"),
    year_from: int | None = Query(None, ge=1900, le=2100),
    year_to: int | None = Query(None, ge=1900, le=2100),
    session: Session = SessionDep,
) -> dict[str, Any]:
    if not indicator_id.startswith("WB_WDI:"):
        raise ApiError("VALIDATION_ERROR", "Use a World Bank indicator id (WB_WDI:...)")
    try:
        meta = indicator_meta(session, indicator_id)
    except KeyError:
        raise ApiError("NOT_FOUND", f"Unknown indicator '{indicator_id}'", status=404) from None
    stmt = queries.observations_query(
        session,
        indicator_id,
        geo_type=GeoType.world_country,
        year_from=year_from,
        year_to=year_to,
        exclude_terminated=False,
    )
    rows = session.execute(stmt).scalars().all()
    names: dict[str, str] = dict(
        session.execute(
            select(Geography.geo_code, Geography.geo_name).where(Geography.geo_type == GeoType.world_country)
        ).all()
    )
    series: dict[str, list[dict[str, Any]]] = {}
    for o in rows:
        series.setdefault(o.geo_code, []).append(
            {
                "year": o.period_start_year,
                "value": float(o.value) if o.value is not None else None,
                "status": o.status.value,
            }
        )
    latest_year = max((p["year"] for pts in series.values() for p in pts if p["value"] is not None), default=None)
    latest = {c: next((p["value"] for p in reversed(pts) if p["value"] is not None), None) for c, pts in series.items()}
    return {
        "indicator": {
            "indicator_id": meta.indicator_id,
            "name": meta.name,
            "unit": meta.unit,
            "definition": meta.definition,
            "license_note": meta.license_note,
            "comparability_note": meta.comparability_note,
        },
        "latest_year_with_data": latest_year,
        "latest_values": sorted(
            ({"geo_code": c, "geo_name": names.get(c), "value": v} for c, v in latest.items() if v is not None),
            key=lambda d: -d["value"],
        ),
        "series": {c: sorted(pts, key=lambda p: p["year"]) for c, pts in sorted(series.items())},
        "names": names,
        "attribution": "The World Bank: World Development Indicators. CC BY 4.0, subject to indicator-specific terms.",
        "warnings": ["National measurements; not comparable with UK local-authority series.", "Research use only."],
    }


@router.get(
    "/methods", operation_id="methods", summary="Method versions and conventions used by every analytical output"
)
def methods() -> dict[str, Any]:
    from vectora.analytics.forecasting import DEFAULTS
    from vectora.analytics.methods import QUANTILE_CONVENTION

    return {
        "software_version": __version__,
        "method_versions": METHOD_VERSIONS,
        "quantile_convention": QUANTILE_CONVENTION,
        "descriptive": (
            "count, missing, coverage, min, max, mean, median, sample SD (n>=2), quartiles "
            "(type 7), IQR; no invented intervals"
        ),
        "trend": "gaps preserved (no interpolation); absolute/relative change; descriptive OLS slope, no extrapolation",
        "association": (
            "Pearson r and Spearman rho on complete cases with n and p-values; exploratory, "
            "non-causal; fail-closed comparability gate"
        ),
        "forecast": {
            **DEFAULTS,
            "baseline": "naive (last observation carried forward)",
            "candidate": "drift (OLS trend on training window)",
            "evaluation": ("expanding-window rolling-origin backtest; training strictly before test year"),
            "promotion_rule": ("candidate MAE < naive MAE on aggregate AND wins majority of folds"),
            "intervals": "none (no validated calibration method)",
        },
        "non_clinical": "Research and portfolio use only; not clinical advice; correlation is not causation.",
    }


@router.get(
    "/uk-coverage",
    operation_id="ukCoverage",
    summary="What each UK nation contributes (prevents England-only data being read as UK-wide)",
)
def uk_coverage(session: Session = SessionDep) -> dict[str, Any]:
    stats = headline_stats(session)
    # derived from the registry, never hard-coded: national-level rows (geo_code = nation) per source
    rows = session.execute(
        select(Observation.nation_code, IndicatorVersion.source_code, IndicatorVersion.indicator_id)
        .join(
            IndicatorVersion,
            (IndicatorVersion.indicator_id == Observation.indicator_id)
            & (IndicatorVersion.version == Observation.indicator_version),
        )
        .join(Nation, Nation.nation_code == Observation.nation_code)  # UK nations only (not ISO3 countries)
        .where(
            Observation.status == ObservationStatus.observed,
            Observation.geo_code == Observation.nation_code,  # national-level rows only
            Nation.is_uk_aggregate.is_(False),
        )
        .distinct()
    ).all()
    by_nation: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for nation_code, source_code, indicator_id in rows:
        by_nation[nation_code][source_code].add(indicator_id)
    per_source = {
        nation_code: [
            f"{source_code} ({len(indicators)} indicator{'s' if len(indicators) != 1 else ''})"
            for source_code, indicators in sorted(sources.items())
        ]
        for nation_code, sources in sorted(by_nation.items())
    }
    uk_nations = session.execute(select(Nation.nation_code).where(Nation.is_uk_aggregate.is_(False))).scalars().all()
    for nation_code in sorted(uk_nations):  # every nation is listed, even when empty
        per_source[nation_code] = per_source.get(nation_code, [])
    counts = dict(
        session.execute(
            select(Observation.nation_code, func.count())
            .where(Observation.status == ObservationStatus.observed)
            .group_by(Observation.nation_code)
        ).all()
    )
    return {
        "current_upper_tier_areas_by_nation": stats["current_upper_tier_areas_by_nation"],
        "observed_rows_by_nation": {k: int(v) for k, v in counts.items() if len(k) == 9},
        "sources_by_nation": per_source,
        "northern_ireland": (
            "No verified programmatic health source (NISRA publishes Excel/PDF; the NISRA data portal exposes no "
            "documented API). Register coverage only; not integrated in this release."
            if not per_source.get("N92000002")
            else "Sources with national rows: " + "; ".join(per_source["N92000002"])
        ),
        "statement": "England-only series are never presented as UK-wide.",
    }
