"""Batch analytics executed offline (CLI): forecast eligibility + backtests for every
annual series, persisted as forecast_run rows that the API serves read-only."""

from __future__ import annotations

from collections import Counter
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vectora.db.models import ForecastRun, Observation
from vectora.enums import ObservationStatus
from vectora.logging import get_logger
from vectora.services import analytics_service as A

logger = get_logger("vectora.batch")


def annual_series(session: Session, indicator_id: str) -> list[tuple[str, str, str]]:
    rows = session.execute(
        select(Observation.geo_code, Observation.sex, Observation.age_group)
        .where(Observation.indicator_id == indicator_id, Observation.period_range_years == 1)
        .distinct()
    ).all()
    return sorted({(g, s, a) for g, s, a in rows})


def run_all_forecasts(session: Session, indicator_ids: list[str] | None = None) -> dict[str, Any]:
    """Evaluate every annual (geo, sex, age) series of the given indicators (all UK local
    indicators when None). Each evaluation is persisted; results are never promoted unless
    the pre-declared backtest rule passes."""
    if indicator_ids is None:
        indicator_ids = [
            i
            for (i,) in session.execute(
                select(Observation.indicator_id).where(Observation.indicator_id.notlike("WB_WDI:%")).distinct()
            )
        ]
    decisions: Counter[str] = Counter()
    evaluated = 0
    for ind in sorted(indicator_ids):
        for geo, sex, age in annual_series(session, ind):
            try:
                res = A.forecast_evaluate(session, ind, geo, sex=sex, age_group=age)
            except Exception as exc:
                logger.warning("forecast evaluation failed", extra={"indicator": ind, "status": repr(exc)[:200]})
                decisions["error"] += 1
                continue
            decisions[res["decision"]] += 1
            evaluated += 1
        session.flush()
    session.flush()
    summary = {
        "evaluated": evaluated,
        "by_decision": dict(decisions),
        "promoted_runs": [
            {
                "indicator_id": r.indicator_id,
                "geo_code": r.geo_code,
                "series_key": r.series_key,
                "baseline_mae": r.baseline_metrics_json.get("mae"),
                "candidate_mae": r.candidate_metrics_json.get("mae"),
                "forecast": r.forecast_json,
            }
            for r in session.execute(select(ForecastRun).where(ForecastRun.decision == "promoted")).scalars().all()
        ],
    }
    logger.info("forecast batch complete", extra={"status": summary["by_decision"]})
    return summary


def run_headline_analyses(session: Session) -> dict[str, Any]:
    """Persist provenance records (analysis_run rows) for the headline analyses served by the
    API: the national-level trend of every indicator that has national rows, and a
    cross-area comparison at the latest observed period. GET requests never write;
    the CLI runs this offline so the audit trail exists without per-request writes."""
    persisted: Counter[str] = Counter()
    series = session.execute(
        select(Observation.indicator_id, Observation.geo_code, Observation.sex, Observation.age_group)
        .where(Observation.geo_code == Observation.nation_code, Observation.status == ObservationStatus.observed)
        .distinct()
    ).all()
    for indicator_id, geo_code, sex, age_group in sorted(set(series)):
        try:
            A.trend_result(session, indicator_id, geo_code, sex=sex, age_group=age_group, persist=True)
            persisted["trend"] += 1
        except Exception as exc:  # a headline record must never block the batch
            logger.warning("headline trend failed", extra={"indicator": indicator_id, "status": repr(exc)[:200]})
    latest = session.execute(
        select(Observation.indicator_id, func.max(Observation.period_start_year))
        .where(Observation.geo_code != Observation.nation_code, Observation.status == ObservationStatus.observed)
        .group_by(Observation.indicator_id)
    ).all()
    for indicator_id, year in sorted(latest):
        try:
            A.comparison_result(session, indicator_id, period_start=int(year), persist=True)
            persisted["comparison"] += 1
        except Exception as exc:
            logger.warning("headline comparison failed", extra={"indicator": indicator_id, "status": repr(exc)[:200]})
    session.flush()
    logger.info("headline analyses persisted", extra={"status": dict(persisted)})
    return {"persisted": dict(persisted)}


def headline_stats(session: Session) -> dict[str, Any]:
    """Lightweight overview figures for the landing page (counts from the database)."""
    from sqlalchemy import func

    from vectora.db.models import Geography, IndicatorVersion, Source

    n_obs = session.execute(
        select(func.count()).select_from(Observation).where(Observation.status == ObservationStatus.observed)
    ).scalar_one()
    n_sup = session.execute(
        select(func.count()).select_from(Observation).where(Observation.status == ObservationStatus.suppressed)
    ).scalar_one()
    n_miss = session.execute(
        select(func.count())
        .select_from(Observation)
        .where(Observation.status.in_([ObservationStatus.missing, ObservationStatus.not_published]))
    ).scalar_one()
    nations = dict(
        session.execute(
            select(Geography.nation_code, func.count())
            .where(Geography.geo_type == "upper_tier_la", Geography.valid_to.is_(None))
            .group_by(Geography.nation_code)
        ).all()
    )
    return {
        "observations_observed": int(n_obs),
        "observations_suppressed": int(n_sup),
        "observations_missing": int(n_miss),
        "current_upper_tier_areas_by_nation": {k: int(v) for k, v in nations.items()},
        "indicators": int(
            session.execute(
                select(func.count()).select_from(IndicatorVersion).where(IndicatorVersion.valid_to.is_(None))
            ).scalar_one()
        ),
        "sources": int(session.execute(select(func.count()).select_from(Source)).scalar_one()),
        "forecast_runs_by_decision": dict(
            session.execute(select(ForecastRun.decision, func.count()).group_by(ForecastRun.decision)).all()
        ),
    }
