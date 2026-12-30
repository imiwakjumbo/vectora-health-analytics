"""Shared fixtures.

Integration and contract tests need a real PostgreSQL database:
VECTORA_TEST_DATABASE_URL (a role that may create tables in the test database,
e.g. the database owner). They are skipped otherwise.

All test data is SYNTHETIC. Codes follow the GSS code shape so that validation
paths are exercised; names are marked 'Synthetic' and nothing is published.
"""

from __future__ import annotations

import csv
import io
import logging
import os
from collections.abc import Generator
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

import vectora.ingestion.pipeline as pipeline
from vectora.adapters.base import CanonicalRecord, IndicatorMeta, ObservationStatus, Period, RawCapture, RetrievalStatus
from vectora.db.models import Base
from vectora.db.session import get_engine, get_session
from vectora.ingestion.loader import upsert_geographies, upsert_nations, upsert_source

os.environ.setdefault("VECTORA_LOG_LEVEL", "WARNING")
os.environ.setdefault("VECTORA_LOG_JSON", "0")

TEST_DB = os.environ.get("VECTORA_TEST_DATABASE_URL")
INTEGRATION = pytest.mark.skipif(not TEST_DB, reason="VECTORA_TEST_DATABASE_URL not set (PostgreSQL required)")
LIVE = pytest.mark.skipif(
    os.environ.get("VECTORA_LIVE_TESTS") != "1", reason="live tests opt-in via VECTORA_LIVE_TESTS=1"
)

FIXTURES = Path(__file__).resolve().parent / "fixtures"

# (code, name, type, nation, parent, valid_to)
SYNTHETIC_GEOS = [
    ("E92000001", "England", "nation", "E92000001", None, None),
    ("W92000004", "Wales", "nation", "W92000004", None, None),
    ("S92000003", "Scotland", "nation", "S92000003", None, None),
    ("E06000001", "Synthetic Unit A", "upper_tier_la", "E92000001", "E92000001", None),
    ("E06000002", "Synthetic Unit B", "upper_tier_la", "E92000001", "E92000001", None),
    ("E06000003", "Synthetic Unit C", "upper_tier_la", "E92000001", "E92000001", None),
    ("E06000004", "Synthetic Unit D", "upper_tier_la", "E92000001", "E92000001", None),
    ("E06000005", "Synthetic Unit E", "upper_tier_la", "E92000001", "E92000001", None),
    ("W06000001", "Synthetic Welsh Unit A", "upper_tier_la", "W92000004", "W92000004", None),
    ("E06000006", "Synthetic Former Area", "upper_tier_la", "E92000001", "E92000001", date(2025, 3, 31)),
]
AREAS = ["E06000001", "E06000002", "E06000003", "E06000004", "E06000005"]


@pytest.fixture
def fixtures_dir() -> Path:
    return FIXTURES


@pytest.fixture
def db_session() -> Generator[Session]:
    """Connection -> transaction -> session; everything is rolled back at the end."""
    if not TEST_DB:
        pytest.fail("db_session requires VECTORA_TEST_DATABASE_URL (never run tests on a live database)")
    engine = get_engine(TEST_DB)
    Base.metadata.create_all(engine)
    conn = engine.connect()
    txn = conn.begin()
    previous = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        # create_savepoint: session.rollback()/commit() act on a savepoint, the outer
        # transaction stays open and is rolled back by the fixture
        session = Session(bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint")
        upsert_source(session, SyntheticAdapter([]))
        upsert_nations(session)
        upsert_geographies(
            session,
            [
                {
                    "geo_code": code,
                    "geo_name": name,
                    "geo_type": kind,
                    "nation_code": nation,
                    "parent_geo_code": parent,
                    "boundary_vintage": "SYNTHETIC-TEST",
                    "valid_from": date(2011, 4, 1),
                    "valid_to": valid_to,
                }
                for code, name, kind, nation, parent, valid_to in SYNTHETIC_GEOS
            ],
            "TEST_SRC",
        )
        session.flush()
        yield session
    finally:
        session.close()
        txn.rollback()
        conn.close()
        logging.disable(previous)


@pytest.fixture
def raw_dir(tmp_path: Path) -> Path:
    return tmp_path / "raw"


@pytest.fixture
def load(db_session, raw_dir):
    """Run the ingestion pipeline with synthetic rows; returns the IngestionRun."""

    def _load(rows, **adapter_kw):
        return pipeline.run_ingestion(db_session, SyntheticAdapter(rows, **adapter_kw), raw_dir=raw_dir)

    return _load


@pytest.fixture
def api_client(db_session):
    from vectora.api.app import create_app

    app = create_app()

    def _override() -> Generator[Session]:
        yield db_session  # a generator, so FastAPI treats it like the real dependency

    app.dependency_overrides[get_session] = _override
    with TestClient(app, raise_server_exceptions=False) as client:
        yield client


class SyntheticAdapter:
    """Minimal in-memory adapter: a CSV capture -> canonical records."""

    homepage_url = api_base_url = license_url = terms_url = None

    def __init__(
        self,
        rows: list[tuple],
        *,
        code: str = "X",
        source_id: str = "TEST_SRC",
        nation: str = "E92000001",
        status_fail: bool = False,
        name: str = "Synthetic indicator",
    ) -> None:
        # row = (geo_code, year, sex, age_group, value, lower_ci, upper_ci, status, value_note)
        self.rows = rows
        self.indicator_code = code  # the indicator code; the *source* code is the source_id
        self.source_id = source_id
        self.nation = nation
        self.status_fail = status_fail
        self.name = name
        self.last_parse_stats: dict = {}

    @property
    def publisher(self) -> str:
        return "VECTORA tests"

    @property
    def code(self) -> str:
        return self.source_id

    license_code = "SYNTHETIC"
    attribution_text = "SYNTHETIC data - not real observations"
    adapter_version = "test-1.0"
    enabled = True
    notes = "SYNTHETIC"

    def indicator_metadata(self, captures=None) -> list[IndicatorMeta]:
        return [
            IndicatorMeta(
                source_code=self.source_id,
                source_indicator_code=self.indicator_code,
                name=self.name,
                unit="units",
                value_type="Proportion",
                nation_scope=self.nation,
                domain="Test",
            )
        ]

    def geographies(self, captures=None) -> list[dict]:
        return []

    def fetch(self, client) -> list[RawCapture]:
        buf = io.StringIO()
        buf.write("geo,year,sex,age,value,lower,upper,status,note\n")
        for row in self.rows:
            buf.write(",".join("" if v is None else str(v) for v in row) + "\n")
        return [
            RawCapture(
                self._dataset_ref(),
                "https://example.invalid/test",
                datetime.now(UTC),
                500 if self.status_fail else 200,
                {"content-type": "text/csv"},
                buf.getvalue().encode(),
                "test-1.0",
                retrieval_status=RetrievalStatus.failed if self.status_fail else RetrievalStatus.ok,
                error_message="HTTP 500" if self.status_fail else None,
            )
        ]

    def _dataset_ref(self) -> str:
        # one capture per (indicator, nation) so captures never supersede each other
        return f"test_{self.indicator_code}_{self.nation}"

    def parse(self, captures: list[RawCapture]) -> list[CanonicalRecord]:
        out: list[CanonicalRecord] = []
        for cap in captures:
            if cap.retrieval_status != RetrievalStatus.ok:
                continue
            for r in csv.DictReader(io.StringIO(cap.content.decode())):
                year = int(r["year"])
                out.append(
                    CanonicalRecord(
                        source_code=self.source_id,
                        source_indicator_code=self.indicator_code,
                        indicator_name=self.name,
                        geo_code=r["geo"],
                        geo_name=r["geo"],
                        nation_code=self.nation,
                        period=Period(year, year, str(year), "calendar", 1),
                        sex=r["sex"],
                        age_group=r["age"],
                        value=float(r["value"]) if r["value"] else None,
                        lower_ci_95=float(r["lower"]) if r["lower"] else None,
                        upper_ci_95=float(r["upper"]) if r["upper"] else None,
                        status=ObservationStatus(r["status"]),
                        value_note=r["note"] or None,
                        dataset_ref=cap.dataset_ref,
                    )
                )
        self.last_parse_stats = {self._dataset_ref(): {"rows_total": len(out)}}
        return out


def grid(base_by_geo: dict[str, float], years=range(2015, 2025), **row_kw) -> list[tuple]:
    """Rows for each (area, year): value = base + (year - first year) * slope."""
    slope = row_kw.pop("slope", 0.0)
    years = list(years)
    return [
        (geo, year, "Persons", "All ages", base + (year - years[0]) * slope, None, None, "observed", "")
        for geo, base in base_by_geo.items()
        for year in years
    ]
