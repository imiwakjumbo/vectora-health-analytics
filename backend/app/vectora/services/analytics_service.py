"""Analytics service: data selection, fail-closed comparability gates, computation,
provenance envelopes and persistence of analysis/forecast runs.

Calculations live in vectora.analytics (pure); this layer only fetches, validates and
records. HTTP handlers never compute statistics.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from vectora import __version__
from vectora.analytics import forecasting
from vectora.analytics.methods import association, descriptive, trend
from vectora.config import get_settings
from vectora.db.models import AnalysisRun, ForecastRun, Geography, GeoType, IndicatorVersion, Observation
from vectora.enums import ForecastDecision, ObservationStatus
from vectora.services import queries

NON_CLINICAL = (
    "Research and portfolio use only. Descriptive public-health statistics; not clinical advice, "
    "not individual risk, not causal inference."
)


class NotComparableError(Exception):
    def __init__(self, reasons: list[str], detail: dict[str, Any] | None = None) -> None:
        self.reasons = reasons
        self.detail = detail or {}
        super().__init__("; ".join(reasons))


def _sha256(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def indicator_meta(session: Session, indicator_id: str) -> IndicatorVersion:
    version = queries.current_indicator_version(session, indicator_id)
    if version is None:
        raise KeyError(indicator_id)
    return session.execute(
        select(IndicatorVersion).where(
            IndicatorVersion.indicator_id == indicator_id, IndicatorVersion.version == version
        )
    ).scalar_one()


def geo_meta(session: Session, geo_code: str) -> Geography | None:
    return session.get(Geography, geo_code)


def _provenance(session: Session, rows: list[Observation]) -> list[dict[str, Any]]:
    return queries.snapshot_refs(session, sorted({o.snapshot_id for o in rows}))


def _persist(
    session: Session,
    analysis_type: str,
    parameters: dict[str, Any],
    indicator_ids: list[str],
    cohort_rules: dict[str, Any],
    n: int,
    result: dict[str, Any],
    warnings: list[str],
    snap_refs: list[dict[str, Any]],
    method_version: str,
) -> AnalysisRun:
    digest = _sha256(result)
    # an identical re-run (same parameters, same result) supersedes its earlier record instead of
    # accumulating: only a changed result (new data, method or code version) adds a history row
    session.execute(
        delete(AnalysisRun).where(
            AnalysisRun.analysis_type == analysis_type,
            AnalysisRun.method_version == method_version,
            AnalysisRun.code_version == __version__,
            AnalysisRun.parameters_json == parameters,
            AnalysisRun.result_sha256 == digest,
        )
    )
    run = AnalysisRun(
        analysis_type=analysis_type,
        method_version=method_version,
        parameters_json=parameters,
        indicator_ids=indicator_ids,
        cohort_rules_json=cohort_rules,
        n=n,
        result_json=result,
        result_sha256=digest,
        warnings_json=warnings,
        snapshot_refs_json=[r["snapshot_id"] for r in snap_refs],
        code_version=__version__,
    )
    session.add(run)
    session.flush()
    return run


# ------------------------------------------------------------------ comparability
def comparability_gate(
    meta_x: IndicatorVersion,
    meta_y: IndicatorVersion,
    range_x: int,
    range_y: int,
    nation_x: str,
    nation_y: str,
) -> dict[str, Any]:
    reasons: list[str] = []
    if (meta_x.indicator_id.split(":")[0] == "WB_WDI") != (meta_y.indicator_id.split(":")[0] == "WB_WDI"):
        reasons.append("national_international_mixing")
    if nation_x != nation_y:
        reasons.append(f"nation_mismatch:{nation_x}!={nation_y}")
    if range_x != range_y:
        reasons.append(f"period_range_mismatch:{range_x}y!={range_y}y")
    return {"allowed": not reasons, "reasons": reasons}


def default_range(session: Session, indicator_id: str) -> int:
    """The period range with the most observed rows (1y vs 3y)."""
    row = session.execute(
        select(Observation.period_range_years, func.count())
        .where(Observation.indicator_id == indicator_id, Observation.status == ObservationStatus.observed)
        .group_by(Observation.period_range_years)
        .order_by(func.count().desc())
    ).first()
    return int(row[0]) if row else 1


def dimensions_available(session: Session, indicator_id: str) -> dict[str, Any]:
    rows = session.execute(
        select(Observation.sex, Observation.age_group).where(Observation.indicator_id == indicator_id).distinct()
    ).all()
    sexes = sorted({r[0] for r in rows})
    ages = sorted({r[1] for r in rows})
    pairs = sorted({(r[0], r[1]) for r in rows})
    return {"sex": sexes, "age_group": ages, "pairs": [[str(a), str(b)] for a, b in pairs]}


def default_dimension(session: Session, indicator_id: str) -> tuple[str, str]:
    """Prefer 'Persons'/'All ages' when present, else the most frequent pair."""
    rows = session.execute(
        select(Observation.sex, Observation.age_group)
        .where(Observation.indicator_id == indicator_id, Observation.status == ObservationStatus.observed)
        .group_by(Observation.sex, Observation.age_group)
        .order_by(func.count().desc())
    ).all()
    if not rows:
        return "Persons", "All ages"
    for sex, age in rows:
        if sex == "Persons" and age == "All ages":
            return sex, age
    return rows[0][0], rows[0][1]


# ------------------------------------------------------------------------- trend
def trend_result(
    session: Session,
    indicator_id: str,
    geo_code: str,
    *,
    sex: str | None = None,
    age_group: str | None = None,
    period_range: int | None = None,
    persist: bool = False,
) -> dict[str, Any]:
    meta = indicator_meta(session, indicator_id)
    sex = sex or default_dimension(session, indicator_id)[0]
    age_group = age_group or default_dimension(session, indicator_id)[1]
    period_range = period_range or default_range(session, indicator_id)
    rows = queries.fetch_observations(
        session,
        queries.observations_query(
            session,
            indicator_id,
            geo_codes=[geo_code],
            geo_type=None,
            sex=sex,
            age_group=age_group,
            period_range=period_range,
            exclude_terminated=False,
        ),
    )
    if not rows:
        raise LookupError(f"no observations for {indicator_id} / {geo_code}")
    geo = geo_meta(session, geo_code)
    points = [
        {
            "period_start_year": o.period_start_year,
            "period_end_year": o.period_end_year,
            "period_label": o.period_label,
            "value": float(o.value) if o.value is not None else None,
            "lower_ci_95": float(o.lower_ci_95) if o.lower_ci_95 is not None else None,
            "upper_ci_95": float(o.upper_ci_95) if o.upper_ci_95 is not None else None,
            "status": o.status.value,
            "value_note": o.value_note,
            "is_provisional": o.is_provisional,
            "is_proxy": o.is_proxy,
            "count": float(o.count) if o.count is not None else None,
            "denominator": float(o.denominator) if o.denominator is not None else None,
        }
        for o in rows
    ]
    stats = trend(points)
    snaps = _provenance(session, rows)
    warnings = [NON_CLINICAL]
    if any(p["is_provisional"] for p in points if p["value"] is not None):
        warnings.append("Some points are based on provisional source data and may be revised.")
    if any(p["is_proxy"] for p in points):
        warnings.append("Some points are combined-area or proxy values flagged by the source.")
    if stats["gaps"]:
        warnings.append("The series has gaps (suppressed or unpublished periods); no interpolation was applied.")
    if geo is not None and geo.valid_to is not None:
        warnings.append(
            f"Geography {geo.geo_name} ({geo_code}) was terminated on {geo.valid_to}; series retained for history."
        )
    result = {
        "indicator": _indicator_envelope(meta),
        "geography": _geo_envelope(geo, geo_code),
        "sex": sex,
        "age_group": age_group,
        "period_range_years": period_range,
        "points": points,
        "statistics": stats,
        "unit": meta.unit,
        "provenance": snaps,
        "warnings": warnings,
    }
    if persist:
        _persist(
            session,
            "trend",
            {
                "indicator_id": indicator_id,
                "geo_code": geo_code,
                "sex": sex,
                "age_group": age_group,
                "period_range": period_range,
            },
            [indicator_id],
            {"only_observed_values_used_for_statistics": True, "include_terminated_geography": True},
            stats["n_observed"],
            {k: v for k, v in result.items() if k != "points"},
            warnings,
            snaps,
            stats["method_version"],
        )
    return result


# --------------------------------------------------------------------- comparison
def comparison_result(
    session: Session,
    indicator_id: str,
    *,
    period_start: int,
    period_range: int | None = None,
    nation: str = "E92000001",
    sex: str | None = None,
    age_group: str | None = None,
    persist: bool = False,
) -> dict[str, Any]:
    meta = indicator_meta(session, indicator_id)
    sex = sex or default_dimension(session, indicator_id)[0]
    age_group = age_group or default_dimension(session, indicator_id)[1]
    period_range = period_range or default_range(session, indicator_id)
    rows = queries.fetch_observations(
        session,
        queries.observations_query(
            session,
            indicator_id,
            nation=nation,
            sex=sex,
            age_group=age_group,
            period_range=period_range,
            year_from=period_start,
            year_to=period_start,
        ),
    )
    names = dict(session.execute(select(Geography.geo_code, Geography.geo_name)).all())
    areas: list[dict[str, Any]] = [
        {
            "geo_code": o.geo_code,
            "geo_name": names.get(o.geo_code, o.geo_code),
            "value": float(o.value) if o.value is not None else None,
            "lower_ci_95": float(o.lower_ci_95) if o.lower_ci_95 is not None else None,
            "upper_ci_95": float(o.upper_ci_95) if o.upper_ci_95 is not None else None,
            "status": o.status.value,
            "value_note": o.value_note,
            "is_provisional": o.is_provisional,
            "is_proxy": o.is_proxy,
            "count": float(o.count) if o.count is not None else None,
        }
        for o in rows
    ]
    observed = [a["value"] for a in areas if a["value"] is not None]
    stats = descriptive(observed)
    cov = _coverage_counts(areas)
    snaps = _provenance(session, rows)
    ranked = sorted(
        (a for a in areas if a["value"] is not None and not a["is_proxy"]), key=lambda a: a["value"], reverse=True
    )
    for i, a in enumerate(ranked, 1):
        a["rank_high_to_low"] = i
    warnings = [
        NON_CLINICAL,
        "Rank is by value high-to-low and says nothing about which is 'better' (see polarity); "
        "combined/proxy values are not ranked.",
    ]
    if cov["n_suppressed"] or cov["n_missing"]:
        warnings.append(
            f"{cov['n_suppressed']} suppressed and {cov['n_missing']} missing values are excluded from the summary."
        )
    result = {
        "indicator": _indicator_envelope(meta),
        "period": {
            "period_start_year": period_start,
            "period_range_years": period_range,
            "label": rows[0].period_label if rows else str(period_start),
        },
        "nation": nation,
        "sex": sex,
        "age_group": age_group,
        "unit": meta.unit,
        "n_areas": len(areas),
        "coverage": cov,
        "areas": sorted(areas, key=lambda a: (a["value"] is None, -(a["value"] or 0))),
        "statistics": stats,
        "provenance": snaps,
        "warnings": warnings,
    }
    if persist:
        _persist(
            session,
            "comparison",
            {"indicator_id": indicator_id, "period_start": period_start, "nation": nation},
            [indicator_id],
            {"period_range": period_range, "sex": sex, "age_group": age_group},
            stats["n"],
            stats,
            warnings,
            snaps,
            stats["method_version"],
        )
    return result


def _coverage_counts(areas: list[dict[str, Any]]) -> dict[str, int]:
    c = {"n_observed": 0, "n_suppressed": 0, "n_missing": 0, "n_not_published": 0, "n_provisional": 0, "n_proxy": 0}
    for a in areas:
        c[
            {
                "observed": "n_observed",
                "suppressed": "n_suppressed",
                "missing": "n_missing",
                "not_published": "n_not_published",
            }[a["status"]]
        ] += 1
        c["n_provisional"] += int(a["is_provisional"])
        c["n_proxy"] += int(a["is_proxy"])
    return c


# -------------------------------------------------------------------- association
def association_result(
    session: Session,
    indicator_x: str,
    indicator_y: str,
    *,
    period_start: int,
    period_range: int | None = None,
    nation: str = "E92000001",
    sex: str | None = None,
    age_group: str | None = None,
    persist: bool = False,
) -> dict[str, Any]:
    mx, my = indicator_meta(session, indicator_x), indicator_meta(session, indicator_y)
    rx = period_range or default_range(session, indicator_x)
    ry = period_range or default_range(session, indicator_y)
    gate = comparability_gate(mx, my, rx, ry, mx.nation_scope, my.nation_scope)
    if not gate["allowed"]:
        raise NotComparableError(gate["reasons"], gate)
    dx, dy = default_dimension(session, indicator_x), default_dimension(session, indicator_y)
    sx, ax = (sex or dx[0], age_group or dx[1])
    sy, ay = (sex or dy[0], age_group or dy[1])
    rows_x = queries.fetch_observations(
        session,
        queries.observations_query(
            session,
            indicator_x,
            nation=nation,
            geo_type=GeoType.upper_tier_la,
            sex=sx,
            age_group=ax,
            period_range=rx,
            year_from=period_start,
            year_to=period_start,
        ),
    )
    rows_y = queries.fetch_observations(
        session,
        queries.observations_query(
            session,
            indicator_y,
            nation=nation,
            geo_type=GeoType.upper_tier_la,
            sex=sy,
            age_group=ay,
            period_range=ry,
            year_from=period_start,
            year_to=period_start,
        ),
    )
    vx = {o.geo_code: float(o.value) for o in rows_x if o.status == ObservationStatus.observed and o.value is not None}
    vy = {o.geo_code: float(o.value) for o in rows_y if o.status == ObservationStatus.observed and o.value is not None}
    common = sorted(set(vx) & set(vy))
    names = dict(session.execute(select(Geography.geo_code, Geography.geo_name)).all())
    pairs = [{"geo_code": g, "geo_name": names.get(g, g), "x": vx[g], "y": vy[g]} for g in common]
    res = association([p["x"] for p in pairs], [p["y"] for p in pairs])
    snaps = _provenance(session, rows_x + rows_y)
    warnings = [NON_CLINICAL, res["warning"]]
    if len(common) < len(vx) or len(common) < len(vy):
        warnings.append(f"Complete-case analysis: {len(vx)} x-values and {len(vy)} y-values, {len(common)} paired.")
    if mx.comparability_note:
        warnings.append(f"{mx.short_name or mx.name}: {mx.comparability_note}")
    if my.comparability_note:
        warnings.append(f"{my.short_name or my.name}: {my.comparability_note}")
    result = {
        "x": _indicator_envelope(mx),
        "y": _indicator_envelope(my),
        "dimension_x": {"sex": sx, "age_group": ax, "period_range_years": rx},
        "dimension_y": {"sex": sy, "age_group": ay, "period_range_years": ry},
        "period_start_year": period_start,
        "nation": nation,
        "n_x": len(vx),
        "n_y": len(vy),
        "pairs": pairs,
        "statistics": res,
        "provenance": snaps,
        "warnings": warnings,
    }
    if persist:
        _persist(
            session,
            "association",
            {"indicator_x": indicator_x, "indicator_y": indicator_y, "period_start": period_start, "nation": nation},
            [indicator_x, indicator_y],
            {"complete_case": True, "geo_type": "upper_tier_la"},
            res["n_paired"],
            res,
            warnings,
            snaps,
            res["method_version"],
        )
    return result


# ----------------------------------------------------------------------- forecast
def forecast_evaluate(
    session: Session,
    indicator_id: str,
    geo_code: str,
    *,
    sex: str | None = None,
    age_group: str | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    settings = get_settings()
    meta = indicator_meta(session, indicator_id)
    sex = sex or default_dimension(session, indicator_id)[0]
    age_group = age_group or default_dimension(session, indicator_id)[1]
    rows = queries.fetch_observations(
        session,
        queries.observations_query(
            session,
            indicator_id,
            geo_codes=[geo_code],
            geo_type=None,
            sex=sex,
            age_group=age_group,
            period_range=1,
            exclude_terminated=False,
        ),
    )
    years = [o.period_start_year for o in rows if o.status == ObservationStatus.observed]
    values = [float(o.value) for o in rows if o.status == ObservationStatus.observed and o.value is not None]
    versions = {o.indicator_version for o in rows}
    ranges = sorted({o.period_range_years for o in rows})
    elig = forecasting.eligibility(
        years,
        ranges,
        versions,
        {
            "min_observations": settings.forecast_min_observations,
            "min_holdout": settings.forecast_min_holdout,
            "min_train": settings.forecast_min_train,
        },
    )
    snaps = _provenance(session, rows)
    geo = geo_meta(session, geo_code)
    series_key = f"{sex}|{age_group}|1y"
    base = {
        "indicator": _indicator_envelope(meta),
        "geography": _geo_envelope(geo, geo_code),
        "series_key": series_key,
        "sex": sex,
        "age_group": age_group,
        "unit": meta.unit,
        "eligibility": elig,
        "provenance": snaps,
    }
    if not elig["eligible"]:
        decision = ForecastDecision.ineligible
        result = {
            **base,
            "decision": decision.value,
            "backtest": None,
            "forecast": None,
            "warnings": [
                NON_CLINICAL,
                "Series not eligible for forecasting: "
                + ", ".join(elig["reasons"])
                + ". Descriptive statistics remain available.",
            ],
        }
        bt: dict[str, Any] = {"folds": [], "metrics": {}, "rule": {}}
        metrics: dict[str, Any] = {"baseline": {}, "candidate": {}}
        fc = None
    else:
        bt = forecasting.backtest(years, values, elig["thresholds"])
        promoted = bt["rule"]["promoted"]
        decision = ForecastDecision.promoted if promoted else ForecastDecision.rejected
        fc = forecasting.next_year_forecast(years, values)
        result = {
            **base,
            "decision": decision.value,
            "backtest": bt,
            "forecast": fc,
            "warnings": [
                NON_CLINICAL,
                "One-year-ahead exploratory forecast evaluated against a naive baseline; not an "
                "official projection and not a public-health recommendation.",
            ],
        }
        metrics = bt["metrics"]
    if persist:
        existing = (
            session.execute(
                select(ForecastRun).where(
                    ForecastRun.indicator_id == indicator_id,
                    ForecastRun.geo_code == geo_code,
                    ForecastRun.series_key == series_key,
                    ForecastRun.code_version == __version__,
                )
            )
            .scalars()
            .first()
        )
        values_row = {
            "indicator_version": meta.version,
            "eligibility_json": elig,
            "splits_json": bt.get("folds", []),
            "baseline_name": "naive (last observation carried forward)",
            "baseline_metrics_json": metrics.get("baseline", {}),
            "candidate_name": "drift (OLS trend)",
            "candidate_metrics_json": metrics.get("candidate", {}),
            "decision": decision.value,
            "leakage_checks_json": {
                "expanding_window": True,
                "train_strictly_before_test": True,
                "min_train": settings.forecast_min_train,
                "transformations_fit_on_train_only": True,
            },
            "forecast_json": fc,
            "snapshot_refs_json": [r["snapshot_id"] for r in snaps],
            "generated_at": datetime.now(UTC),
        }
        if existing is None:
            session.add(
                ForecastRun(
                    indicator_id=indicator_id,
                    geo_code=geo_code,
                    series_key=series_key,
                    code_version=__version__,
                    **values_row,
                )
            )
        else:
            for k, v in values_row.items():
                setattr(existing, k, v)
        session.flush()
    return result


def forecast_summary(session: Session) -> dict[str, Any]:
    # counts are exact aggregates over every run; only the sample lists are bounded
    counts = session.execute(select(ForecastRun.decision, func.count()).group_by(ForecastRun.decision)).all()
    by_decision = {str(k): int(v) for k, v in counts}
    runs = queries.forecast_runs(session)
    return {
        "total_runs": sum(by_decision.values()),
        "by_decision": by_decision,
        "promoted": [_forecast_envelope(r) for r in runs if r.decision == "promoted"][:50],
        "sample_rejected": [_forecast_envelope(r) for r in runs if r.decision == "rejected"][:10],
    }


def _forecast_envelope(r: ForecastRun) -> dict[str, Any]:
    return {
        "run_id": str(r.run_id),
        "indicator_id": r.indicator_id,
        "geo_code": r.geo_code,
        "series_key": r.series_key,
        "decision": r.decision,
        "baseline_mae": r.baseline_metrics_json.get("mae"),
        "candidate_mae": r.candidate_metrics_json.get("mae"),
        "forecast": r.forecast_json,
        "generated_at": r.generated_at.isoformat(),
    }


def _indicator_envelope(meta: IndicatorVersion) -> dict[str, Any]:
    return {
        "indicator_id": meta.indicator_id,
        "version": meta.version,
        "name": meta.name,
        "short_name": meta.short_name,
        "unit": meta.unit,
        "value_type": meta.value_type,
        "year_type": meta.year_type,
        "estimate_type": meta.estimate_type,
        "ci_method": meta.ci_method,
        "domain": meta.domain,
        "topic": meta.topic,
        "nation_scope": meta.nation_scope,
        "comparability_note": meta.comparability_note,
        "data_source_note": meta.data_source_note,
        "license_note": meta.license_note,
    }


def _geo_envelope(geo: Geography | None, code: str) -> dict[str, Any]:
    if geo is None:
        return {"geo_code": code, "geo_name": None}
    return {
        "geo_code": geo.geo_code,
        "geo_name": geo.geo_name,
        "geo_type": geo.geo_type.value,
        "nation_code": geo.nation_code,
        "parent_geo_code": geo.parent_geo_code,
        "boundary_vintage": geo.boundary_vintage,
        "valid_to": geo.valid_to.isoformat() if geo.valid_to else None,
        "succeeded_by": (geo.metadata_json or {}).get("succeeded_by") if isinstance(geo.metadata_json, dict) else None,
    }
