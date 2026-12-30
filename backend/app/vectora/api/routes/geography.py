"""Geography: nations, areas (register with boundary vintage), hierarchy."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from vectora.api.app import SessionDep, pagination_meta, require_pagination
from vectora.api.errors import ApiError
from vectora.db.models import Geography, GeoHierarchy, Nation
from vectora.enums import GeoType
from vectora.schemas.api import GeographyDetail, GeographyList, GeographyOut
from vectora.services import queries

router = APIRouter(tags=["geography"])


def _out(g: Geography, nation_names: dict[str, str]) -> GeographyOut:
    meta = g.metadata_json if isinstance(g.metadata_json, dict) else {}
    return GeographyOut(
        geo_code=g.geo_code,
        geo_name=g.geo_name,
        geo_type=g.geo_type.value,
        nation_code=g.nation_code,
        nation_name=nation_names.get(g.nation_code or ""),
        parent_geo_code=g.parent_geo_code,
        boundary_vintage=g.boundary_vintage,
        valid_from=g.valid_from.isoformat() if g.valid_from else None,
        valid_to=g.valid_to.isoformat() if g.valid_to else None,
        succeeded_by=meta.get("succeeded_by"),
        status="terminated" if g.valid_to is not None else "current",
    )


@router.get("/nations", response_model=list[dict[str, Any]], operation_id="listNations")
def list_nations(session: Session = SessionDep) -> list[dict[str, Any]]:
    rows = session.execute(select(Nation).order_by(Nation.nation_code)).scalars().all()
    return [
        {
            "nation_code": n.nation_code,
            "name": n.name,
            "is_uk_aggregate": n.is_uk_aggregate,
            "current_upper_tier_areas": int(
                session.execute(
                    select(func.count())
                    .select_from(Geography)
                    .where(
                        Geography.geo_type == GeoType.upper_tier_la,
                        Geography.nation_code == n.nation_code,
                        Geography.valid_to.is_(None),
                    )
                ).scalar_one()
            ),
            "coverage_note": (
                "England: OHID Fingertips + ONS population. Wales: StatsWales population + ONS population. "
                "Scotland: NHS Scotland open data. Northern Ireland: no verified programmatic health source; "
                "register only. England-only data are never presented as UK-wide."
            ),
        }
        for n in rows
    ]


@router.get("/geographies", response_model=GeographyList, operation_id="listGeographies")
def list_geographies(
    nation: str | None = Query(
        None, description="GSS nation code (E92000001 England, W92000004 Wales, S92000003 Scotland, N92000002 NI)"
    ),
    geo_type: GeoType | None = Query(None),
    parent: str | None = Query(None, description="parent GSS code, e.g. a nation"),
    q: str | None = Query(None, min_length=2, max_length=100, description="name search (case-insensitive)"),
    include_terminated: bool = Query(False),
    page: int = Query(1, ge=1),
    page_size: int = Query(100, ge=1),
    session: Session = SessionDep,
) -> GeographyList:
    page, page_size = require_pagination(page, page_size)
    nations = dict(session.execute(select(Nation.nation_code, Nation.name)).all())
    stmt = select(Geography)
    if nation:
        stmt = stmt.where(Geography.nation_code == nation)
    if geo_type:
        stmt = stmt.where(Geography.geo_type == geo_type)
    if parent:
        stmt = stmt.join(GeoHierarchy, GeoHierarchy.child_geo_code == Geography.geo_code).where(
            GeoHierarchy.parent_geo_code == parent
        )
    if q:
        stmt = stmt.where(Geography.geo_name.ilike(f"%{q}%"))
    if not include_terminated:
        stmt = stmt.where(Geography.valid_to.is_(None))
    if not (nation or geo_type or parent or q):
        stmt = stmt.where(Geography.geo_type.in_([GeoType.upper_tier_la, GeoType.nation]))
    total = len(session.execute(stmt).scalars().all())
    rows = (
        session.execute(
            stmt.order_by(Geography.geo_type, Geography.geo_name).offset((page - 1) * page_size).limit(page_size)
        )
        .scalars()
        .all()
    )
    return GeographyList(pagination=pagination_meta(page, page_size, total), items=[_out(g, nations) for g in rows])


@router.get("/geographies/{geo_code}", response_model=GeographyDetail, operation_id="getGeography")
def get_geography(geo_code: str, session: Session = SessionDep) -> GeographyDetail:
    g = session.get(Geography, geo_code)
    if g is None:
        raise ApiError("NOT_FOUND", f"Unknown geography code '{geo_code}'", status=404)
    nations = dict(session.execute(select(Nation.nation_code, Nation.name)).all())
    parents = queries.geography_parents(session, geo_code)
    children: list[Geography] = []
    if g.geo_type in (GeoType.nation, GeoType.region):
        children = queries.geography_children(session, geo_code)
    meta = g.metadata_json if isinstance(g.metadata_json, dict) else {}
    note = (
        f"Code terminated on {g.valid_to.isoformat()}; succeeded by {meta.get('succeeded_by')}. "
        "Historical source series remain keyed on this code."
        if g.valid_to is not None
        else "Integration key is the GSS code; names are labels only."
    )
    return GeographyDetail(
        geography=_out(g, nations),
        parents=[_out(p, nations) for p in parents],
        children=[_out(c, nations) for c in children] or None,
        hierarchy_note=note,
    )
