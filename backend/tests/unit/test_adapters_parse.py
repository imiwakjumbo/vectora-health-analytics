"""Source adapters: parsing and fetch logic for every publisher format.

The fixtures here are small SYNTHETIC samples written in each publisher's documented layout
(ArcGIS JSON, ONS API JSON/CSV, CKAN JSON, World Bank JSON v2). No raw extract is committed.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date, datetime

import pytest

from vectora.adapters.base import RawCapture, RetrievalStatus
from vectora.adapters.ons_geography import ONSGeographyAdapter, parse_uk_date, terminated_geographies
from vectora.adapters.ons_population import ONSPopulationAdapter
from vectora.adapters.phs_scotland import PHSScotlandAdapter, _fy_period
from vectora.adapters.registry import all_adapters, get_adapter
from vectora.adapters.statswales import StatsWalesAdapter
from vectora.adapters.worldbank import WorldBankAdapter
from vectora.enums import ObservationStatus

NOW = datetime(2026, 1, 1)


def cap(ref: str, body: bytes | str, ctype: str = "text/csv") -> RawCapture:
    body = body.encode("utf-8") if isinstance(body, str) else body
    return RawCapture(ref, f"https://example.invalid/{ref}", NOW, 200, {"content-type": ctype}, body, "test")


def csv_bytes(header: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(header)
    w.writerows(rows)
    return buf.getvalue().encode("utf-8")


def keyed(records):
    return {(r.geo_code, r.source_indicator_code, r.sex, r.age_group, r.period.start_year): r for r in records}


# --------------------------------------------------------------- fake HTTP client
class FakeResponse:
    def __init__(self, body: bytes | str, status: int = 200, ctype: str = "application/json", url: str = ""):
        self.status_code = status
        self.headers = {"content-type": ctype}
        self.content = body.encode() if isinstance(body, str) else body
        self.request = type("Req", (), {"url": url})()


class FakeClient:
    """Routes by URL fragment (in order) or by a (url, params) router; records every call."""

    def __init__(self, routes: dict[str, FakeResponse] | None = None, router=None) -> None:
        self.routes = routes or {}
        self.router = router
        self.calls: list[tuple[str, dict | None]] = []

    def get(self, url: str, params: dict | None = None) -> FakeResponse:
        self.calls.append((url, params))
        if self.router is not None:
            routed = self.router(url, params)
            if routed is not None:
                return routed
        for fragment, response in self.routes.items():
            if fragment in url:
                return response
        return FakeResponse("no route", status=404, ctype="text/plain", url=url)

    def close(self) -> None:
        pass


# ------------------------------------------------------------------------- registry
def test_registry_lists_every_source_in_ingestion_order():
    ids = [a.source_id for a in all_adapters()]
    assert ids == ["ONS_GEOGRAPHY", "OHID_FINGERTIPS", "ONS_MYE", "PHS_SCOT", "STATSWALES", "WB_WDI"]
    assert get_adapter("PHS_SCOT").publisher.startswith("Public Health Scotland")
    with pytest.raises(KeyError):
        get_adapter("NOPE")
    for adapter in all_adapters():
        assert adapter.license_code and adapter.attribution_text and adapter.adapter_version
        assert adapter.api_base_url is not None
        for meta in adapter.indicator_metadata():
            assert meta.source_code == adapter.source_id


# ------------------------------------------------------------------ ONS geography
def _arcgis(features: list[dict]) -> bytes:
    return json.dumps({"features": [{"attributes": f} for f in features]}).encode()


def _code_history(equivalents: list[dict], changes: list[dict]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, rows in (("Equivalents.csv", equivalents), ("Changes.csv", changes)):
            out = io.StringIO()
            w = csv.DictWriter(out, fieldnames=list(rows[0]), lineterminator="\r\n")
            w.writeheader()
            w.writerows(rows)
            z.writestr(name, out.getvalue().encode("cp1252"))
    return buf.getvalue()


def test_ons_geography_registers_build_the_geography_spine():
    captures = [
        cap(
            "ons_geography_ctyua",
            _arcgis(
                [
                    {"CTYUA26CD": "E06000001", "CTYUA26NM": "Area A"},
                    {"CTYUA26CD": "W06000001", "CTYUA26NM": "Welsh Area 1"},
                    {"CTYUA26CD": "S12000010", "CTYUA26NM": "Scottish Area 1"},
                ]
            ),
        ),
        cap(
            "ons_geography_lad",
            _arcgis(
                [
                    {"LAD26CD": "E07000001", "LAD26NM": "District A"},
                    {"LAD26CD": "E08000001", "LAD26NM": "Metropolitan A"},
                ]
            ),
        ),
        cap("ons_geography_countries", _arcgis([{"CTRY26CD": "E92000001", "CTRY26NM": "England"}])),
    ]
    geos = {g["geo_code"]: g for g in ONSGeographyAdapter().geographies(captures)}
    assert set(geos) >= {"K02000001", "E92000001", "W92000004", "S92000003", "N92000002"}  # nations always
    assert geos["K02000001"]["metadata"] == {"is_uk_aggregate": True}
    assert geos["W92000004"]["parent_geo_code"] == "K02000001"
    assert geos["E06000001"]["geo_type"] == "upper_tier_la"
    assert geos["E06000001"]["nation_code"] == "E92000001"
    assert geos["W06000001"]["nation_code"] == "W92000004"
    assert geos["S12000010"]["nation_code"] == "S92000003"
    assert geos["E07000001"]["geo_type"] == "district" and geos["E07000001"]["parent_geo_code"] is None
    assert geos["E08000001"]["geo_type"] == "upper_tier_la"
    assert all(g["boundary_vintage"] == "DEC_2026" for g in geos.values())
    # without captures the spine is not invented; the adapter produces no observations
    assert ONSGeographyAdapter().geographies(None) == []
    assert ONSGeographyAdapter().parse(captures) == []


def test_terminated_codes_keep_their_history_and_official_successor():
    content = _code_history(
        [
            # terminated since April 2023, upper tier -> retained
            {
                "ENTITYCD": "E08",
                "GEOGCD": "E08000016",
                "GEOGNM": "Barnsley",
                "STATUS": "Terminated",
                "OPER_DATE": "01/04/2011 00:00:00",
                "TERM_DATE": "31/03/2025 00:00:00",
            },
            # an older termination (before the OHID structure date) -> not retained
            {
                "ENTITYCD": "E08",
                "GEOGCD": "E08000002",
                "GEOGNM": "Old Area",
                "STATUS": "Terminated",
                "OPER_DATE": "01/04/1998 00:00:00",
                "TERM_DATE": "01/04/2011 00:00:00",
            },
            # a district (not upper tier) -> ignored
            {
                "ENTITYCD": "E07",
                "GEOGCD": "E07000099",
                "GEOGNM": "Old District",
                "STATUS": "Terminated",
                "OPER_DATE": "01/04/2011 00:00:00",
                "TERM_DATE": "01/04/2024 00:00:00",
            },
            # still existing -> ignored
            {
                "ENTITYCD": "E08",
                "GEOGCD": "E08000003",
                "GEOGNM": "Still Here",
                "STATUS": "Existing",
                "OPER_DATE": "01/04/2011 00:00:00",
                "TERM_DATE": "",
            },
        ],
        [
            {"GEOGCD_P": "E08000016", "GEOGNM_P": "Barnsley", "GEOGCD": "E08000038", "GEOGNM": "Barnsley"},
            {"GEOGCD_P": "E08000016", "GEOGNM_P": "Barnsley", "GEOGCD": "E08000039", "GEOGNM": "Sheffield"},
        ],
    )
    rows = terminated_geographies(content)
    assert [r["geo_code"] for r in rows] == ["E08000016"]
    barnsley = rows[0]
    assert barnsley["valid_to"] == date(2025, 3, 31) and barnsley["valid_from"] == date(2011, 4, 1)
    assert barnsley["metadata"]["succeeded_by"] == "E08000038"  # name-identical successor only
    assert barnsley["geo_type"] == "upper_tier_la" and barnsley["nation_code"] == "E92000001"
    assert parse_uk_date("31/03/2025") == date(2025, 3, 31) and parse_uk_date("") is None
    with pytest.raises(zipfile.BadZipFile):
        terminated_geographies(b"not a zip")


def test_ons_geography_fetch_requests_every_register_and_the_code_history():
    client = FakeClient(
        {
            "CTYUA_DEC_2026_UK_NC": FakeResponse("[]", ctype="application/json"),
            "LAD_DEC_2026_UK_NC": FakeResponse("[]", ctype="application/json"),
            "CTRY_DEC_2026_UK_NC": FakeResponse("[]", ctype="application/json"),
            "content/items": FakeResponse(b"PK", ctype="application/zip"),
        }
    )
    caps = ONSGeographyAdapter().fetch(client)
    assert [c.dataset_ref for c in caps] == [
        "ons_geography_ctyua",
        "ons_geography_lad",
        "ons_geography_countries",
        "ons_geography_code_history",
    ]
    assert all(c.retrieval_status == RetrievalStatus.ok for c in caps)
    # the register queries are bounded (page size) and JSON
    first_url, first_params = client.calls[0]
    assert first_url.endswith("/FeatureServer/0/query")
    assert first_params["f"] == "json" and first_params["resultRecordCount"] == 5000
    # a register answered with HTML instead of JSON is recorded as failed, never half-read
    client = FakeClient({"CTYUA_DEC_2026_UK_NC": FakeResponse("<html>", ctype="text/html")})
    assert ONSGeographyAdapter().fetch(client)[0].error_message.startswith("unexpected content-type")


# ---------------------------------------------------------------- ONS population
MYE_HEADER = ["administrative-geography", "Geography", "Time", "sex", "single-year-of-age", "v4_0"]


def test_ons_population_aggregates_age_bands_and_derives_the_65_plus_share():
    rows = []
    for age, n in (("total", 1000), ("5", 100), ("40", 300), ("70", 200), ("90", 50)):
        rows.append(["E06000001", "Area A", 2023, "all", age, n])
    rows += [
        ["E92000001", "England", 2023, "female", "total", 28000000],  # a nation row is retained
        ["E01000001", "Small LSOA", 2023, "all", "total", 1500],  # not upper tier: dropped
        ["S12000010", "Scottish Area", 2023, "all", "total", 1000],  # not in this edition: dropped
    ]
    adapter = ONSPopulationAdapter()
    out = adapter.parse([cap("ons_mye_csv", csv_bytes(MYE_HEADER, rows))])
    got = keyed(out)
    assert {k[0] for k in got} == {"E06000001", "E92000001"}  # LSOA and Scottish rows never load
    for band, expected in (("0-17", 100), ("18-64", 300), ("65+", 250)):
        r = got[("E06000001", "resident-population", "All", band, 2023)]
        assert r.value == expected and r.extra["sum_of_single_years"] is True
    total = got[("E06000001", "resident-population", "All", "All ages", 2023)]
    assert total.value == 1000 and total.extra["band_sum_matches_total"] is False  # sample bands sum to 650
    share = got[("E06000001", "pct-population-aged-65-plus", "All", "65+", 2023)]
    assert share.value == pytest.approx(25.0) and share.denominator == 1000 and share.count == 250
    assert share.extra == {"derived": True, "formula": "100 * pop65plus / pop_all_ages"}
    england = got[("E92000001", "resident-population", "Female", "All ages", 2023)]
    assert england.value == 28000000 and england.nation_code == "E92000001"
    # a percentage is never invented where no all-sexes total exists
    assert ("E92000001", "pct-population-aged-65-plus", "Female", "65+", 2023) not in got
    assert adapter.last_parse_stats["rows_kept"] == len(out)
    assert all(r.dataset_ref == "ons_mye_csv" for r in out)


def test_ons_population_without_a_csv_capture_produces_nothing():
    adapter = ONSPopulationAdapter()
    assert adapter.parse([]) == []
    failed = RawCapture(
        "ons_mye_csv", "https://api.beta.ons.gov.uk/x", NOW, 404, {}, b"", "t", 1, RetrievalStatus.failed, "HTTP 404"
    )
    assert adapter.parse([failed]) == []
    assert adapter.last_parse_stats == {}  # nothing was parsed, so nothing is reported


def test_ons_population_fetch_follows_dataset_edition_and_csv_links():
    version_href = "https://api.beta.ons.gov.uk/v1/datasets/mid-year-pop-est/editions/mid-2022/versions/3"
    csv_href = "https://api.beta.ons.gov.uk/v1/datasets/mid-year-pop-est/editions/mid-2022/versions/3/download/csv"
    dataset_json = json.dumps({"links": {"latest_version": {"href": version_href}}})
    version_json = json.dumps({"downloads": {"csv": {"href": csv_href}}})
    # routes match on URL fragments in order: the download link first (it contains the dataset path too)
    client = FakeClient(
        {
            "download/csv": FakeResponse("a,b\n1,2\n", ctype="text/csv", url=csv_href),
            "versions/3": FakeResponse(version_json),
            "/datasets/mid-year-pop-est": FakeResponse(dataset_json),
        }
    )
    caps = ONSPopulationAdapter().fetch(client)
    assert [c.dataset_ref for c in caps] == ["ons_mye_dataset", "ons_mye_version", "ons_mye_csv"]
    assert caps[-1].content == b"a,b\n1,2\n"
    # a 4xx on the dataset metadata stops the chain after one capture
    client = FakeClient({"/datasets/mid-year-pop-est": FakeResponse("nope", status=404, ctype="text/plain")})
    caps = ONSPopulationAdapter().fetch(client)
    assert len(caps) == 1 and caps[0].retrieval_status == RetrievalStatus.failed
    assert caps[0].error_message == "HTTP 404"
    # a CSV served with the wrong content type is recorded as failed, not parsed later
    client = FakeClient(
        {
            "download/csv": FakeResponse("<html>", ctype="text/html", url=csv_href),
            "versions/3": FakeResponse(version_json),
            "/datasets/mid-year-pop-est": FakeResponse(dataset_json),
        }
    )
    assert ONSPopulationAdapter().fetch(client)[-1].error_message.startswith("unexpected content-type")


# ------------------------------------------------------------------ NHS Scotland
POP_HEADER = ["CA", "Sex", "Year", "AllAges", "Age0", "Age10", "Age30", "Age66", "Age90plus", "CAQF", "SexQF"]


def test_phs_population_bands_and_65_plus_share_skip_the_scotland_total():
    rows = [
        ["S12000010", "All", 2022, 1000, 100, 100, 300, 200, 50, "", ""],
        ["S12000010", "Male", 2022, 500, 50, 50, 150, 100, 25, "", "Sex,Timing,Statistical Disclosure"],
        ["S92000003", "All", 2022, 9999, 999, 999, 2999, 1999, 499, "", ""],  # S92000003 = Scotland total
    ]
    adapter = PHSScotlandAdapter()
    got = keyed(adapter.parse([cap("phs_population_csv", csv_bytes(POP_HEADER, rows))]))
    assert {k[0] for k in got} == {"S12000010"}
    assert got[("S12000010", "resident-population", "All", "65+", 2022)].value == 250
    assert got[("S12000010", "pct-population-aged-65-plus", "All", "65+", 2022)].value == pytest.approx(25.0)
    male = got[("S12000010", "resident-population", "Male", "0-17", 2022)]
    assert male.value == 100 and male.value_note == "SexQF=Sex,Timing,Statistical Disclosure"
    assert all(r.nation_code == "S92000003" for r in got.values())
    assert adapter.last_parse_stats["population"]["rows_total"] == 3


def test_phs_alcohol_keeps_only_all_conditions_combined_stays_on_a_financial_year():
    header = [
        "Condition",
        "SMRType",
        "CA",
        "FinancialYear",
        "EASRStays",
        "NumberOfStays",
        "EASRPatients",
        "CAQF",
        "ICD10QF",
    ]
    rows = [
        ["All alcohol conditions", "Combined", "S12000010", "2019/20", "512.5", "300", "420", "", ""],
        ["All alcohol conditions", "Combined", "S92000003", "2019/20", "1", "1", "1", "", ""],  # Scotland total
        ["All alcohol conditions", "Psychiatric", "S12000010", "2019/20", "1", "1", "1", "", ""],  # other SMR type
        ["Alcohol-related liver damage", "Combined", "S12000010", "2019/20", "1", "1", "1", "", ""],
        ["All alcohol conditions", "Combined", "S12000011", "2019/20", ":", "0", ":", "Area,Disclosure", ""],
    ]
    got = keyed(PHSScotlandAdapter().parse([cap("phs_alcohol_csv", csv_bytes(header, rows))]))
    assert {k[0] for k in got} == {"S12000010", "S12000011"}
    stays = got[("S12000010", "alcohol-related-hospital-stays-easr", "Persons", "All ages", 2019)]
    assert stays.value == 512.5 and stays.count == 300 and stays.extra == {"easr_patients": 420.0}
    assert (stays.period.start_year, stays.period.end_year, stays.period.year_type) == (2019, 2020, "financial")
    assert stays.period.label == "2019/20" and stays.period.range_years == 1
    withheld = got[("S12000011", "alcohol-related-hospital-stays-easr", "Persons", "All ages", 2019)]
    assert withheld.value is None and withheld.status == ObservationStatus.missing
    assert withheld.value_note == "CAQF=Area,Disclosure"  # a withheld rate is missing, never zero
    assert _fy_period(" 2021/22").start_year == 2021
    with pytest.raises(ValueError, match="financial year"):
        _fy_period("2021")


def test_phs_cancer_keeps_confidence_intervals_and_flags():
    header = [
        "CancerSite",
        "CA",
        "Year",
        "Sex",
        "EASR",
        "EASRLower95pcConfidenceInterval",
        "EASRUpper95pcConfidenceInterval",
        "DeathsAllAges",
        "CrudeRate",
        "CancerSiteICD10Code",
        "SexQF",
        "EASRLower95pcConfidenceIntervalQF",
        "EASRUpper95pcConfidenceIntervalQF",
    ]
    rows = [
        [
            "All cancer types excl NMSC",
            "S12000010",
            2022,
            "All",
            "540.2",
            "520.1",
            "560.9",
            "300",
            "500.0",
            "C00-C97",
            "",
            "m",
            "",
        ],
        [
            "All cancer types excl NMSC",
            "S12000010",
            2022,
            "Females",
            "420.0",
            "400.0",
            "440.1",
            "150",
            "390.0",
            "C00-C97",
            "",
            "",
            "",
        ],
        ["Lung cancer", "S12000010", 2022, "All", "1", "1", "1", "1", "1", "C34", "", "", ""],
    ]
    got = keyed(PHSScotlandAdapter().parse([cap("phs_cancer_csv", csv_bytes(header, rows))]))
    assert len(got) == 2
    all_sexes = got[("S12000010", "cancer-mortality-easr-all-excl-nmsc", "Persons", "All ages", 2022)]
    assert (all_sexes.value, all_sexes.lower_ci_95, all_sexes.upper_ci_95) == (540.2, 520.1, 560.9)
    assert all_sexes.ci_missing is False
    assert all_sexes.value_note == "EASRLower95pcConfidenceIntervalQF=m"
    assert all_sexes.extra == {"crude_rate": 500.0, "icd10": "C00-C97"}
    assert got[("S12000010", "cancer-mortality-easr-all-excl-nmsc", "Female", "All ages", 2022)].count == 150


def test_phs_fetch_resolves_resource_urls_through_the_package_metadata():
    csv_url = "https://www.opendata.nhs.scot/fake/population.csv"
    package = "population-estimates"
    resources = {
        # only the CSV resource with the exact documented name is accepted
        package: [
            {"name": "Council Area (2019) Population Estimates", "format": "XLSX", "url": csv_url + ".xlsx"},
            {"name": "Council Area (2019) Population Estimates", "format": "CSV", "url": csv_url},
        ],
        # the other two packages exist but no longer expose the expected resource
        "alcohol-related-hospital-statistics-scotland": [{"name": "Renamed", "format": "CSV", "url": csv_url}],
        "cancer-mortality": [],
    }

    def router(url: str, params: dict | None) -> FakeResponse | None:
        if "package_show" not in url:
            return None
        return FakeResponse(json.dumps({"result": {"resources": resources.get((params or {}).get("id"), [])}}))

    client = FakeClient(
        {"fake/population.csv": FakeResponse("CA\nS12000010\n", ctype="text/csv", url=csv_url)}, router=router
    )
    caps = PHSScotlandAdapter().fetch(client)
    assert [c.dataset_ref for c in caps] == [
        "phs_population_package",
        "phs_population_csv",
        "phs_alcohol_package",
        "phs_alcohol_csv",
        "phs_cancer_package",
        "phs_cancer_csv",
    ]
    assert all(c.retrieval_status == RetrievalStatus.ok for c in caps[:2])
    assert caps[1].content == b"CA\nS12000010\n" and caps[1].request_url.startswith(csv_url)
    for key in ("alcohol", "cancer"):
        failed = next(c for c in caps if c.dataset_ref == f"phs_{key}_csv")
        assert failed.retrieval_status == RetrievalStatus.failed and failed.content == b""
        assert "not found in package" in (failed.error_message or "")


# -------------------------------------------------------------------- StatsWales
SW_HEADER = ["Area", "Year", "Sex", "Age", "Data values"]


def test_statswales_maps_names_to_codes_and_excludes_comparators():
    rows = [
        ["Isle of Anglesey", "2019", "Persons", "All Ages", 1000],
        ["Isle of Anglesey", "2019", "Persons", "Age 5", 100],
        ["Isle of Anglesey", "2019", "Persons", "Age 40", 300],
        ["Isle of Anglesey", "2019", "Persons", "Age 70", 200],
        ["Isle of Anglesey", "2019", "Persons", "Age 90 and over", 50],
        ["Isle of Anglesey", "2019", "Persons", "Age 65 and over", 250],  # a published band: not summed
        ["Wales", "Mid 2019", "Female", "Age 80", 900],
        ["England", "2019", "Persons", "All Ages", 1],  # comparator
        ["England- North East", "2019", "Persons", "All Ages", 1],  # English region: comparator
        ["Madeupshire", "2019", "Persons", "All Ages", 1],  # unknown area
        ["Wales", "no year", "Male", "Age 1", 1],  # unparseable year
    ]
    adapter = StatsWalesAdapter(name_to_code={"isle of anglesey": "W06000001"})
    got = keyed(adapter.parse([cap("statswales_population_csv", csv_bytes(SW_HEADER, rows))]))
    assert {k[0] for k in got} == {"W06000001", "W92000004"}
    assert got[("W06000001", "resident-population", "All", "65+", 2019)].value == 250  # 200 + 50
    assert got[("W06000001", "resident-population", "All", "18-64", 2019)].value == 300
    share = got[("W06000001", "pct-population-aged-65-plus", "All", "65+", 2019)]
    assert share.value == pytest.approx(25.0)
    wales = got[("W92000004", "resident-population", "Female", "65+", 2019)]
    assert wales.value == 900 and wales.nation_code == "W92000004"
    stats = adapter.last_parse_stats
    assert stats["unmatched_areas"] == {"Madeupshire": 1}
    assert stats["excluded_comparators"] == 2 and stats["mapped_areas"] == 2
    # without a name map nothing is guessed: only Wales loads and the area is reported as unmatched
    blind = StatsWalesAdapter()
    got = keyed(blind.parse([cap("statswales_population_csv", csv_bytes(SW_HEADER, rows))]))
    assert {k[0] for k in got} == {"W92000004"}
    assert "Isle of Anglesey" in blind.last_parse_stats["unmatched_areas"]
    assert StatsWalesAdapter().parse([]) == [] and StatsWalesAdapter().geographies() == []


def test_statswales_fetch_requests_the_dataset_and_its_csv_export():
    client = FakeClient(
        {
            "82d9faea-b515-41cd-aedb-8f4594f66ce5/download/csv": FakeResponse("Area\n", ctype="text/csv"),
            "82d9faea-b515-41cd-aedb-8f4594f66ce5": FakeResponse("{}"),
        }
    )
    caps = StatsWalesAdapter().fetch(client)
    assert [c.dataset_ref for c in caps] == ["statswales_dataset", "statswales_population_csv"]
    assert all(c.retrieval_status == RetrievalStatus.ok for c in caps)


# ------------------------------------------------------------------- World Bank
def _wb(rows: list[dict], page: int = 1, pages: int = 1) -> bytes:
    return json.dumps([{"page": page, "pages": pages, "per": 20000, "total": len(rows)}, rows]).encode()


def test_world_bank_keeps_only_countries_and_marks_missing_values():
    adapter = WorldBankAdapter()
    code = next(iter(adapter.indicator_metadata())).source_indicator_code
    body = _wb(
        [
            {
                "countryiso3code": "GBR",
                "date": "2020",
                "value": 79.3,
                "obs_status": "E",
                "decimal": 1,
                "indicator": {"id": "X.Y"},
            },
            {"countryiso3code": "GBR", "date": "2024", "value": None},  # not yet published -> missing
            {"countryiso3code": "WLD", "date": "2020", "value": 72.8},  # an aggregate, never a country
            {"countryiso3code": "XXX", "date": "2020", "value": 1.0},  # not in the comparator list
        ]
    )
    meta = RawCapture(
        f"wb_{code}_meta", "https://api.worldbank.org/v2", NOW, 200, {"content-type": "application/json"}, b"[]", "t"
    )
    out = adapter.parse([meta, cap(f"wb_{code}_obs_0", body)])
    assert [r.geo_code for r in out] == ["GBR", "GBR"]  # metadata captures are never parsed as rows
    observed, missing = out
    assert observed.value == 79.3 and observed.status == ObservationStatus.observed
    assert observed.extra == {"obs_status": "E", "decimal": 1, "wb_source_id": "X.Y"}
    assert observed.nation_code == "GBR" and observed.geo_name == "United Kingdom"
    assert missing.value is None and missing.status == ObservationStatus.missing
    assert missing.extra["obs_status"] is None
    assert adapter.last_parse_stats["null_values"] == 1


def test_world_bank_refuses_incomplete_pagination_and_ignores_garbage():
    adapter = WorldBankAdapter()
    code = next(iter(adapter.indicator_metadata())).source_indicator_code
    # only one page per chunk is ever fetched: a multi-page answer must not be read as complete
    with pytest.raises(RuntimeError, match="not fully fetched"):
        adapter.parse([cap(f"wb_{code}_obs_0", _wb([], page=1, pages=2))])
    # non-JSON or truncated bodies are skipped, never half-parsed
    assert adapter.parse([cap(f"wb_{code}_obs_0", "<html>")]) == []
    assert adapter.parse([cap(f"wb_{code}_obs_0", json.dumps([{"page": 1}]).encode())]) == []


def test_world_bank_geographies_are_countries_without_a_uk_nation():
    geos = {g["geo_code"]: g for g in WorldBankAdapter().geographies()}
    assert geos["GBR"]["geo_name"] == "United Kingdom" and geos["GBR"]["geo_type"] == "world_country"
    assert geos["GBR"]["nation_code"] is None  # never mixed with UK local series
    assert "WLD" not in geos


def test_world_bank_fetch_chunks_countries_and_pins_the_year_range():
    client = FakeClient({"indicator/": FakeResponse(json.dumps([{}, []]))})
    WorldBankAdapter().fetch(client)
    obs_calls = [(u, p) for u, p in client.calls if "/country/" in u]
    assert obs_calls, "observation requests expected"
    for url, params in obs_calls:
        assert params["format"] == "json" and params["date"] == "2000:2024" and params["per_page"] == 20000
        assert len(url.split("/country/")[1].split("/")[0].split(";")) <= 6
