"""Command-line interface end to end: the demo adapters run the real pipeline in-process
(`demo-seed` twice, to prove idempotence), `status` summarises the database and `analyze`
persists coverage, headline analyses and forecast evaluations. `openapi` exports the contract.

Needs a SECOND, migrated database: VECTORA_DEMO_DATABASE_URL (DML role). The pytest database
(VECTORA_TEST_DATABASE_URL) must stay empty for the other integration tests, so the CLI is
never pointed at it. Skipped when the variable is absent.
"""

from __future__ import annotations

import hashlib
import json
import os
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import func, select

from vectora.cli import main
from vectora.config import reset_settings_cache
from vectora.db.models import AnalysisRun, DataQualityFinding, ForecastRun, IngestionRun, Observation, Source
from vectora.db.session import get_engine

DEMO_DB = os.environ.get("VECTORA_DEMO_DATABASE_URL")
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not DEMO_DB, reason="VECTORA_DEMO_DATABASE_URL not set (demo database required)"),
]


@pytest.fixture
def cli(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("VECTORA_DATABASE_URL", DEMO_DB)
    monkeypatch.setenv("VECTORA_RAW_DATA_DIR", str(tmp_path / "raw"))
    monkeypatch.setenv("VECTORA_LOG_JSON", "false")
    monkeypatch.setenv("VECTORA_LOG_LEVEL", "WARNING")
    reset_settings_cache()
    get_engine.cache_clear()

    def run(*argv: str) -> tuple[int, str, str]:
        capsys.readouterr()
        code = main(list(argv))
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    yield run
    get_engine.cache_clear()
    reset_settings_cache()


def latest_run_findings(source_id: str) -> Counter:
    """check codes recorded by the most recent ingestion run of a source (per-run audit trail)."""
    with get_engine().connect() as conn:
        run_id = conn.execute(
            select(IngestionRun.run_id)
            .where(IngestionRun.source_id == source_id)
            .order_by(IngestionRun.started_at.desc())
            .limit(1)
        ).scalar_one()
        return Counter(
            conn.execute(select(DataQualityFinding.check_code).where(DataQualityFinding.run_id == run_id))
            .scalars()
            .all()
        )


def counts() -> tuple[dict[str, int], int, int, int]:
    """(observations per source, analysis runs, forecast runs, sources) in the demo database."""
    with get_engine().connect() as conn:
        indicators: dict[str, int] = {}
        for indicator_id, n in conn.execute(
            select(Observation.indicator_id, func.count()).group_by(Observation.indicator_id)
        ).all():
            source = indicator_id.split(":")[0]
            indicators[source] = indicators.get(source, 0) + int(n)
        analyses = conn.execute(select(func.count()).select_from(AnalysisRun)).scalar_one()
        forecasts = conn.execute(select(func.count()).select_from(ForecastRun)).scalar_one()
        sources = conn.execute(select(func.count()).select_from(Source)).scalar_one()
    return indicators, analyses, forecasts, sources


def test_openapi_export_matches_the_committed_contract(cli, tmp_path):
    out = tmp_path / "openapi.json"
    code, stdout, _ = cli("openapi", str(out))
    assert code == 0 and "OpenAPI 3.1.0" in stdout
    spec = json.loads(out.read_text())
    assert len(spec["paths"]) == 33 and spec["info"]["title"] == "VECTORA API"
    with pytest.raises(SystemExit) as exit_info:
        cli("no-such-command")  # argparse rejects unknown commands with exit code 2
    assert exit_info.value.code == 2


def test_release_manifest_ties_the_published_code_to_the_dataset_hashes(cli, tmp_path):
    from vectora import __version__

    cli("demo-seed")
    out = tmp_path / "manifest.json"
    code, stdout, _ = cli("manifest", str(out))
    assert code == 0 and "release manifest" in stdout
    manifest = json.loads(out.read_text())
    assert manifest["code_version"] == __version__ and manifest["project"] == "VECTORA"
    hashes = manifest["file_digests"]
    # every hash is a real sha256 of a committed file and matches an independent computation
    repo = Path(__file__).resolve().parents[3]
    for key, rel in {
        "openapi_contract": "data/schemas/openapi.json",
        "backend_lock_full": "backend/requirements.lock.txt",
        "backend_lock_production": "backend/requirements.prod.lock.txt",
        "frontend_lock": "frontend/package-lock.json",
        "brand_asset_manifest": "data/docs/brand_asset_manifest.json",
    }.items():
        assert hashes[key] == hashlib.sha256((repo / rel).read_bytes()).hexdigest(), rel
    assert {a["role"] for a in manifest["brand_assets"]} == {"square", "banner", "transparent"}
    assert set(manifest["sources"]) == {"DEMO_SYNTHETIC", "WB_WDI"}
    demo = manifest["sources"]["DEMO_SYNTHETIC"]["last_run"]
    assert demo["status"] == "partial" and len(demo["content_sha256"]) == 64
    assert set(demo["raw_sha256"]) == {
        "demo_quarantine",
        "demo_fuel-poverty",
        "demo_life-expectancy",
        "demo_pct-65-plus",
        "demo_preventable-mortality",
    }
    assert all(len(h) == 64 for h in demo["raw_sha256"].values())


def test_unknown_source_ids_are_refused_before_any_ingestion_runs(cli):
    code, _, stderr = cli("ingest", "NO_SUCH_SOURCE")
    assert code == 2 and "unknown source id(s): ['NO_SUCH_SOURCE']" in stderr


def test_demo_seed_is_idempotent_and_status_reports_it(cli):
    code, stdout, _ = cli("demo-seed")
    assert code == 0
    summary = json.loads(stdout[: stdout.index("SYNTHETIC demonstration data loaded")])
    assert summary["DEMO_SYNTHETIC"]["status"] == "partial"  # the quarantine capture makes the run partial
    assert summary["DEMO_SYNTHETIC"]["loaded"] == 724 and summary["DEMO_SYNTHETIC"]["quarantined"] == 3
    assert summary["WB_WDI"] == {"status": "succeeded", "loaded": 350, "quarantined": 0}
    assert summary["headline"] == {"persisted": {"trend": 18, "comparison": 4}}
    assert summary["forecasts"] == {"ineligible": 20, "rejected": 27, "promoted": 9}
    assert "SYNTHETIC demonstration data loaded" in stdout
    after_first = counts()
    assert after_first[0] == {"DEMO_SYNTHETIC": 724, "WB_WDI": 350} and after_first[3] == 2

    # same bytes again: nothing is duplicated and every raw capture is archived for the evidence trail
    code, again, _ = cli("demo-seed")
    assert code == 0
    assert json.loads(again[: again.index("SYNTHETIC demonstration data loaded")])["DEMO_SYNTHETIC"]["loaded"] == 724
    assert counts() == after_first

    code, status, _ = cli("status")
    assert code == 0 and "VECTORA" in status
    assert "DEMO_SYNTHETIC" in status and "WB_WDI" in status and "obs=    724" in status
    assert "quality_findings=" in status  # cumulative audit count over every run
    # findings belong to a run: the latest demo run records its rejected rows and the
    # informational content flags, and nothing else
    assert latest_run_findings("DEMO_SYNTHETIC") == Counter(
        {"duplicate_key": 1, "unknown_geography": 1, "provisional_values": 1, "suppressed_values": 1}
    )
    assert latest_run_findings("WB_WDI") == Counter()


def test_analyze_persists_forecast_evaluations(cli):
    forecasts_before = counts()[2]
    cli("demo-seed", "--no-analytics")
    assert counts()[2] == forecasts_before  # --no-analytics never writes forecast runs
    code, stdout, _ = cli("analyze")
    assert code == 0
    report = json.loads(stdout)
    assert report["by_decision"] == {"ineligible": 20, "rejected": 27, "promoted": 9}
    assert report["headline_analyses"] == {"persisted": {"trend": 18, "comparison": 4}}
    indicators, analyses, forecasts, sources = counts()
    assert analyses >= 18 and forecasts == 56 and sources == 2
    assert indicators == {"DEMO_SYNTHETIC": 724, "WB_WDI": 350}


def test_demo_data_is_labelled_as_synthetic_everywhere(cli):
    cli("demo-seed")
    with get_engine().connect() as conn:
        names = {r[0] for r in conn.execute(select(Source.name)).all()}
        notes = {
            r[0] for r in conn.execute(select(Observation.value_note).where(Observation.value_note.is_not(None))).all()
        }
    assert all("synthetic" in n.lower() for n in names)
    assert all("synthetic" in (n or "").lower() for n in notes)
