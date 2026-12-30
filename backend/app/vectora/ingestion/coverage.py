"""Coverage and missingness summaries per indicator, nation, geography type and
period range.

Denominators (total areas) come from the authoritative ONS register rather than
from the number of areas that happen to have data, so 'coverage' is honest.
International (World Bank) series are grouped as one 'WORLD' coverage unit.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vectora.db.models import CoverageStat, Geography, GeoType, IndicatorVersion, Observation

_BUCKET = {"observed": "obs", "suppressed": "sup", "missing": "mis", "not_published": "np"}
WORLD = "WORLD"


COVERAGE_TYPES = (GeoType.upper_tier_la, GeoType.world_country)


def _expected_areas(session: Session, geo_type: GeoType, nation: str) -> int:
    """Current (not terminated) areas of that type and nation per the authoritative register."""
    stmt = (
        select(func.count()).select_from(Geography).where(Geography.geo_type == geo_type, Geography.valid_to.is_(None))
    )
    if geo_type != GeoType.world_country:
        stmt = stmt.where(Geography.nation_code == nation)
    return int(session.execute(stmt).scalar_one() or 0)


def compute_coverage(
    session: Session, indicator_ids: list[str] | None = None, run_id: UUID | None = None
) -> list[CoverageStat]:
    """(Re)compute coverage for the given indicators (all when None); updates in place."""
    filters = [Observation.indicator_id.in_(indicator_ids)] if indicator_ids else []
    rows = session.execute(
        select(
            Observation.indicator_id,
            Observation.geo_code,
            Observation.nation_code,
            Observation.period_start_year,
            Observation.period_range_years,
            Observation.status,
        ).where(*filters)
    ).all()
    geo_types = dict(session.execute(select(Geography.geo_code, Geography.geo_type)).all())
    versions = dict(
        session.execute(
            select(IndicatorVersion.indicator_id, func.max(IndicatorVersion.version)).group_by(
                IndicatorVersion.indicator_id
            )
        ).all()
    )

    acc: dict[tuple[str, str, GeoType, int], dict[str, dict[int, set[str]]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(set))
    )
    for ind, geo, nation, start, rng, status in rows:
        gt = geo_types.get(geo)
        if gt is None or gt not in COVERAGE_TYPES:
            continue
        nation_key = WORLD if gt == GeoType.world_country else nation
        acc[(ind, nation_key, gt, int(rng))][_BUCKET[status.value]][int(start)].add(geo)

    out: list[CoverageStat] = []
    for (ind, nation, gt, rng), d in sorted(acc.items()):
        starts = sorted({s for b in d.values() for s in b})
        areas_with_data = set().union(*d["obs"].values()) if d["obs"] else set()
        total = _expected_areas(session, gt, nation)
        snapshot_ids = sorted(
            str(s)
            for s in session.execute(
                select(Observation.snapshot_id)
                .where(Observation.indicator_id == ind, Observation.period_range_years == rng)
                .distinct()
            ).scalars()
        )
        values: dict[str, Any] = {
            "indicator_version": versions.get(ind, 1),
            "total_areas": total,
            "areas_with_data": len(areas_with_data),
            "n_observed": sum(len(v) for v in d["obs"].values()),
            "n_missing": sum(len(v) for v in d["mis"].values()),
            "n_suppressed": sum(len(v) for v in d["sup"].values()),
            "n_not_published": sum(len(v) for v in d["np"].values()),
            "first_period_start": starts[0] if starts else None,
            "last_period_start": starts[-1] if starts else None,
            "n_periods": len(starts),
            "snapshot_ids": snapshot_ids,
            "run_id": run_id,
        }
        row = session.execute(
            select(CoverageStat).where(
                CoverageStat.indicator_id == ind,
                CoverageStat.geo_type == gt,
                CoverageStat.nation_code == nation,
                CoverageStat.period_range_years == rng,
            )
        ).scalar_one_or_none()
        if row is None:
            row = CoverageStat(indicator_id=ind, geo_type=gt, nation_code=nation, period_range_years=rng)
        for k, v in values.items():
            setattr(row, k, v)
        session.add(row)
        out.append(row)
    session.flush()
    return out
