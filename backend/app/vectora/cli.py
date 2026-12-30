"""VECTORA command-line interface.

    python -m vectora.cli migrate            # apply Alembic migrations (owner role)
    python -m vectora.cli ingest [SOURCE..]  # run ingestion for all or selected sources
    python -m vectora.cli status             # summary of sources, runs, observations
    python -m vectora.cli analyze            # persist analysis + forecast runs
    python -m vectora.cli openapi out.json   # export the OpenAPI schema
    python -m vectora.cli manifest out.json  # release manifest (code, lockfile and dataset hashes)

Environment (see .env.example): VECTORA_DATABASE_URL, VECTORA_MIGRATION_DATABASE_URL,
VECTORA_RAW_DATA_DIR. No secrets are ever read from code or arguments.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from sqlalchemy import func, select

from vectora import __version__
from vectora.adapters.base import ReplayClient
from vectora.adapters.registry import all_adapters, get_adapter
from vectora.config import get_settings
from vectora.db.models import (
    CoverageStat,
    DataQualityFinding,
    Geography,
    IngestionRun,
    Observation,
    Source,
    SourceSnapshot,
)
from vectora.db.session import get_session_factory
from vectora.ingestion.pipeline import run_ingestion
from vectora.logging import configure_logging, get_logger

logger = get_logger("vectora.cli")

INGEST_ORDER = ["ONS_GEOGRAPHY", "OHID_FINGERTIPS", "ONS_MYE", "PHS_SCOT", "STATSWALES", "WB_WDI"]


def cmd_migrate(args: argparse.Namespace) -> int:
    from alembic import command
    from alembic.config import Config

    root = Path(__file__).resolve().parents[2]
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    cfg.set_main_option("skip_logging", "1")
    if args.downgrade:
        command.downgrade(cfg, "base" if args.downgrade == "base" else args.downgrade)
    else:
        command.upgrade(cfg, "head")
    return 0


def cmd_ingest(args: argparse.Namespace) -> int:
    from vectora.ingestion.pipeline import run_ingestion

    settings = get_settings()
    raw_dir = Path(settings.raw_data_dir)
    factory = get_session_factory()
    sources = args.sources or INGEST_ORDER
    unknown = [s for s in sources if s not in {a.source_id for a in all_adapters()}]
    if unknown:
        print(f"unknown source id(s): {unknown}", file=sys.stderr)
        return 2
    rc = 0
    for source_id in sources:
        adapter = get_adapter(source_id)
        if not adapter.enabled and not args.force:
            print(f"skip disabled source {source_id}")
            continue
        with factory() as session:
            try:
                with session.begin():
                    run = run_ingestion(
                        session,
                        adapter,
                        raw_dir=raw_dir,
                        triggered_by=args.triggered_by + ("+offline" if args.offline else ""),
                        client=ReplayClient(str(raw_dir), source_id) if args.offline else None,
                    )
                print(
                    f"{source_id}: {run.status.value} | read={run.records_read} loaded={run.records_loaded} "
                    f"quarantined={run.records_quarantined} | "
                    f"content_sha256={str((run.metrics_json or {}).get('content_sha256') or '-')[:16]}"
                )
            except Exception as exc:
                logger.error("ingestion failed", extra={"source": source_id}, exc_info=exc)
                print(f"{source_id}: FAILED {exc}", file=sys.stderr)
                rc = 1
    return rc


def cmd_status(args: argparse.Namespace) -> int:
    factory = get_session_factory()
    with factory() as session:
        sources = session.execute(select(Source).order_by(Source.source_id)).scalars().all()
        print(f"VECTORA {__version__} | environment={get_settings().environment}")
        for s in sources:
            n_obs = session.execute(
                select(func.count()).select_from(Observation).where(Observation.indicator_id.like(f"{s.source_id}:%"))
            ).scalar_one()
            n_snap = session.execute(
                select(func.count()).select_from(SourceSnapshot).where(SourceSnapshot.source_id == s.source_id)
            ).scalar_one()
            last = (
                session.execute(
                    select(IngestionRun)
                    .where(IngestionRun.source_id == s.source_id)
                    .order_by(IngestionRun.started_at.desc())
                )
                .scalars()
                .first()
            )
            last_s = f"{last.status.value} {last.started_at:%Y-%m-%d %H:%M}" if last else "never run"
            print(f"  {s.source_id:15} obs={n_obs:>7} snapshots={n_snap:>3} last_run={last_s}")
        n_geo = session.execute(select(func.count()).select_from(Geography)).scalar_one()
        n_find = session.execute(select(func.count()).select_from(DataQualityFinding)).scalar_one()
        n_cov = session.execute(select(func.count()).select_from(CoverageStat)).scalar_one()
        print(f"  geographies={n_geo} coverage_stats={n_cov} quality_findings={n_find}")
    return 0


def cmd_analyze(args: argparse.Namespace) -> int:
    """Offline batch analytics: recompute coverage, persist headline analysis records
    (provenance), evaluate every annual series for forecast eligibility/backtests and
    persist the results (served read-only by the API)."""
    import json as _json

    from vectora.ingestion.coverage import compute_coverage
    from vectora.services import batch

    factory = get_session_factory()
    with factory() as session, session.begin():
        compute_coverage(session, None)
        headline = batch.run_headline_analyses(session)
        summary = batch.run_all_forecasts(session, args.indicators or None)
        summary["headline_analyses"] = headline
    print(_json.dumps(summary, indent=2, default=str))
    return 0


def cmd_demo_seed(args: argparse.Namespace) -> int:
    """Load clearly-labelled SYNTHETIC demo data through the real pipeline (no network).
    Used for local demos, CI end-to-end tests and screenshot evidence. Never run on a
    database that holds real ingested data: use a fresh database."""
    from vectora.adapters.demo import DemoLocalAdapter, DemoWorldBankAdapter
    from vectora.ingestion.coverage import compute_coverage
    from vectora.services import batch

    settings = get_settings()
    raw_dir = Path(settings.raw_data_dir) / "demo"
    factory = get_session_factory()
    summary: dict[str, object] = {}
    with factory() as session, session.begin():
        for adapter in (DemoLocalAdapter(), DemoWorldBankAdapter()):
            run = run_ingestion(session, adapter, raw_dir=raw_dir, triggered_by="cli+demo-seed")
            summary[adapter.source_id] = {
                "status": run.status.value,
                "loaded": run.records_loaded,
                "quarantined": run.records_quarantined,
            }
        compute_coverage(session, None)
        if not args.no_analytics:
            summary["headline"] = batch.run_headline_analyses(session)
            summary["forecasts"] = batch.run_all_forecasts(session)["by_decision"]
    print(json.dumps(summary, indent=2, default=str))
    print("SYNTHETIC demonstration data loaded (not real observations).")
    return 0


def cmd_openapi(args: argparse.Namespace) -> int:
    from vectora.api.app import create_app

    schema = create_app().openapi()
    Path(args.out).write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n")
    print(f"OpenAPI {schema['openapi']} written to {args.out} | paths={len(schema['paths'])}")
    return 0


def release_manifest() -> dict[str, object]:
    """Everything needed to audit a release against the published code and the data it holds:
    code version, hashes of the committed contract and lockfiles, the brand asset hashes and, per
    source, the latest ingestion run with its content hash and raw capture hashes."""
    import hashlib
    import platform

    from vectora.analytics.methods import METHOD_VERSIONS

    repo = Path(__file__).resolve().parents[3]

    def sha256_file(rel: str) -> str | None:
        path = repo / rel
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None

    brand_path = repo / "data" / "docs" / "brand_asset_manifest.json"
    brand = json.loads(brand_path.read_text()) if brand_path.is_file() else {}
    sources: dict[str, object] = {}
    with get_session_factory()() as session:
        for s in session.execute(select(Source).order_by(Source.source_id)).scalars().all():
            last = (
                session.execute(
                    select(IngestionRun)
                    .where(IngestionRun.source_id == s.source_id)
                    .order_by(IngestionRun.started_at.desc())
                )
                .scalars()
                .first()
            )
            sources[s.source_id] = {
                "adapter_version": s.adapter_version if s.adapter_version is not None else None,
                "licence": s.license_code,
                "last_run": {
                    "status": last.status.value,
                    "started_at": last.started_at.isoformat(),
                    "records_loaded": last.records_loaded,
                    "records_quarantined": last.records_quarantined,
                    "content_sha256": (last.metrics_json or {}).get("content_sha256"),
                    "raw_sha256": (last.metrics_json or {}).get("raw_sha256"),
                }
                if last
                else None,
            }
    return {
        "project": "VECTORA",
        "code_version": __version__,
        "python": platform.python_version(),
        "method_versions": dict(METHOD_VERSIONS),
        "file_digests": {
            "openapi_contract": sha256_file("data/schemas/openapi.json"),
            "backend_lock_full": sha256_file("backend/requirements.lock.txt"),
            "backend_lock_production": sha256_file("backend/requirements.prod.lock.txt"),
            "frontend_lock": sha256_file("frontend/package-lock.json"),
            "brand_asset_manifest": sha256_file("data/docs/brand_asset_manifest.json"),
        },
        "brand_assets": [
            {"role": a["role"], "file": Path(a["original_file"]).name, "sha256": a["sha256"]}
            for a in brand.get("assets", [])
        ],
        "sources": sources,
        "notice": (
            "Research and portfolio use only. Not clinical advice; correlation is not causation. "
            "Hashes identify bytes; they are not extracts and reveal no data values."
        ),
    }


def cmd_manifest(args: argparse.Namespace) -> int:
    manifest = release_manifest()
    Path(args.out).write_text(json.dumps(manifest, indent=2, default=str) + "\n")
    print(f"release manifest for code {manifest['code_version']} written to {args.out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="vectora", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--log-json", action=argparse.BooleanOptionalAction, default=None)
    sub = parser.add_subparsers(dest="command", required=True)
    p_mig = sub.add_parser("migrate", help="apply Alembic migrations")
    p_demo = sub.add_parser("demo-seed", help="load SYNTHETIC demo data through the real pipeline (no network)")
    p_demo.add_argument("--no-analytics", action="store_true", help="skip forecasts and headline analyses")
    p_demo.set_defaults(func=cmd_demo_seed)
    p_mig.add_argument(
        "--downgrade", nargs="?", const="head", default=None, help="downgrade to revision (default: one step)"
    )
    p_mig.set_defaults(func=cmd_migrate)
    p_ing = sub.add_parser("ingest", help="run ingestion")
    p_ing.add_argument("sources", nargs="*")
    p_ing.add_argument("--triggered-by", default=os.environ.get("VECTORA_TRIGGERED_BY", "cli"))
    p_ing.add_argument("--force", action="store_true", help="ingest disabled sources too")
    p_ing.add_argument("--offline", action="store_true", help="replay saved raw captures instead of fetching")
    p_ing.set_defaults(func=cmd_ingest)
    p_st = sub.add_parser("status", help="data status summary")
    p_st.set_defaults(func=cmd_status)
    p_an = sub.add_parser("analyze", help="recompute coverage and forecast evaluations")
    p_an.add_argument("indicators", nargs="*", help="indicator ids (default: all UK local indicators)")
    p_an.set_defaults(func=cmd_analyze)
    p_oa = sub.add_parser("openapi", help="export OpenAPI schema")
    p_oa.add_argument("out")
    p_oa.set_defaults(func=cmd_openapi)
    p_mf = sub.add_parser("manifest", help="write a release manifest (code, lockfile and dataset hashes)")
    p_mf.add_argument("out")
    p_mf.set_defaults(func=cmd_manifest)
    args = parser.parse_args(argv)
    if args.log_json is not None:
        os.environ["VECTORA_LOG_JSON"] = str(args.log_json).lower()
    configure_logging()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
