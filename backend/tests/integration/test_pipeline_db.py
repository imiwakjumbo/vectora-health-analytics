"""Database integration tests: the ingestion pipeline, schema constraints and the
Alembic migration round trip against a real PostgreSQL (VECTORA_TEST_DATABASE_URL).
All data is SYNTHETIC; every test runs inside a transaction that is rolled back."""

from __future__ import annotations

import io
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import NullPool

from tests.conftest import INTEGRATION
from vectora.adapters.base import CanonicalRecord, ObservationStatus, Period, RawCapture
from vectora.db.models import DataQualityFinding, IndicatorVersion, Observation, SourceSnapshot
from vectora.db.session import get_engine
from vectora.enums import RunStatus
from vectora.ingestion import TRANSFORMATION_VERSION, pipeline
from vectora.ingestion.loader import record_to_row

pytestmark = [pytest.mark.integration, INTEGRATION]

BACKEND = Path(__file__).resolve().parents[2]
BASE = {"E06000001": 10.0, "E06000002": 20.0, "E06000003": 30.0, "E06000004": 40.0, "E06000005": 50.0}
YEARS = list(range(2015, 2025))
N_ROWS = len(BASE) * len(YEARS)


def _grid(base: dict = BASE, years=YEARS, slope: float = 1.0) -> list[tuple]:
    return [
        (geo, year, "Persons", "All ages", b + (year - years[0]) * slope, None, None, "observed", "")
        for geo, b in base.items()
        for year in years
    ]


def _count(session, model) -> int:
    return len(session.scalars(select(model)).all())


def test_pipeline_loads_and_replay_is_idempotent(db_session, load):
    run1 = load(_grid())
    assert run1.status == RunStatus.succeeded
    assert run1.records_read == N_ROWS and run1.records_loaded == N_ROWS and run1.records_quarantined == 0
    assert _count(db_session, SourceSnapshot) == 1 and _count(db_session, Observation) == N_ROWS
    assert _count(db_session, DataQualityFinding) == 0
    digest1 = run1.metrics_json["content_sha256"]
    raw_sha1 = run1.metrics_json["raw_sha256"]["test_X_E92000001"]
    assert len(raw_sha1) == 64 and len(digest1) == 64
    obs = db_session.scalars(select(Observation).where(Observation.geo_code == "E06000001")).all()
    assert {o.period_start_year: float(o.value) for o in obs} == {y: 10.0 + (y - 2015) for y in YEARS}
    assert {o.indicator_id for o in obs} == {"TEST_SRC:X"}

    # same bytes fetched again (a later timestamp): same snapshot row, same content digest
    run2 = load(_grid())
    assert run2.status == RunStatus.succeeded and run2.run_id != run1.run_id
    assert run2.metrics_json["content_sha256"] == digest1
    assert run2.metrics_json["raw_sha256"]["test_X_E92000001"] == raw_sha1
    assert _count(db_session, SourceSnapshot) == 1  # immutable evidence is reused, never duplicated
    assert _count(db_session, Observation) == N_ROWS  # no duplicate rows
    assert run2.metrics_json["superseded_snapshots"] == []


def test_changed_capture_supersedes_older_snapshot(db_session, load, raw_dir):
    run1 = load(_grid())
    rows2 = _grid()
    rows2[0] = (*rows2[0][:4], 99.0, *rows2[0][5:])
    run2 = load(rows2)
    assert run1.metrics_json["content_sha256"] != run2.metrics_json["content_sha256"]
    snaps = db_session.scalars(select(SourceSnapshot).order_by(SourceSnapshot.retrieved_at)).all()
    assert len(snaps) == 2  # both captures kept as evidence
    assert run2.metrics_json["superseded_snapshots"] == [str(snaps[0].snapshot_id)]
    obs = db_session.scalars(select(Observation)).all()
    assert {o.snapshot_id for o in obs} == {snaps[1].snapshot_id}  # only the newest capture is published
    assert len(obs) == N_ROWS
    assert {float(o.value) for o in obs if o.geo_code == "E06000001" and o.period_start_year == 2015} == {99.0}
    files = sorted(p for p in (raw_dir / "TEST_SRC").rglob("*") if p.is_file())
    assert len(files) == 2 and {Path(s.raw_path).name for s in snaps} == {p.name for p in files}


def test_indicator_version_bumps_when_definition_changes(db_session, load):
    load(_grid())
    assert {v.version for v in db_session.scalars(select(IndicatorVersion)).all()} == {1}
    load(_grid(), name="Synthetic indicator (revised)")  # name is a versioned field
    assert {v.version for v in db_session.scalars(select(IndicatorVersion)).all()} == {1, 2}
    assert {o.indicator_version for o in db_session.scalars(select(Observation)).all()} == {2}
    load(_grid(), name="Synthetic indicator (revised)")  # unchanged definition: no new version
    assert {v.version for v in db_session.scalars(select(IndicatorVersion)).all()} == {1, 2}


def test_quarantine_is_recorded_and_only_valid_rows_load(db_session, load):
    rows = _grid()
    bad_geo = ("E99999999", 2015, "Persons", "All ages", 1.0, None, None, "observed", "")
    dup = rows[0]  # identical key: the second occurrence is quarantined, never averaged
    run = load([*rows, bad_geo, dup])
    assert run.status == RunStatus.partial
    assert run.records_read == N_ROWS + 2 and run.records_loaded == N_ROWS and run.records_quarantined == 2
    assert run.metrics_json["quarantine_reasons"] == {"unknown_geography": 1, "duplicate_key": 1}
    codes = {f.check_code for f in db_session.scalars(select(DataQualityFinding)).all()}
    assert {"unknown_geography", "duplicate_key"} <= codes
    assert _count(db_session, Observation) == N_ROWS


def test_history_of_a_terminated_area_is_kept_on_its_code(db_session, load):
    # E06000006 was terminated 2025-03-31; historical source series stay keyed on the old code
    run = load(_grid({**BASE, "E06000006": 60.0}))
    assert run.status == RunStatus.succeeded and run.records_quarantined == 0
    assert _count(db_session, Observation) == N_ROWS + len(YEARS)


def test_missing_is_not_zero_and_schema_enforces_it(db_session, load):
    rows = _grid()
    rows.append(("E06000001", 2014, "Persons", "All ages", None, None, None, "missing", ""))
    rows.append(
        (
            "E06000001",
            2013,
            "Persons",
            "All ages",
            None,
            None,
            None,
            "suppressed",
            "Value cannot be calculated as number of cases is too small",
        )
    )
    rows.append(("E06000002", 2014, "Persons", "All ages", 0.0, None, None, "observed", ""))
    load(rows)
    obs = {(o.geo_code, o.period_start_year): o for o in db_session.scalars(select(Observation)).all()}
    assert obs[("E06000001", 2014)].value is None and obs[("E06000001", 2014)].status == ObservationStatus.missing
    assert obs[("E06000001", 2013)].value is None and "too small" in obs[("E06000001", 2013)].value_note
    assert obs[("E06000002", 2014)].value == 0.0  # a true zero stays a zero
    snap = db_session.scalars(select(SourceSnapshot)).one()
    version = obs[("E06000001", 2014)].indicator_version

    def _row(value, status):
        rec = CanonicalRecord(
            source_code="TEST_SRC",
            source_indicator_code="X",
            indicator_name="Synthetic indicator",
            geo_code="E06000001",
            geo_name="g",
            nation_code="E92000001",
            sex="Persons",
            age_group="All ages",
            period=Period(2012, 2012, "2012", "calendar", 1),
            value=value,
            status=status,
        )
        return record_to_row(rec, snap.snapshot_id, {"TEST_SRC:X": version}, TRANSFORMATION_VERSION)

    # missing/suppressed must not carry a value; observed must carry one (CHECK constraint)
    for bad in (
        _row(5.0, ObservationStatus.missing),
        _row(5.0, ObservationStatus.suppressed),
        _row(None, ObservationStatus.observed),
    ):
        # each attempt runs in its own savepoint so the earlier, valid data survives
        with db_session.begin_nested(), pytest.raises(IntegrityError, match="ck_obs_value_status"):
            db_session.add(Observation(**bad))
            db_session.flush()
    with db_session.begin_nested():
        db_session.add(Observation(**_row(0.0, ObservationStatus.observed)))
        db_session.flush()  # a genuine zero is allowed
    v = db_session.scalar(select(Observation.value).where(Observation.period_start_year == 2012))
    assert v == 0.0


def test_failed_capture_records_run_without_observations(db_session, load):
    run = load([], status_fail=True)
    assert run.status == RunStatus.partial and run.records_loaded == 0 and _count(db_session, Observation) == 0
    assert run.metrics_json["captures_failed"] == 1
    assert {f.check_code for f in db_session.scalars(select(DataQualityFinding)).all()} == {"fetch_failed"}


def test_crash_mid_pipeline_leaves_published_state_untouched(db_session, load, raw_dir):
    class Broken:
        """Registers a source + snapshots, then the parser crashes."""

        source_id = code = "TEST_SRC"
        name = "Synthetic broken source"
        publisher = "VECTORA tests"
        homepage_url = api_base_url = license_url = terms_url = notes = None
        license_code = "SYNTHETIC"
        attribution_text = "SYNTHETIC"
        adapter_version = "test-1.0"
        enabled = True

        def fetch(self, client):
            return [
                RawCapture(
                    "test_broken",
                    "https://example.invalid/test",
                    datetime.now(UTC),
                    200,
                    {"content-type": "text/csv"},
                    io.StringIO("geo,year,sex,age,value,lower,upper,status,note\n").getvalue().encode(),
                    "test-1.0",
                )
            ]

        def parse(self, captures):
            raise ValueError("simulated parser bug after snapshots were registered")

        def indicator_metadata(self, captures=None):
            return []

        def geographies(self, captures=None):
            return []

    load(_grid())
    db_session.commit()  # publish the first run (its savepoint is released; the fixture still rolls back)
    before, snaps_before = _count(db_session, Observation), _count(db_session, SourceSnapshot)
    with pytest.raises(pipeline.IngestionError, match="simulated parser bug"):
        pipeline.run_ingestion(db_session, Broken(), raw_dir=raw_dir)
    db_session.rollback()  # what the CLI does on failure: the published state is untouched
    assert _count(db_session, Observation) == before and _count(db_session, SourceSnapshot) == snaps_before


def test_schema_objects_exist(db_session):
    tables = set(db_session.execute(text("select tablename from pg_tables where schemaname='public'")).scalars())
    assert {
        "observation",
        "source_snapshot",
        "geography",
        "indicator_version",
        "forecast_run",
        "export_manifest",
    } <= tables
    constraints = set(
        db_session.execute(text("select conname from pg_constraint where conrelid='observation'::regclass")).scalars()
    )
    assert {"ck_obs_value_status", "ck_obs_period_order"} <= constraints
    idx = set(db_session.execute(text("select indexname from pg_indexes where tablename='observation'")).scalars())
    assert "ix_observation_indicator_geo" in idx and "ix_observation_period" in idx
    enums = set(db_session.execute(text("select typname from pg_type where typtype='e'")).scalars())
    assert {"observation_status", "geo_type"} <= enums


@pytest.mark.parametrize(
    "hostile", ["x'; DROP TABLE observation; --", "%' OR '1'='1", "$(whoami)", "x --; SELECT pg_sleep(10);"]
)
def test_hostile_strings_only_ever_bound_parameters(db_session, load, hostile):
    load(_grid())
    n = db_session.execute(text("select count(*) from observation where geo_code = :g"), {"g": hostile}).scalar_one()
    assert n == 0
    assert _count(db_session, Observation) == N_ROWS


def test_runtime_role_is_least_privilege():
    """With the app role on the test database: DML yes, DDL no (grants from migration 0002)."""
    app_url = os.environ.get("VECTORA_TEST_RUNTIME_DATABASE_URL")
    if not app_url:
        pytest.skip("VECTORA_TEST_RUNTIME_DATABASE_URL not set")
    engine = get_engine(app_url)
    with engine.connect() as conn:
        assert conn.execute(text("select current_user")).scalar_one() not in {"postgres", "vectora_owner"}
        conn.execute(text("select count(*) from observation"))  # SELECT granted
        conn.rollback()
        with pytest.raises(Exception, match="permission denied"):
            conn.execute(text("create table should_fail (id int)"))  # no DDL
        conn.rollback()
        with pytest.raises(Exception, match="permission denied"):
            conn.execute(text("create role should_fail login"))  # no role management


def test_migration_round_trip():
    """alembic upgrade head -> downgrade base -> upgrade head on the (emptied) test database."""
    if not os.environ.get("VECTORA_TEST_DATABASE_URL"):
        pytest.skip("VECTORA_TEST_DATABASE_URL not set")
    test_db = os.environ["VECTORA_TEST_DATABASE_URL"]
    assert make_url(test_db).database.endswith("test"), "schema reset refused outside a test database"
    env = {k: v for k, v in os.environ.items() if not k.startswith("VECTORA_")}
    env["VECTORA_MIGRATION_DATABASE_URL"] = test_db
    env["PYTHONPATH"] = str(BACKEND / "app") + os.pathsep + env.get("PYTHONPATH", "")

    def alembic(*args: str) -> str:
        proc = subprocess.run(
            [sys.executable, "-m", "alembic", *args],
            cwd=BACKEND,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stderr
        return proc.stdout

    engine = get_engine(test_db)
    # earlier tests use create_all(), which leaves the same tables but no alembic_version row
    ddl_engine = create_engine(test_db, isolation_level="AUTOCOMMIT", poolclass=NullPool)
    with ddl_engine.connect() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))
    ddl_engine.dispose()
    alembic("upgrade", "head")
    with engine.connect() as conn:
        assert conn.execute(text("select version_num from alembic_version")).scalar_one() == "0002"
        n_tables = conn.execute(text("select count(*) from pg_tables where schemaname='public'")).scalar_one()
        n_enums = conn.execute(
            text("select count(*) from pg_type where typtype='e' and typnamespace='public'::regnamespace")
        ).scalar_one()
    assert n_tables == 15 and n_enums == 4  # 14 application tables + alembic_version; 4 enum types
    alembic("downgrade", "base")
    with engine.connect() as conn:
        # every application table is gone; alembic's own bookkeeping table may remain, but empty
        left = set(conn.execute(text("select tablename from pg_tables where schemaname='public'")).scalars().all())
        assert left <= {"alembic_version"}
        assert conn.execute(text("select count(*) from alembic_version")).scalar_one() == 0
        assert (
            conn.execute(
                text("select count(*) from pg_type where typtype='e' and typnamespace='public'::regnamespace")
            ).scalar_one()
            == 0
        )
    alembic("upgrade", "head")  # leaves a migrated schema for whichever test runs next
    with engine.connect() as conn:
        assert conn.execute(text("select count(*) from pg_tables where schemaname='public'")).scalar_one() == n_tables
