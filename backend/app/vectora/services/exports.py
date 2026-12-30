"""CSV exports with reproducibility manifests (REQ-09 / UX-07).

Every export embeds indicator, geography, period, filters, units, source/snapshot
references, method and software versions; a manifest row is persisted and the
content hash is returned in headers so the file can be verified later.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from vectora import __version__
from vectora.analytics.methods import METHOD_VERSIONS
from vectora.db.models import ExportManifest, SourceSnapshot
from vectora.services import queries
from vectora.services.analytics_service import association_result, comparison_result, trend_result

CRLF = "\r\n"


def _csv(rows: list[dict[str, Any]], columns: list[str] | None = None) -> bytes:
    buf = io.StringIO()
    cols = columns or (list(rows[0].keys()) if rows else [])
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator=CRLF, extrasaction="ignore")
    w.writeheader()
    for r in rows:
        w.writerow({c: (json.dumps(r.get(c)) if isinstance(r.get(c), (dict, list)) else r.get(c)) for c in cols})
    return buf.getvalue().encode("utf-8")


def _manifest_common() -> dict[str, Any]:
    return {
        "software_version": __version__,
        "method_versions": dict(METHOD_VERSIONS),
        "generated_at": datetime.now(UTC).isoformat(),
        "notice": "Research and portfolio use only; not clinical advice.",
    }


def export_observations(
    session: Session,
    indicator_id: str,
    geo_codes: list[str] | None,
    sex: str | None,
    age_group: str | None,
    period_range: int | None,
    year_from: int | None,
    year_to: int | None,
) -> tuple[bytes, dict[str, Any]]:
    stmt = queries.observations_query(
        session,
        indicator_id,
        geo_codes=geo_codes,
        geo_type=None,
        sex=sex,
        age_group=age_group,
        period_range=period_range,
        year_from=year_from,
        year_to=year_to,
        exclude_terminated=False,
    )
    rows = session.execute(stmt.limit(queries.MAX_ROWS)).scalars().all()
    snaps = (
        {
            s.snapshot_id: s
            for s in session.execute(
                queries.select(SourceSnapshot).where(SourceSnapshot.snapshot_id.in_({o.snapshot_id for o in rows}))
            )
            .scalars()
            .all()
        }
        if rows
        else {}
    )
    data = [
        {
            "indicator_id": o.indicator_id,
            "indicator_version": o.indicator_version,
            "geo_code": o.geo_code,
            "nation_code": o.nation_code,
            "sex": o.sex,
            "age_group": o.age_group,
            "period_label": o.period_label,
            "period_start_year": o.period_start_year,
            "period_end_year": o.period_end_year,
            "period_range_years": o.period_range_years,
            "value": float(o.value) if o.value is not None else "",
            "lower_ci_95": o.lower_ci_95,
            "upper_ci_95": o.upper_ci_95,
            "count": o.count,
            "denominator": o.denominator,
            "status": o.status.value,
            "value_note": o.value_note or "",
            "is_provisional": o.is_provisional,
            "is_proxy": o.is_proxy,
            "snapshot_id": str(o.snapshot_id),
            "source_raw_sha256": snaps[o.snapshot_id].raw_sha256 if o.snapshot_id in snaps else "",
        }
        for o in rows
    ]
    params = {
        "indicator_id": indicator_id,
        "geo_codes": geo_codes,
        "sex": sex,
        "age_group": age_group,
        "period_range": period_range,
        "year_from": year_from,
        "year_to": year_to,
    }
    return _csv(data), {
        "export_type": "observations",
        "parameters": params,
        "snapshot_refs": sorted({str(o.snapshot_id) for o in rows}),
        "row_count": len(data),
        **_manifest_common(),
    }


def export_trend(
    session: Session, indicator_id: str, geo_code: str, sex: str | None, age_group: str | None, period_range: int | None
) -> tuple[bytes, dict[str, Any]]:
    res = trend_result(session, indicator_id, geo_code, sex=sex, age_group=age_group, period_range=period_range)
    data = [
        {
            **{
                k: p[k]
                for k in (
                    "period_start_year",
                    "period_end_year",
                    "period_label",
                    "value",
                    "lower_ci_95",
                    "upper_ci_95",
                    "status",
                    "value_note",
                    "is_provisional",
                    "is_proxy",
                    "count",
                    "denominator",
                )
            },
            "indicator_id": indicator_id,
            "geo_code": geo_code,
            "sex": res["sex"],
            "age_group": res["age_group"],
            "unit": res["unit"],
        }
        for p in res["points"]
    ]
    return _csv(data), {
        "export_type": "trend",
        "parameters": {
            "indicator_id": indicator_id,
            "geo_code": geo_code,
            "sex": res["sex"],
            "age_group": res["age_group"],
            "period_range": res["period_range_years"],
        },
        "snapshot_refs": [s["snapshot_id"] for s in res["provenance"]],
        "row_count": len(data),
        **_manifest_common(),
    }


def export_comparison(
    session: Session,
    indicator_id: str,
    period_start: int,
    period_range: int | None,
    nation: str,
    sex: str | None,
    age_group: str | None,
) -> tuple[bytes, dict[str, Any]]:
    res = comparison_result(
        session,
        indicator_id,
        period_start=period_start,
        period_range=period_range,
        nation=nation,
        sex=sex,
        age_group=age_group,
    )
    data = [
        {
            "indicator_id": indicator_id,
            "period_start_year": period_start,
            "period_range_years": res["period"]["period_range_years"],
            "geo_code": a["geo_code"],
            "geo_name": a["geo_name"],
            "value": a["value"] if a["value"] is not None else "",
            "lower_ci_95": a["lower_ci_95"],
            "upper_ci_95": a["upper_ci_95"],
            "status": a["status"],
            "value_note": a["value_note"] or "",
            "is_proxy": a["is_proxy"],
            "rank_high_to_low": a.get("rank_high_to_low", ""),
            "unit": res["unit"],
        }
        for a in res["areas"]
    ]
    return _csv(data), {
        "export_type": "comparison",
        "parameters": {
            "indicator_id": indicator_id,
            "period_start": period_start,
            "nation": nation,
            "sex": res["sex"],
            "age_group": res["age_group"],
        },
        "snapshot_refs": [s["snapshot_id"] for s in res["provenance"]],
        "row_count": len(data),
        **_manifest_common(),
    }


def export_association(
    session: Session, indicator_x: str, indicator_y: str, period_start: int, period_range: int | None, nation: str
) -> tuple[bytes, dict[str, Any]]:
    res = association_result(
        session, indicator_x, indicator_y, period_start=period_start, period_range=period_range, nation=nation
    )
    data = [
        {"indicator_x": indicator_x, "indicator_y": indicator_y, "period_start_year": period_start, **p}
        for p in res["pairs"]
    ]
    return _csv(data), {
        "export_type": "association",
        "parameters": {
            "indicator_x": indicator_x,
            "indicator_y": indicator_y,
            "period_start": period_start,
            "nation": nation,
            "statistics": res["statistics"],
        },
        "snapshot_refs": [s["snapshot_id"] for s in res["provenance"]],
        "row_count": len(data),
        **_manifest_common(),
    }


def export_forecasts(session: Session, decision: str | None) -> tuple[bytes, dict[str, Any]]:
    runs = [r for r in queries.forecast_runs(session, limit=10_000) if decision is None or r.decision == decision]
    data = [
        {
            "run_id": str(r.run_id),
            "indicator_id": r.indicator_id,
            "geo_code": r.geo_code,
            "series_key": r.series_key,
            "decision": r.decision,
            "n_observations": r.eligibility_json.get("n_observations"),
            "baseline": r.baseline_name,
            "baseline_mae": r.baseline_metrics_json.get("mae"),
            "baseline_rmse": r.baseline_metrics_json.get("rmse"),
            "candidate": r.candidate_name,
            "candidate_mae": r.candidate_metrics_json.get("mae"),
            "candidate_rmse": r.candidate_metrics_json.get("rmse"),
            "test_years": ",".join(str(f.get("test_year")) for f in r.splits_json),
            "folds_candidate_wins": sum(
                1 for f in r.splits_json if f.get("abs_error_drift", 1e9) < f.get("abs_error_naive", 1e9)
            ),
            "target_year": (r.forecast_json or {}).get("target_year"),
            "naive_forecast": (r.forecast_json or {}).get("naive"),
            "drift_forecast": (r.forecast_json or {}).get("drift"),
            "snapshot_refs": ",".join(r.snapshot_refs_json or []),
            "generated_at": r.generated_at.isoformat(),
        }
        for r in runs
    ]
    return _csv(data), {
        "export_type": "forecasts",
        "parameters": {"decision": decision},
        "snapshot_refs": sorted({s for r in runs for s in (r.snapshot_refs_json or [])}),
        "row_count": len(data),
        **_manifest_common(),
    }


def export_coverage(session: Session, indicator_id: str) -> tuple[bytes, dict[str, Any]]:
    rows = [
        c for c in queries.coverage_for(session, indicator_id) if c.geo_type.value in ("upper_tier_la", "world_country")
    ]
    data = [
        {
            "indicator_id": c.indicator_id,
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
            "snapshot_refs": ",".join(c.snapshot_ids or []),
        }
        for c in rows
    ]
    return _csv(data), {
        "export_type": "coverage",
        "parameters": {"indicator_id": indicator_id},
        "snapshot_refs": sorted({s for c in rows for s in (c.snapshot_ids or [])}),
        "row_count": len(data),
        **_manifest_common(),
    }


def persist_manifest(session: Session, meta: dict[str, Any], content: bytes) -> ExportManifest:
    digest = hashlib.sha256(content).hexdigest()
    row = ExportManifest(
        export_type=meta["export_type"],
        parameters_json=meta["parameters"],
        snapshot_refs_json=meta.get("snapshot_refs"),
        method_versions_json=meta["method_versions"],
        software_version=meta["software_version"],
        row_count=meta["row_count"],
        content_sha256=digest,
        file_format="csv",
        generated_at=datetime.now(UTC),
    )
    session.add(row)
    session.flush()
    return row


def get_manifest(session: Session, export_id: UUID) -> ExportManifest | None:
    return session.get(ExportManifest, export_id)
