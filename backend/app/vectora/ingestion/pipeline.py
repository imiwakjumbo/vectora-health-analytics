"""Ingestion orchestration.

One run = one source = one transaction. If anything fails the transaction rolls
back and the previous published state is untouched.

  1. fetch captures -> immutable snapshot rows + raw bytes on disk
  2. upsert registry rows the adapter supplies itself (registers, countries)
  3. parse captures into canonical records (pure functions, no network)
  4. validate: quarantine invalid rows with reasons; collect findings
  5. load observations (superseding older snapshots of the same dataset)
  6. persist quality findings and coverage statistics

Ordering rule: the ONS geography register must be ingested before any
observation source so GSS codes can be validated (unknown codes quarantine).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from vectora import __version__
from vectora.adapters.base import RawCapture, SourceAdapter, build_client
from vectora.db.models import DataQualityFinding, Geography, IngestionRun, SourceSnapshot
from vectora.enums import GeoType, RunStatus, Severity
from vectora.ingestion import TRANSFORMATION_VERSION
from vectora.ingestion.coverage import compute_coverage
from vectora.ingestion.loader import (
    delete_observations_for_snapshots,
    load_observations,
    record_to_row,
    supersede_dataset_observations,
    upsert_geographies,
    upsert_hierarchy,
    upsert_indicators,
    upsert_nations,
    upsert_source,
)
from vectora.ingestion.quality import Finding, Quarantine, validate_records
from vectora.ingestion.snapshots import content_hash, register_snapshots
from vectora.logging import get_logger

logger = get_logger("vectora.ingestion")


class IngestionError(RuntimeError):
    pass


def _finding_rows(run_id: UUID, findings: list[Finding]) -> list[DataQualityFinding]:
    return [
        DataQualityFinding(
            run_id=run_id,
            snapshot_id=None,
            check_code=f.check_code,
            severity=f.severity,
            indicator_id=f.indicator_id,
            geo_code=f.geo_code,
            affected_count=f.affected_count,
            detail=f.detail or None,
        )
        for f in findings
    ]


def run_ingestion(
    session: Session,
    adapter: SourceAdapter,
    *,
    raw_dir: Path,
    triggered_by: str = "cli",
    client: httpx.Client | None = None,
    compute_cov: bool = True,
) -> IngestionRun:
    t0 = datetime.now(UTC)
    upsert_source(session, adapter)
    upsert_nations(session)
    run = IngestionRun(
        source_id=adapter.source_id,
        dataset_ref=adapter.source_id,
        status=RunStatus.running,
        adapter_version=adapter.adapter_version,
        transformation_version=TRANSFORMATION_VERSION,
        code_version=__version__,
        triggered_by=triggered_by,
    )
    session.add(run)
    session.flush()

    try:
        own_client = client is None
        client = client or build_client()
        try:
            captures: list[RawCapture] = adapter.fetch(client)
        finally:
            if own_client:
                client.close()

        geos = adapter.geographies(captures)
        if geos:
            n = upsert_geographies(session, geos, adapter.source_id)
            upsert_hierarchy(session, geos, adapter.source_id)
            logger.info("geographies upserted", extra={"source": adapter.source_id, "status": f"{n} areas"})

        snapshots = register_snapshots(session, adapter.source_id, captures, raw_dir)
        session.flush()
        snap_by_ref: dict[str, SourceSnapshot] = {
            cap.dataset_ref: snap
            for cap, snap in zip(captures, snapshots, strict=True)
            if cap.retrieval_status.value == "ok" and snap.retrieval_status == "ok"
        }
        failed_caps = [c for c in captures if c.retrieval_status.value != "ok"]
        known_geo = set(session.execute(select(Geography.geo_code)).scalars().all())
        if hasattr(adapter, "name_to_code") and not adapter.name_to_code:
            # source keys areas by name -> resolve through the authoritative ONS register
            adapter.name_to_code = {
                name.strip().lower(): code
                for code, name in session.execute(
                    select(Geography.geo_code, Geography.geo_name).where(
                        Geography.nation_code == "W92000004",
                        Geography.geo_type == GeoType.upper_tier_la,
                    )
                ).all()
            }

        records = adapter.parse(captures)
        metas = adapter.indicator_metadata(captures)
        known_indicators = {(m.source_code, m.source_indicator_code): m for m in metas}
        valid, quarantined, findings = validate_records(
            records, known_geo, known_indicators, getattr(adapter, "last_parse_stats", {})
        )
        for cap in failed_caps:
            findings.append(
                Finding(
                    "fetch_failed",
                    Severity.error,
                    1,
                    detail={
                        "dataset_ref": cap.dataset_ref,
                        "http_status": cap.http_status,
                        "error": cap.error_message,
                    },
                )
            )
        version_map = upsert_indicators(session, metas)

        rows_by_snap: dict[UUID, list[dict[str, Any]]] = defaultdict(list)
        hashable: list[dict[str, Any]] = []
        no_snap: list[Quarantine] = []
        for r in valid:
            snap = snap_by_ref.get(r.dataset_ref)
            if snap is None:
                no_snap.append(Quarantine(r, "no_snapshot_for_record"))
                continue
            row = record_to_row(r, snap.snapshot_id, version_map, TRANSFORMATION_VERSION)
            rows_by_snap[snap.snapshot_id].append(row)
            hashable.append({k: (str(v) if v is not None else None) for k, v in row.items() if k != "snapshot_id"})
        if no_snap:
            findings.append(Finding("no_snapshot_for_record", Severity.error, len(no_snap)))

        superseded: list[str] = []
        for ref, snap in snap_by_ref.items():
            if not rows_by_snap.get(snap.snapshot_id):
                continue
            superseded += supersede_dataset_observations(session, adapter.source_id, ref, snap.snapshot_id)
            delete_observations_for_snapshots(session, [snap.snapshot_id])
        loaded = 0
        for rows in rows_by_snap.values():
            loaded += load_observations(session, rows)

        session.add_all(_finding_rows(run.run_id, findings))
        reasons = Counter(q.reason for q in quarantined + no_snap)
        run.records_read = len(records)
        run.records_loaded = loaded
        run.records_quarantined = len(quarantined) + len(no_snap)
        run.snapshot_ids = [str(s.snapshot_id) for s in snapshots]
        run.metrics_json = {
            "captures": len(captures),
            "captures_failed": len(failed_caps),
            "snapshots_ok": len(snap_by_ref),
            "superseded_snapshots": superseded,
            "content_sha256": content_hash(hashable) if hashable else None,
            "raw_sha256": {c.dataset_ref: c.raw_sha256 for c in captures if c.raw_sha256},
            "parse_stats": getattr(adapter, "last_parse_stats", {}),
            "quarantine_reasons": dict(reasons),
            "findings": len(findings),
        }
        run.status = RunStatus.partial if (failed_caps or quarantined or no_snap) else RunStatus.succeeded
        run.finished_at = datetime.now(UTC)
        session.flush()

        if compute_cov:
            touched = sorted({row["indicator_id"] for rows in rows_by_snap.values() for row in rows})
            if touched:
                compute_coverage(session, touched, run.run_id)

        logger.info(
            "ingestion finished",
            extra={
                "source": adapter.source_id,
                "run": str(run.run_id),
                "status": run.status.value,
                "duration_ms": int((datetime.now(UTC) - t0).total_seconds() * 1000),
            },
        )
        return run
    except Exception as exc:
        run.status = RunStatus.failed
        run.error_message = f"{type(exc).__name__}: {exc}"[:2000]
        run.finished_at = datetime.now(UTC)
        session.flush()
        raise IngestionError(run.error_message) from exc
