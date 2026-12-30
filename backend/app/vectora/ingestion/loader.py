"""Database loading: source registry, nations, geographies, versioned indicators and
observations. All writes happen in one transaction per ingestion run; a failure rolls
the whole run back and leaves the previous published state untouched.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Any

from sqlalchemy import cast, delete, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from vectora.adapters.base import CanonicalRecord, IndicatorMeta, SourceAdapter
from vectora.db.models import (
    Geography,
    GeoHierarchy,
    GeoType,
    IndicatorVersion,
    Nation,
    Observation,
    Source,
    SourceSnapshot,
)
from vectora.enums import ObservationStatus

NATIONS = [
    ("E92000001", "England", False),
    ("W92000004", "Wales", False),
    ("S92000003", "Scotland", False),
    ("N92000002", "Northern Ireland", False),
    ("K02000001", "United Kingdom", True),
]

# Indicator metadata fields that trigger a new version when they change
_VERSIONED_FIELDS = (
    "name",
    "unit",
    "value_type",
    "definition",
    "denominator_note",
    "estimate_type",
    "year_type",
    "ci_method",
    "comparability_note",
)


def upsert_source(session: Session, adapter: SourceAdapter) -> Source:
    row = session.get(Source, adapter.source_id)
    values = {
        "code": adapter.code,
        "name": adapter.name,
        "publisher": adapter.publisher,
        "homepage_url": adapter.homepage_url,
        "api_base_url": adapter.api_base_url,
        "license_code": adapter.license_code,
        "license_url": adapter.license_url,
        "attribution_text": adapter.attribution_text,
        "terms_url": adapter.terms_url,
        "adapter_version": adapter.adapter_version,
        "adapter_class": type(adapter).__name__,
        "enabled": adapter.enabled,
        "notes": adapter.notes,
    }
    if row is None:
        row = Source(source_id=adapter.source_id, **values)
        session.add(row)
    else:
        for k, v in values.items():
            setattr(row, k, v)
    session.flush()
    return row


def upsert_nations(session: Session) -> None:
    for code, name, is_uk in NATIONS:
        row = session.get(Nation, code)
        if row is None:
            session.add(Nation(nation_code=code, name=name, is_uk_aggregate=is_uk))
        else:
            row.name, row.is_uk_aggregate = name, is_uk


def upsert_geographies(session: Session, geos: list[dict[str, Any]], source_id: str) -> int:
    """Upsert by GSS code. The same code can appear in two registers (e.g. a unitary
    authority is in both the district and the county/unitary register); entries that
    carry a parent (hierarchy information) take precedence.

    Two passes because the parent link is a self-referential foreign key: rows are
    written without parents first, then the parent links are set."""

    by_code: dict[str, dict[str, Any]] = {}
    for g in geos:
        cur = by_code.get(g["geo_code"])
        if cur is None or (cur.get("parent_geo_code") is None and g.get("parent_geo_code")):
            by_code[g["geo_code"]] = g
    cols = Geography.__mapper__.columns  # attribute name -> Column
    for g in by_code.values():
        values = {
            "geo_name": g["geo_name"],
            "geo_type": GeoType(g["geo_type"]),
            "nation_code": g.get("nation_code"),
            "parent_geo_code": None,
            "boundary_vintage": g["boundary_vintage"],
            "valid_from": g.get("valid_from"),
            "valid_to": g.get("valid_to"),
            "source_id": source_id,
            "metadata_json": g.get("metadata"),
        }
        stmt = pg_insert(Geography).values(geo_code=g["geo_code"], **values)
        # ON CONFLICT SET needs DB column keys and an explicitly typed JSONB value
        set_values = {
            cols[k].key: (cast(v, JSONB) if isinstance(cols[k].type, JSONB) else v) for k, v in values.items()
        }
        session.execute(stmt.on_conflict_do_update(index_elements=["geo_code"], set_=set_values))
    for code, g in by_code.items():
        parent = g.get("parent_geo_code")
        if parent and parent in by_code | {r["geo_code"]: r for r in geos}:
            session.execute(
                pg_insert(Geography)
                .values(
                    geo_code=code,
                    geo_name=g["geo_name"],
                    geo_type=GeoType(g["geo_type"]),
                    boundary_vintage=g["boundary_vintage"],
                )
                .on_conflict_do_update(index_elements=["geo_code"], set_={"parent_geo_code": parent})
            )
    session.flush()
    return len(by_code)


def upsert_hierarchy(session: Session, geos: list[dict[str, Any]], source_id: str) -> int:
    n = 0
    for g in geos:
        parent = g.get("parent_geo_code")
        if not parent:
            continue
        stmt = pg_insert(GeoHierarchy).values(
            parent_geo_code=parent,
            child_geo_code=g["geo_code"],
            hierarchy_type="administrative",
            boundary_vintage=g["boundary_vintage"],
            source_id=source_id,
        )
        session.execute(
            stmt.on_conflict_do_update(
                index_elements=["parent_geo_code", "child_geo_code", "hierarchy_type"],
                set_={"boundary_vintage": g["boundary_vintage"]},
            )
        )
        n += 1
    return n


def upsert_indicators(session: Session, metas: list[IndicatorMeta]) -> dict[str, int]:
    """Insert or version indicator definitions. Returns indicator_id -> version."""
    out: dict[str, int] = {}
    for m in metas:
        latest = (
            session.execute(
                select(IndicatorVersion)
                .where(IndicatorVersion.indicator_id == m.indicator_id)
                .order_by(IndicatorVersion.version.desc())
            )
            .scalars()
            .first()
        )
        if latest is not None:
            unchanged = all(getattr(latest, f) == getattr(m, f) for f in _VERSIONED_FIELDS)
            if unchanged:
                out[m.indicator_id] = latest.version
                continue
            latest.valid_to = dt.datetime.now(dt.UTC)
            new_version = latest.version + 1
        else:
            new_version = 1
        session.add(
            IndicatorVersion(
                indicator_id=m.indicator_id,
                version=new_version,
                source_code=m.source_code,
                source_indicator_code=m.source_indicator_code,
                name=m.name,
                short_name=m.short_name,
                definition=m.definition,
                unit=m.unit,
                value_type=m.value_type,
                denominator_note=m.denominator_note,
                estimate_type=m.estimate_type,
                year_type=m.year_type,
                typical_period_range_years=m.typical_period_range_years,
                polarity=m.polarity,
                ci_method=m.ci_method,
                domain=m.domain,
                topic=m.topic,
                nation_scope=m.nation_scope,
                comparability_note=m.comparability_note,
                license_note=m.license_note,
                data_source_note=m.data_source_note,
                metadata_json=m.metadata,
            )
        )
        session.flush()
        out[m.indicator_id] = new_version
    return out


def _dec(v: float | None) -> Decimal | None:
    return None if v is None else Decimal(str(v))


def record_to_row(
    r: CanonicalRecord, snapshot_id: Any, version_map: dict[str, int], transformation_version: str
) -> dict[str, Any]:
    iid = f"{r.source_code}:{r.source_indicator_code}"
    return {
        "snapshot_id": snapshot_id,
        "indicator_id": iid,
        "indicator_version": version_map[iid],
        "geo_code": r.geo_code,
        "nation_code": r.nation_code,
        "sex": r.sex,
        "age_group": r.age_group,
        "category_type": r.category_type,
        "category": r.category,
        "period_label": r.period.label,
        "period_start_year": r.period.start_year,
        "period_end_year": r.period.end_year,
        "period_range_years": r.period.range_years,
        "year_type": r.period.year_type,
        "value": _dec(r.value),
        "lower_ci_95": _dec(r.lower_ci_95),
        "upper_ci_95": _dec(r.upper_ci_95),
        "lower_ci_998": _dec(r.lower_ci_998),
        "upper_ci_998": _dec(r.upper_ci_998),
        "count": _dec(r.count),
        "denominator": _dec(r.denominator),
        "status": ObservationStatus(r.status),
        "value_note": r.value_note,
        "is_provisional": r.is_provisional,
        "is_proxy": r.is_proxy,
        "is_aggregated": r.is_aggregated,
        "has_caution_note": r.has_caution_note,
        "ci_missing": r.ci_missing,
        "transformation_version": transformation_version,
        "metadata_json": r.extra or None,
    }


def supersede_dataset_observations(
    session: Session, source_id: str, dataset_ref: str, keep_snapshot_id: Any
) -> list[str]:
    """Remove observations of older snapshots for the same dataset so the published
    state always reflects the newest capture. Raw bytes and snapshot rows are kept
    as immutable evidence. Returns the ids superseded."""
    older_ids = (
        session.execute(
            select(SourceSnapshot.snapshot_id).where(
                SourceSnapshot.source_id == source_id,
                SourceSnapshot.dataset_ref == dataset_ref,
                SourceSnapshot.snapshot_id != keep_snapshot_id,
            )
        )
        .scalars()
        .all()
    )
    if not older_ids:
        return []
    session.execute(delete(Observation).where(Observation.snapshot_id.in_(older_ids)))
    return [str(i) for i in older_ids]


def load_observations(
    session: Session,
    rows: list[dict[str, Any]],
    chunk: int = 2_000,  # 30 columns * 2000 rows < PostgreSQL's 65,535 parameter limit
) -> int:
    n = 0
    for i in range(0, len(rows), chunk):
        session.execute(pg_insert(Observation).values(rows[i : i + chunk]))
        n += len(rows[i : i + chunk])
    return n


def delete_observations_for_snapshots(session: Session, snapshot_ids: list[Any]) -> int:
    if not snapshot_ids:
        return 0
    result = session.execute(delete(Observation).where(Observation.snapshot_id.in_(snapshot_ids)))
    return int(getattr(result, "rowcount", 0) or 0)
