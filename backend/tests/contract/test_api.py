"""API contract tests (T-013, T-014, R10, R11): error envelope, bounded pagination,
security headers, nation labelling, comparability gate, admin gating, rate limit,
export manifests, injection resistance and OpenAPI validity. Synthetic data only."""

from __future__ import annotations

import hashlib
import io
import json
from collections import defaultdict, deque
from pathlib import Path

import pytest
from sqlalchemy import select

from tests.conftest import AREAS, INTEGRATION
from vectora.api import app as app_module
from vectora.config import get_settings
from vectora.db.models import ExportManifest

pytestmark = [pytest.mark.contract, INTEGRATION]

X = "TEST_SRC:X"
Y = "TEST_SRC:Y"
BASE = {"E06000001": 10.0, "E06000002": 20.0, "E06000003": 30.0, "E06000004": 40.0, "E06000005": 50.0}
YEARS = list(range(2015, 2025))
REPO = Path(__file__).resolve().parents[3]


def _grid(multiplier: float = 1.0, **kw) -> list[tuple]:
    return [
        (geo, year, "Persons", "All ages", (b + (year - 2015)) * multiplier, None, None, "observed", "")
        for geo, b in BASE.items()
        for year in YEARS
    ]


@pytest.fixture
def data(load):
    load(_grid())
    load(_grid(2.0), code="Y")
    load(
        [
            *_grid(2.0),
            *(
                (w, y, "Persons", "All ages", 100.0 + (y - 2015), None, None, "observed", "")
                for w in ("W06000001",)
                for y in YEARS
            ),
        ],
        code="YW",
        nation="W92000004",
    )
    load(
        [r for r in _grid() if r[1] != 2020]
        + [("E06000001", 2020, "Persons", "All ages", None, None, None, "suppressed", "too small")],
        code="G",
    )
    # a national-level series (geo_code = the nation) feeds the derived per-nation source list
    load(
        [("E92000001", y, "Persons", "All ages", 5.0 + (y - 2015), None, None, "observed", "") for y in YEARS], code="N"
    )
    yield


@pytest.fixture(autouse=True)
def _fresh_rate_buckets(monkeypatch):
    monkeypatch.setattr(app_module, "_RATE_BUCKETS", defaultdict(deque))  # isolated per test, same type
    yield


@pytest.fixture
def client(api_client, data):
    api_client.headers.pop("X-Admin-Token", None)
    return api_client


def _err(resp) -> dict:
    body = resp.json()
    assert set(body) == {"error"}, body
    err = body["error"]
    assert set(err) == {"code", "message", "request_id", "details"}, err
    assert err["request_id"] == resp.headers["X-Request-ID"]
    assert isinstance(err["message"], str) and err["message"]
    return err


# ---------------------------------------------------------------- health / meta
def test_health_and_readiness(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 200 and r.json()["database"]["ok"] is True
    root = client.get("/").json()
    assert root["name"] == "VECTORA" and "Not clinical advice" in root["notice"]


def test_security_headers_on_every_response(client):
    ok = client.get("/api/v1/health")
    assert ok.headers["X-Content-Type-Options"] == "nosniff"
    assert ok.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"
    assert ok.headers["X-Robots-Tag"] == "noindex"
    assert ok.headers["Content-Security-Policy"] == "default-src 'none'; frame-ancestors 'none'; base-uri 'none'"
    assert ok.headers["Cache-Control"] == "public, max-age=300"
    for bad in (client.get("/api/v1/does-not-exist"), client.get("/api/v1/indicators?page=0")):
        assert bad.headers["Cache-Control"] == "no-store"
        assert bad.headers["X-Content-Type-Options"] == "nosniff"
    docs = client.get("/api/v1/docs")
    assert docs.status_code == 200 and "cdn.jsdelivr.net" in docs.headers["Content-Security-Policy"]
    too_long = client.get("/api/v1/health?q=" + "a" * 2500)
    assert too_long.status_code == 414 and _err(too_long)["code"] == "QUERY_TOO_LARGE"
    assert too_long.headers["X-Content-Type-Options"] == "nosniff"


def test_request_id_is_echoed_only_when_inert(client):
    ok = client.get("/api/v1/health", headers={"X-Request-ID": "abc-123_def.ghi"})
    assert ok.headers["X-Request-ID"] == "abc-123_def.ghi"
    for hostile in ("<script>alert(1)</script>", "x" * 80, "ok\r\nX-Injected: 1", "é-request"):
        try:
            r = client.get("/api/v1/health", headers={"X-Request-ID": hostile})
        except ValueError:  # the client itself refuses malformed header values: fine
            continue
        rid = r.headers["X-Request-ID"]
        assert len(rid) == 12 and rid.isalnum() and rid != hostile


@pytest.mark.parametrize(
    "path,status,code",
    [
        ("/api/v1/does-not-exist", 404, "NOT_FOUND"),
        ("/api/v1/health/ready", 405, "METHOD_NOT_ALLOWED"),  # POST to a GET route
        ("/api/v1/indicators/NOPE", 422, "VALIDATION_ERROR"),
        ("/api/v1/indicators?page=0", 422, "VALIDATION_ERROR"),
        ("/api/v1/indicators/TEST_SRC:NOPE", 404, "NOT_FOUND"),
        ("/api/v1/geographies/E99999999", 404, "NOT_FOUND"),
        ("/api/v1/forecasts/not-a-uuid", 422, "VALIDATION_ERROR"),
        ("/api/v1/admin/rebuild-coverage", 403, "FORBIDDEN"),  # POST, admin disabled
    ],
)
def test_error_envelope_is_consistent(client, path, status, code):
    r = client.post(path) if path.endswith("rebuild-coverage") or path.endswith("ready") else client.get(path)
    assert r.status_code == status, r.text
    err = _err(r)
    assert err["code"] == code
    assert "Traceback" not in r.text and "psycopg" not in r.text and 'File "/' not in r.text


def test_internal_error_never_leaks_details(api_client, monkeypatch):
    secret = "sk-live-SUPERSECRETVALUE"
    boom = RuntimeError(f"connection string postgres://user:{secret}@db/internal")

    def _broken():
        raise boom
        yield  # pragma: no cover

    from vectora.db.session import get_session

    api_client.app.dependency_overrides[get_session] = _broken
    r = api_client.get("/api/v1/indicators")
    assert r.status_code == 500
    assert _err(r)["code"] == "INTERNAL_ERROR"
    assert secret not in r.text and "RuntimeError" in r.json()["error"]["details"]["type"]


# -------------------------------------------------------------------- catalogue
def test_pagination_is_bounded(client):
    assert client.get("/api/v1/indicators").json()["pagination"] == {
        "page": 1,
        "page_size": 100,
        "total": 5,
        "pages": 1,
    }
    assert client.get("/api/v1/indicators?page_size=500").status_code == 200
    for qs in ("page_size=501", "page_size=0", "page=0", "page=-1", "page_size=abc"):
        assert client.get(f"/api/v1/indicators?{qs}").status_code == 422
    page2 = client.get("/api/v1/indicators?page_size=1&page=2").json()
    assert page2["pagination"]["page"] == 2 and len(page2["items"]) == 1
    assert client.get("/api/v1/indicators?page_size=1&page=9").json()["items"] == []


def test_indicator_catalog_carries_source_and_nation(client):
    items = client.get("/api/v1/indicators?source=TEST_SRC").json()["items"]
    assert {i["indicator_id"] for i in items} == {X, Y, "TEST_SRC:YW", "TEST_SRC:G", "TEST_SRC:N"}
    x = client.get(f"/api/v1/indicators/{X}").json()
    assert x["source_code"] == "TEST_SRC" and x["nation_scope"] == "E92000001" and x["version"] == 1
    assert "definition" in x and "license_note" in x and x["unit"] == "units"  # fields always present
    sources = client.get("/api/v1/sources").json()
    assert {s["source_id"] for s in sources} >= {"TEST_SRC"} and sources[0]["license_code"]
    snaps = client.get("/api/v1/sources/TEST_SRC/snapshots").json()
    assert snaps["items"] and snaps["items"][0]["raw_sha256"] and len(snaps["items"][0]["raw_sha256"]) == 64
    runs = client.get("/api/v1/sources/TEST_SRC/runs").json()
    assert runs and runs[0]["status"] == "succeeded" and len(runs[0]["content_sha256"]) == 64
    assert runs[0]["transformation_version"] and runs[0]["code_version"] and runs[0]["raw_sha256"]
    assert client.get("/api/v1/sources/NOPE/runs").status_code == 404
    assert client.get("/api/v1/sources/TEST_SRC/runs?limit=0").status_code == 422


def test_geographies_and_terminated_codes(client):
    current = client.get("/api/v1/geographies?nation=E92000001&geo_type=upper_tier_la").json()
    assert {g["geo_code"] for g in current["items"]} == set(AREAS)  # terminated area hidden by default
    assert all(g["status"] == "current" and g["valid_to"] is None for g in current["items"])
    with_old = client.get("/api/v1/geographies?nation=E92000001&geo_type=upper_tier_la&include_terminated=true").json()
    old = next(g for g in with_old["items"] if g["geo_code"] == "E06000006")
    assert old["valid_to"] == "2025-03-31" and old["status"] == "terminated"
    detail = client.get("/api/v1/geographies/E06000006").json()
    assert "terminated on 2025-03-31" in detail["hierarchy_note"]
    assert client.get("/api/v1/geographies?q=z").status_code == 422  # name search needs >= 2 characters
    assert [g["geo_code"] for g in client.get("/api/v1/geographies?q=Unit%20A").json()["items"]] == [
        "E06000001",
        "W06000001",
    ]


# ----------------------------------------------------------------- observations
def test_observations_are_nation_labelled_and_filtered(client):
    all_obs = client.get(f"/api/v1/observations?indicator_id={X}&page_size=500").json()
    assert all_obs["pagination"]["total"] == 50 and len(all_obs["items"]) == 50
    assert {o["nation_code"] for o in all_obs["items"]} == {"E92000001"}
    assert all(
        o["indicator_id"] == X and o["indicator_version"] == 1 and o["status"] == "observed" for o in all_obs["items"]
    )
    assert all(len(o["snapshot_id"]) == 36 and o["provenance"] for o in all_obs["items"])  # provenance on every row
    assert {o["period_start_year"] for o in all_obs["items"]} == set(YEARS)
    a_only = client.get(f"/api/v1/observations?indicator_id={X}&geo_code=E06000001").json()
    assert {o["geo_code"] for o in a_only["items"]} == {"E06000001"}
    wales = client.get("/api/v1/observations?indicator_id=TEST_SRC:YW&nation=W92000004").json()
    assert wales["items"] and {o["nation_code"] for o in wales["items"]} == {"W92000004"}  # never England rows
    wrong_nation = client.get("/api/v1/observations?indicator_id=TEST_SRC:YW&nation=E92000001").json()
    assert wrong_nation["items"] == []  # an England filter never returns Welsh rows
    missing = client.get("/api/v1/observations?indicator_id=TEST_SRC:G&status=suppressed").json()
    assert (
        len(missing["items"]) == 1
        and missing["items"][0]["value"] is None
        and missing["items"][0]["status"] == "suppressed"
    )


def test_unknown_geography_and_injection_strings(client):
    r = client.get(f"/api/v1/observations?indicator_id={X}&geo_codes=E06000001,E99999999")
    assert r.status_code == 422 and _err(r)["details"]["unknown"] == ["E99999999"]
    for hostile in ("E06000001'; DROP TABLE observation; --", "%' OR '1'='1' --", "E06000001 OR 1=1"):
        r = client.get("/api/v1/observations", params={"indicator_id": X, "geo_codes": hostile})
        assert r.status_code in (200, 422)
        if r.status_code == 200:
            assert r.json()["items"] == []
    assert client.get("/api/v1/observations?indicator_id=nope").status_code == 422  # pattern enforced
    # a NUL byte (percent-encoded) is refused at the edge: 422, never a driver error
    assert client.get(f"/api/v1/observations?indicator_id={X}&geo_code=E0600%000001").status_code == 422
    # nothing was executed as SQL: the table is intact
    assert client.get(f"/api/v1/observations?indicator_id={X}").json()["pagination"]["total"] == 50


# --------------------------------------------------------------------- analytics
def test_trend_known_answer_and_gap_preservation(client):
    t = client.get(f"/api/v1/trends?indicator_id={X}&geo_code=E06000001").json()
    st = t["statistics"]
    assert st["n_observed"] == 10 and st["n_points"] == 10 and st["gaps"] == []
    assert st["change_abs"] == pytest.approx(9.0) and st["change_rel_pct"] == pytest.approx(90.0)
    assert st["ols"]["slope_per_year"] == pytest.approx(1.0) and st["ols"]["r_squared"] == pytest.approx(1.0)
    assert st["ols"]["n"] == 10 and st["ols"]["fit_period"] == [2015, 2024] and st["method_version"] == "stat-1.0"
    assert [p["value"] for p in t["points"]] == pytest.approx([10.0 + i for i in range(10)])
    assert st["first"] == {"period_start_year": 2015, "value": 10.0} and st["last"] == {
        "period_start_year": 2024,
        "value": 19.0,
    }
    assert t["geography"]["geo_code"] == "E06000001" and t["indicator"]["indicator_id"] == X and t["unit"] == "units"
    assert len(t["provenance"]) == 1 and t["provenance"][0]["raw_sha256"]
    assert any("not clinical" in w.lower() for w in t["warnings"]) and any(
        "caus" in w.lower() for w in t["warnings"] + [st["change_note"]]
    )
    assert client.get(f"/api/v1/trends?indicator_id={X}&geo_code=E99999999").status_code == 422
    assert client.get("/api/v1/trends?indicator_id=NOPE:1&geo_code=E06000001").status_code == 404
    m = client.get(f"/api/v1/trends/multi?indicator_id={X}&geo_codes=E06000001,E06000002").json()
    assert [s_["geo_code"] for s_ in m["series"]] == ["E06000001", "E06000002"] and m["unit"] == "units"
    assert all(len(s_["points"]) == 10 for s_ in m["series"])
    assert client.get(f"/api/v1/trends/multi?indicator_id={X}&geo_codes=E06000001,E99999999").status_code == 422


def test_trend_gap_is_never_interpolated(client):
    g = client.get("/api/v1/trends?indicator_id=TEST_SRC:G&geo_code=E06000001").json()
    st = g["statistics"]
    assert st["n_observed"] == 9 and st["n_points"] == 10
    assert st["gaps"] == [{"period_start_year": 2020, "status": "suppressed", "value_note": "too small"}]
    assert len(g["points"]) == 10  # the gap year is present with a null value
    gap = next(p for p in g["points"] if p["period_start_year"] == 2020)
    assert gap["value"] is None and gap["status"] == "suppressed" and gap["value_note"] == "too small"
    assert any("no interpolation" in w for w in g["warnings"])


def test_comparison_ranks_and_excludes_missing(client):
    c = client.get(f"/api/v1/compare?indicator_id={X}&period_start=2024").json()
    assert c["n_areas"] == 5 and c["nation"] == "E92000001" and c["unit"] == "units"
    assert c["period"] == {"period_start_year": 2024, "period_range_years": 1, "label": "2024"}
    top = c["areas"][0]
    assert top["geo_code"] == "E06000005" and top["value"] == 59.0 and top["rank_high_to_low"] == 1
    assert [a["rank_high_to_low"] for a in c["areas"]] == [1, 2, 3, 4, 5]
    assert c["statistics"]["median"] == pytest.approx(39.0) and c["statistics"]["n"] == 5
    # [19, 29, 39, 49, 59]: type-7 quartiles land exactly on the 2nd and 4th order statistics
    assert c["statistics"]["q1"] == pytest.approx(29.0) and c["statistics"]["q3"] == pytest.approx(49.0)
    assert c["statistics"]["iqr"] == pytest.approx(20.0) and c["statistics"]["mean"] == pytest.approx(39.0)
    assert c["coverage"] == {
        "n_observed": 5,
        "n_suppressed": 0,
        "n_missing": 0,
        "n_not_published": 0,
        "n_provisional": 0,
        "n_proxy": 0,
    }
    assert any("rank" in w.lower() and "better" in w for w in c["warnings"])
    g = client.get("/api/v1/compare?indicator_id=TEST_SRC:G&period_start=2020").json()
    assert g["coverage"]["n_suppressed"] == 1 and g["coverage"]["n_observed"] == 0 and g["n_areas"] == 1
    assert g["areas"][0]["value"] is None and "rank_high_to_low" not in g["areas"][0]  # unranked, not rank 0
    assert any("suppressed" in w for w in g["warnings"])
    assert client.get(f"/api/v1/compare?indicator_id={X}&period_start=3000").status_code == 422
    assert client.get(f"/api/v1/compare?indicator_id={X}&period_start=2024&nation=W92000004").status_code == 404


def test_coverage_matrix_and_counts(client):
    cov = client.get(f"/api/v1/coverage?indicator_id={X}").json()
    assert len(cov) == 1 and cov[0]["total_areas"] == 5 and cov[0]["areas_with_data"] == 5
    assert cov[0]["n_observed"] == 50 and cov[0]["n_missing"] == 0 and cov[0]["n_periods"] == 10
    assert cov[0]["first_period_start"] == 2015 and cov[0]["last_period_start"] == 2024 and cov[0]["matrix"] is None
    m = client.get("/api/v1/coverage?indicator_id=TEST_SRC:G&matrix=true").json()[0]["matrix"]
    assert m["kind"] == "area_by_period" and m["periods"] == YEARS and len(m["rows"]) == 5
    row_a = next(r for r in m["rows"] if r["geo_code"] == "E06000001")
    assert row_a["statuses"][YEARS.index(2020)] == "suppressed" and set(row_a["statuses"]) == {"observed", "suppressed"}
    cell = next(c_ for c_ in m["cells"] if c_["period_start_year"] == 2020 and c_["status"] == "suppressed")
    assert cell["areas"] == 1
    assert client.get("/api/v1/coverage?indicator_id=TEST_SRC:NOPE").status_code == 404


def test_association_gate_and_known_answer(client):
    ok = client.get(f"/api/v1/associations?indicator_x={X}&indicator_y={Y}&period_start=2023").json()
    st = ok["statistics"]
    assert st["n_paired"] == 5 and st["n_unpaired_dropped"] == 0 and ok["n_x"] == 5 and ok["n_y"] == 5
    assert st["pearson_r"] == pytest.approx(1.0) and st["spearman_rho"] == pytest.approx(1.0)
    assert st["pearson_p"] == pytest.approx(0.0, abs=1e-9) and st["method_version"] == "stat-1.0"
    assert "causation" in st["warning"] and ok["nation"] == "E92000001" and len(ok["provenance"]) == 2
    assert [(p["geo_code"], p["x"], p["y"]) for p in ok["pairs"]][:2] == [
        ("E06000001", 18.0, 36.0),
        ("E06000002", 28.0, 56.0),
    ]
    assert any("causal" in w.lower() for w in ok["warnings"])
    # fail closed: a Welsh indicator against an English one, asked as England or Wales, is never compared
    for nation in ("E92000001", "W92000004"):
        r = client.get(
            f"/api/v1/associations?indicator_x={X}&indicator_y=TEST_SRC:YW&period_start=2023&nation={nation}"
        )
        assert r.status_code == 409
        assert _err(r)["code"] == "NOT_COMPARABLE" and r.json()["error"]["details"]["reasons"]
    # the gate itself is unit-tested for the national/international mixing rule; an unknown WB id is a 404
    assert (
        client.get(f"/api/v1/associations?indicator_x={X}&indicator_y=WB_WDI:SP.POP.TOTL&period_start=2023").status_code
        == 404
    )
    assert client.get(f"/api/v1/associations?indicator_x=nope&indicator_y={Y}&period_start=2023").status_code == 422
    assert client.get(f"/api/v1/associations?indicator_x={X}&indicator_y={Y}&period_start=1800").status_code == 422


def test_rate_limit_is_bounded_and_enveloped(client):
    url = f"/api/v1/associations?indicator_x={X}&indicator_y={Y}&period_start=2023"
    codes = [client.get(url).status_code for _ in range(61)]
    assert codes[:60] == [200] * 60 and codes[60] == 429
    r = client.get(url)
    assert _err(r)["code"] == "RATE_LIMITED" and r.headers["Cache-Control"] == "no-store"
    assert client.get("/api/v1/health").status_code == 200  # other paths unaffected


def test_forecast_endpoints_are_gated(client, monkeypatch):
    # evaluation is an admin operation; without a configured token the endpoint is disabled outright
    r = client.post("/api/v1/forecasts", json={"indicator_id": X, "geo_code": "E06000001"})
    assert r.status_code == 403 and _err(r)["code"] == "FORBIDDEN"
    monkeypatch_settings(monkeypatch, admin_token="integration-test-admin-token-0123456789")
    assert client.post("/api/v1/forecasts", json={"indicator_id": X, "geo_code": "E06000001"}).status_code == 401
    r = client.post(
        "/api/v1/forecasts", json={"indicator_id": X, "geo_code": "E06000001"}, headers={"X-Admin-Token": "wrong"}
    )
    assert r.status_code == 401 and _err(r)["code"] == "UNAUTHORIZED"
    headers = {"X-Admin-Token": "integration-test-admin-token-0123456789"}
    r = client.post("/api/v1/forecasts", json={"indicator_id": X, "geo_code": "E06000001"}, headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["decision"] == "ineligible" and body["eligibility"]["reasons"] == ["fewer_than_12_annual_observations"]
    assert body["forecast"] is None or body["forecast"].get("interval") is None
    for bad in (
        {"indicator_id": "nope", "geo_code": "E06000001"},
        {"indicator_id": X, "geo_code": "E06000\x000001"},
        {},
    ):
        assert client.post("/api/v1/forecasts", json=bad, headers=headers).status_code == 422
    listing = client.get(f"/api/v1/forecasts?indicator_id={X}").json()
    assert (
        listing["summary"]["by_decision"].get("ineligible", 0) >= 1 and listing["runs"][0]["decision"] == "ineligible"
    )
    assert client.get("/api/v1/forecasts?decision=bogus").status_code == 422
    run_id = listing["runs"][0]["run_id"]
    one = client.get(f"/api/v1/forecasts/{run_id}")
    assert one.status_code == 200 and one.json()["run_id"] == run_id
    assert client.get("/api/v1/forecasts/00000000-0000-0000-0000-000000000000").status_code == 404


def test_admin_rebuild_coverage(client, monkeypatch):
    assert client.post("/api/v1/admin/rebuild-coverage").status_code == 403
    monkeypatch_settings(monkeypatch, admin_token="integration-test-admin-token-0123456789")
    assert client.post("/api/v1/admin/rebuild-coverage").status_code == 401
    r = client.post(
        "/api/v1/admin/rebuild-coverage", headers={"X-Admin-Token": "integration-test-admin-token-0123456789"}
    )
    assert r.status_code == 200 and r.json() == {
        "recomputed": 4
    }  # one per area-level indicator (national-only series have no coverage row)


def monkeypatch_settings(monkeypatch, **overrides) -> None:
    """Swap the cached settings for a copy with overrides; restored after the test."""
    patched = get_settings().model_copy(update=overrides)
    monkeypatch.setattr(app_module, "get_settings", lambda: patched)


# ----------------------------------------------------------------------- exports
def test_exports_persist_manifest_and_match_hash(client, db_session):
    r = client.get(f"/api/v1/exports/observations.csv?indicator_id={X}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert r.headers["content-disposition"].startswith("attachment;")
    assert "max-age" in r.headers["Cache-Control"]  # public data; a short shared cache is fine
    body = r.content
    assert hashlib.sha256(body).hexdigest() == r.headers["X-Content-SHA256"]
    rows = list(io.StringIO(body.decode("utf-8")))
    assert rows[0].startswith("indicator_id,indicator_version,geo_code") and len(rows) == 51
    export_id = r.headers["X-Export-Id"]
    manifest = db_session.scalars(select(ExportManifest).where(ExportManifest.export_id == export_id)).all()
    assert (
        len(manifest) == 1
        and manifest[0].row_count == 50
        and manifest[0].content_sha256 == r.headers["X-Content-SHA256"]
    )
    fetched = client.get(f"/api/v1/exports/manifests/{export_id}")
    assert fetched.status_code == 200 and fetched.json()["row_count"] == 50
    assert client.get("/api/v1/exports/manifests/00000000-0000-0000-0000-000000000000").status_code == 404
    trend = client.get(f"/api/v1/exports/trend.csv?indicator_id={X}&geo_code=E06000001")
    assert trend.status_code == 200 and len(trend.content.decode().splitlines()) == 11
    assert client.get(f"/api/v1/exports/trend.csv?indicator_id={X}&geo_code=E99999999").status_code == 422
    # the comparability gate applies to exports as well: 409, never a 500 and never a silent CSV
    bad = client.get(f"/api/v1/exports/association.csv?indicator_x={X}&indicator_y=TEST_SRC:YW&period_start=2023")
    assert bad.status_code == 409 and _err(bad)["code"] == "NOT_COMPARABLE"
    assoc = client.get(f"/api/v1/exports/association.csv?indicator_x={X}&indicator_y={Y}&period_start=2023")
    assert assoc.status_code == 200 and len(assoc.content.decode().splitlines()) == 6  # header + 5 pairs
    cmp = client.get(f"/api/v1/exports/comparison.csv?indicator_id={X}&period_start=2024")
    assert cmp.status_code == 200 and len(cmp.content.decode().splitlines()) == 6
    fc = client.get("/api/v1/exports/forecasts.csv")
    assert fc.status_code == 200 and fc.headers["X-Export-Id"]
    cov = client.get(f"/api/v1/exports/coverage.csv?indicator_id={X}")
    assert cov.status_code == 200


# ---------------------------------------------------------------- coverage docs
def test_uk_coverage_is_explicit_about_gaps(client, db_session):
    uk = client.get("/api/v1/uk-coverage").json()
    assert "never presented as UK-wide" in uk["statement"]
    assert (
        uk["sources_by_nation"]["N92000002"] == []
        and "No verified programmatic health source" in uk["northern_ireland"]
    )
    # derived from national-level rows in the registry (never hard-coded): area-level series
    # are not promoted to "national sources", and every nation is listed even when empty
    assert uk["sources_by_nation"]["E92000001"] == ["TEST_SRC (1 indicator)"]
    assert uk["sources_by_nation"]["W92000004"] == [] and uk["sources_by_nation"]["S92000003"] == []
    assert set(uk["observed_rows_by_nation"]) >= {"E92000001", "W92000004"}
    nations = client.get("/api/v1/nations").json()
    assert {n["nation_code"] for n in nations} == {"E92000001", "W92000004", "S92000003", "N92000002", "K02000001"}
    assert next(n for n in nations if n["nation_code"] == "K02000001")["is_uk_aggregate"] is True
    methods = client.get("/api/v1/methods").json()
    assert methods["method_versions"]["forecast"] == "fc-1.0" and "type 7" in methods["quantile_convention"]
    findings = client.get("/api/v1/quality-findings").json()
    assert isinstance(findings, list)
    # GET analytics never write; provenance records come from the offline batch (CLI `analyze`)
    assert client.get("/api/v1/analyses").json() == []
    from vectora.services import batch

    persisted = batch.run_headline_analyses(db_session)
    assert persisted["persisted"].get("trend", 0) >= 1  # the synthetic national series (indicator N)
    runs = client.get("/api/v1/analyses").json()
    assert len(runs) >= 1 and {"analysis_type", "method_version", "result_sha256", "n", "snapshot_refs"} <= set(runs[0])
    assert len(runs[0]["result_sha256"]) == 64 and runs[0]["analysis_type"] in {"trend", "comparison"}


def test_openapi_is_valid_and_matches_committed(client):
    spec = client.get("/api/v1/openapi.json").json()
    assert spec["openapi"] == "3.1.0" and spec["info"]["title"] == "VECTORA API"
    assert len(spec["paths"]) >= 30
    for path, ops in spec["paths"].items():
        for method, op in ops.items():
            assert op["operationId"], f"{method} {path} lacks operationId"
            assert "422" in op["responses"] or "200" in op["responses"], op
    text_blob = json.dumps(spec)
    for needle in ("ghp_", "postgres://", "postgresql+psycopg", "password", "api_key", "Bearer "):
        assert needle not in text_blob
    committed = json.loads((REPO / "data" / "schemas" / "openapi.json").read_text())
    # the committed snapshot is the published contract; regenerate with `vectora openapi` after a change
    assert committed["paths"] == spec["paths"], "OpenAPI snapshot is stale (paths): run `python -m vectora.cli openapi`"
    assert committed["components"] == spec["components"], "OpenAPI snapshot is stale (schemas)"


def test_raw_database_never_leaks_sql_in_responses(client):
    r = client.get(f"/api/v1/observations?indicator_id={X}")
    assert "select " not in r.text.lower() and "observation.snapshot_id" not in r.text
