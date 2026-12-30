"""NHS Scotland open data adapter (Public Health Scotland, CKAN platform).

Verified live (2026-12-30) against https://www.opendata.nhs.scot/api/3/action:
  * package_show?id=<package>   -> metadata + resource URLs (license: UK Open Government Licence)
  * resource download URLs (CSV)
Datasets (council-area level, 32 council areas, GSS codes S120000xx):
  * population-estimates                 Council Area (2019) Population Estimates 1981-2025
  * alcohol-related-hospital-statistics  ARHS by Council Area (EASR stays, financial years)
  * cancer-mortality                     Mortality by Council Area (EASR with 95% CIs, 2000-2024)

Comparability: Scottish definitions and standard populations differ from OHID's
English indicators. These series are stored as Scotland-only indicators; any
side-by-side display must carry the comparability warning and they are never pooled
into UK-wide ranks.
"""

from __future__ import annotations

import csv
import io
import json
import re
from typing import Any

from vectora.adapters.base import (
    CanonicalRecord,
    ClientLike,
    IndicatorMeta,
    Period,
    RawCapture,
    RetrievalStatus,
    request_raw,
)
from vectora.enums import ObservationStatus

ADAPTER_VERSION = "phs-scot-1.0"
CKAN = "https://www.opendata.nhs.scot/api/3/action/package_show"
NATION = "S92000003"
csv.field_size_limit(10**9)
PACKAGES = {
    "population": ("population-estimates", "Council Area (2019) Population Estimates"),
    "alcohol": ("alcohol-related-hospital-statistics-scotland", "ARHS by Council Area"),
    "cancer": ("cancer-mortality", "Mortality by Council Area"),
}
BAND_OF_AGE = {**dict.fromkeys(range(0, 18), "0-17"), **dict.fromkeys(range(18, 65), "18-64")}
AGE_GROUPS = ("All ages", "0-17", "18-64", "65+")

INDICATORS = {
    "resident-population": IndicatorMeta(
        source_code="PHS_SCOT",
        source_indicator_code="resident-population",
        name="Resident population estimate, council area (mid-year)",
        short_name="Mid-year population",
        unit="persons",
        value_type="Count",
        definition=(
            "NRS mid-year population estimates by council area (2019 boundaries), sex and single "
            "year of age; aggregated to 0-17, 18-64 and 65+ bands."
        ),
        denominator_note="None (a count).",
        estimate_type="Count",
        year_type="Calendar",
        typical_period_range_years=1,
        polarity=None,
        ci_method=None,
        domain="Demographic context",
        topic="Population",
        nation_scope=NATION,
        comparability_note=(
            "Conceptually aligned with ONS mid-year estimates (both official mid-year resident "
            "estimates); produced by National Records of Scotland for Scottish council areas."
        ),
        license_note="UK Open Government Licence v3.0 (NHS Scotland open data).",
        data_source_note="Public Health Scotland / National Records of Scotland",
        metadata={"package": "population-estimates", "derived_bands": True},
    ),
    "pct-population-aged-65-plus": IndicatorMeta(
        source_code="PHS_SCOT",
        source_indicator_code="pct-population-aged-65-plus",
        name="Percentage of resident population aged 65 and over, council area",
        short_name="% population aged 65+",
        unit="%",
        value_type="Proportion",
        definition="Population aged 65 and over divided by all-age population, x100.",
        denominator_note="Same-source, same-year, same-area all-age population.",
        estimate_type="Proportion",
        year_type="Calendar",
        typical_period_range_years=1,
        polarity=None,
        ci_method=None,
        domain="Demographic context",
        topic="Population age structure",
        nation_scope=NATION,
        comparability_note="Derived measure; same formula as the ONS-based English/Welsh indicator.",
        license_note="UK Open Government Licence v3.0 (NHS Scotland open data).",
        data_source_note="Public Health Scotland / National Records of Scotland",
        metadata={
            "package": "population-estimates",
            "derived": True,
            "formula": "100 * pop65plus / pop_all_ages",
        },
    ),
    "alcohol-related-hospital-stays-easr": IndicatorMeta(
        source_code="PHS_SCOT",
        source_indicator_code="alcohol-related-hospital-stays-easr",
        name=(
            "Alcohol-related hospital stays: European age-standardised rate per 100,000 "
            "(all alcohol conditions, combined acute and psychiatric)"
        ),
        short_name="Alcohol-related hospital stays (EASR)",
        unit="per 100,000",
        value_type="Directly standardised rate",
        definition=(
            "General acute and psychiatric hospital stays with a diagnosis of an alcohol-related "
            "condition (SMR01 + SMR04 combined), all alcohol conditions, European age-standardised "
            "rate per 100,000 population, by council area and financial year."
        ),
        denominator_note="European standard population; rates published by PHS.",
        estimate_type="Directly standardised rate",
        year_type="Financial",
        typical_period_range_years=1,
        polarity="RAG - Low is good",
        ci_method="No confidence intervals available",
        domain="Health improvement (Scotland)",
        topic="Alcohol",
        nation_scope=NATION,
        comparability_note=(
            "NOT directly comparable with OHID C21 'Admission episodes for alcohol-related conditions "
            "(narrow)': different ICD-10 definition (broad vs narrow), includes psychiatric stays "
            "and a different source system (SMR). Display side-by-side only with this warning."
        ),
        license_note="UK Open Government Licence v3.0 (NHS Scotland open data).",
        data_source_note="Public Health Scotland",
        metadata={
            "package": "alcohol-related-hospital-statistics-scotland",
            "smr_type": "Combined",
            "condition": "All alcohol conditions",
        },
    ),
    "cancer-mortality-easr-all-excl-nmsc": IndicatorMeta(
        source_code="PHS_SCOT",
        source_indicator_code="cancer-mortality-easr-all-excl-nmsc",
        name=(
            "Cancer mortality (all cancer types excluding non-melanoma skin cancer): "
            "European age-standardised rate per 100,000"
        ),
        short_name="Cancer mortality (EASR)",
        unit="per 100,000",
        value_type="Directly standardised rate",
        definition=(
            "Deaths from all cancer types excluding NMSC (C00-C97 excluding C44), by council area "
            "of residence, with 95% confidence limits."
        ),
        denominator_note="European standard population; rates published by PHS.",
        estimate_type="Directly standardised rate",
        year_type="Calendar",
        typical_period_range_years=1,
        polarity="RAG - Low is good",
        ci_method="Other method - see source",
        domain="Mortality (Scotland)",
        topic="Cancer",
        nation_scope=NATION,
        comparability_note=(
            "All ages; OHID E05a reports UNDER-75 cancer mortality in England. Different age range "
            "and standard population - not directly comparable."
        ),
        license_note="UK Open Government Licence v3.0 (NHS Scotland open data).",
        data_source_note="Public Health Scotland",
        metadata={"package": "cancer-mortality", "cancer_site": "C00-C97, excluding C44"},
    ),
}


def _num(v: str | int | float | None) -> float | None:
    v = str(v).strip() if v is not None else ""
    if v in ("", ":", ":", "-"):
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _qf_note(row: dict[str, str], fields: tuple[str, ...]) -> str | None:
    parts = [f"{f}={row[f].strip()}" for f in fields if row.get(f, "").strip()]
    return "; ".join(parts) or None


def _fy_period(label: str) -> Period:
    m = re.match(r"\s*(\d{4})/(\d{2})", label)
    if not m:
        raise ValueError(f"unparseable financial year {label!r}")
    start = int(m.group(1))
    return Period(start, start + 1, label.strip(), "financial", 1)


class PHSScotlandAdapter:
    source_id = "PHS_SCOT"
    code = "PHS_SCOT"
    name = "NHS Scotland Open Data - Public Health Scotland council-area datasets"
    publisher = "Public Health Scotland (NHS Scotland open data platform)"
    license_code = "OGL-UK-3.0"
    license_url = "https://www.opendata.nhs.scot/"
    attribution_text = (
        "Source: Public Health Scotland, NHS Scotland Open Data (council area datasets), accessed {date}. "
        "Licensed under the UK Open Government Licence v3.0. Modifications: none to values; age bands "
        "aggregated and 65+ share derived."
    )
    terms_url = "https://www.opendata.nhs.scot/"
    homepage_url = "https://www.opendata.nhs.scot/"
    api_base_url = CKAN
    adapter_version = ADAPTER_VERSION
    enabled = True
    notes = (
        "Council-area (32) data only. Resource URLs are resolved through the CKAN API at fetch time "
        "rather than hard-coded because PHS renames resource files on update."
    )

    def __init__(self) -> None:
        self.last_parse_stats: dict[str, Any] = {}

    def indicator_metadata(self, captures: list[RawCapture] | None = None) -> list[IndicatorMeta]:
        return list(INDICATORS.values())

    def geographies(self, captures: list[RawCapture] | None = None) -> list[dict[str, Any]]:
        return []

    def fetch(self, client: ClientLike) -> list[RawCapture]:
        caps: list[RawCapture] = []
        for key, (package, _) in PACKAGES.items():
            meta_cap = request_raw(
                client,
                CKAN,
                params={"id": package},
                dataset_ref=f"phs_{key}_package",
                adapter_version=self.adapter_version,
            )
            caps.append(meta_cap)
            if meta_cap.retrieval_status != RetrievalStatus.ok:
                continue
            try:
                result = json.loads(meta_cap.content.decode("utf-8")).get("result", {})
            except json.JSONDecodeError:
                continue
            want = PACKAGES[key][1]
            resource = next(
                (
                    r
                    for r in result.get("resources", [])
                    if (r.get("name") or "").strip() == want and (r.get("format") or "").upper() == "CSV"
                ),
                None,
            )
            if resource is None:
                caps.append(
                    RawCapture(
                        dataset_ref=f"phs_{key}_csv",
                        request_url=meta_cap.request_url,
                        retrieved_at=meta_cap.retrieved_at,
                        http_status=meta_cap.http_status,
                        response_headers=meta_cap.response_headers,
                        content=b"",
                        adapter_version=self.adapter_version,
                        retrieval_status=RetrievalStatus.failed,
                        error_message=f"resource {want!r} not found in package {package!r}",
                    )
                )
                continue
            caps.append(
                request_raw(
                    client,
                    resource["url"],
                    dataset_ref=f"phs_{key}_csv",
                    adapter_version=self.adapter_version,
                    expected_content_types=("text/csv", "application/octet-stream", "text/plain"),
                )
            )
        return caps

    def _cap(self, captures: list[RawCapture], ref: str) -> RawCapture | None:
        c = next((x for x in captures if x.dataset_ref == ref), None)
        return c if c is not None and c.retrieval_status == RetrievalStatus.ok else None

    def parse(self, captures: list[RawCapture]) -> list[CanonicalRecord]:
        records: list[CanonicalRecord] = []
        self.last_parse_stats = {}
        pop = self._cap(captures, "phs_population_csv")
        if pop is not None:
            records += self._parse_population(pop)
        alc = self._cap(captures, "phs_alcohol_csv")
        if alc is not None:
            records += self._parse_alcohol(alc)
        can = self._cap(captures, "phs_cancer_csv")
        if can is not None:
            records += self._parse_cancer(can)
        return records

    # ------------------------------------------------------------------ population
    def _parse_population(self, cap: RawCapture) -> list[CanonicalRecord]:
        acc: dict[tuple[str, str, str], dict[str, float]] = {}
        flags: dict[tuple[str, str, str], str | None] = {}
        rows = 0
        for row in csv.DictReader(io.StringIO(cap.content.decode("utf-8-sig"))):
            rows += 1
            code = row["CA"].strip()
            if code == NATION:
                continue  # Scotland total handled separately below (not needed at nation level here)
            sex = {"All": "All", "Male": "Male", "Female": "Female"}[row["Sex"].strip()]
            year = int(row["Year"])
            key = (code, str(year), sex)
            d = acc.setdefault(key, dict.fromkeys(AGE_GROUPS, 0.0))
            d["All ages"] += _num(row.get("AllAges")) or 0.0
            for col, val in row.items():
                if col.startswith("Age") and col != "AllAges":
                    age = 90 if col == "Age90plus" else int(col[3:])
                    d[BAND_OF_AGE.get(age, "65+")] += _num(val) or 0.0
            note = _qf_note(row, ("CAQF", "SexQF"))
            if note:
                flags[key] = note
        self.last_parse_stats["population"] = {"rows_total": rows, "keys": len(acc), "rows_kept": 0}
        out: list[CanonicalRecord] = []
        for (code, year_key, sex), bands in sorted(acc.items()):
            period = Period(int(year_key), int(year_key), year_key, "calendar", 1)
            note = flags.get((code, year_key, sex))
            for band in AGE_GROUPS:
                out.append(
                    CanonicalRecord(
                        source_code=self.source_id,
                        source_indicator_code="resident-population",
                        indicator_name=INDICATORS["resident-population"].name,
                        geo_code=code,
                        geo_name="",
                        nation_code=NATION,
                        period=period,
                        sex=sex,
                        age_group=band,
                        value=bands[band],
                        count=bands[band],
                        value_note=note,
                        extra={"sum_of_single_years": band != "All ages"},
                        dataset_ref="phs_population_csv",
                    )
                )
            if sex == "All" and bands["All ages"] > 0:
                out.append(
                    CanonicalRecord(
                        source_code=self.source_id,
                        source_indicator_code="pct-population-aged-65-plus",
                        indicator_name=INDICATORS["pct-population-aged-65-plus"].name,
                        geo_code=code,
                        geo_name="",
                        nation_code=NATION,
                        period=period,
                        sex="All",
                        age_group="65+",
                        value=100.0 * bands["65+"] / bands["All ages"],
                        denominator=bands["All ages"],
                        count=bands["65+"],
                        value_note=note,
                        extra={"derived": True, "formula": "100 * pop65plus / pop_all_ages"},
                        dataset_ref="phs_population_csv",
                    )
                )
        self.last_parse_stats["population"]["rows_kept"] = len(out)
        return out

    # --------------------------------------------------------------------- alcohol
    def _parse_alcohol(self, cap: RawCapture) -> list[CanonicalRecord]:
        out: list[CanonicalRecord] = []
        rows = kept = 0
        for row in csv.DictReader(io.StringIO(cap.content.decode("utf-8-sig"))):
            rows += 1
            if row["Condition"].strip() != "All alcohol conditions" or row["SMRType"].strip() != "Combined":
                continue
            code = row["CA"].strip()
            if code == NATION:
                continue
            value = _num(row.get("EASRStays"))
            period = _fy_period(row["FinancialYear"])
            kept += 1
            out.append(
                CanonicalRecord(
                    source_code=self.source_id,
                    source_indicator_code="alcohol-related-hospital-stays-easr",
                    indicator_name=INDICATORS["alcohol-related-hospital-stays-easr"].name,
                    geo_code=code,
                    geo_name="",
                    nation_code=NATION,
                    period=period,
                    sex="Persons",
                    age_group="All ages",
                    value=value,
                    count=_num(row.get("NumberOfStays")),
                    status=ObservationStatus.observed if value is not None else ObservationStatus.missing,
                    value_note=_qf_note(row, ("CAQF", "ICD10QF")),
                    extra={"easr_patients": _num(row.get("EASRPatients"))},
                    dataset_ref="phs_alcohol_csv",
                )
            )
        self.last_parse_stats["alcohol"] = {"rows_total": rows, "rows_kept": kept}
        return out

    # ---------------------------------------------------------------------- cancer
    def _parse_cancer(self, cap: RawCapture) -> list[CanonicalRecord]:
        out: list[CanonicalRecord] = []
        rows = kept = 0
        sex_map = {"All": "Persons", "Male": "Male", "Females": "Female"}
        for row in csv.DictReader(io.StringIO(cap.content.decode("utf-8-sig"))):
            rows += 1
            if row["CancerSite"].strip() != "All cancer types excl NMSC":
                continue
            code = row["CA"].strip()
            if code == NATION:
                continue
            year = int(row["Year"])
            value = _num(row.get("EASR"))
            lo, hi = (
                _num(row.get("EASRLower95pcConfidenceInterval")),
                _num(row.get("EASRUpper95pcConfidenceInterval")),
            )
            kept += 1
            out.append(
                CanonicalRecord(
                    source_code=self.source_id,
                    source_indicator_code="cancer-mortality-easr-all-excl-nmsc",
                    indicator_name=INDICATORS["cancer-mortality-easr-all-excl-nmsc"].name,
                    geo_code=code,
                    geo_name="",
                    nation_code=NATION,
                    period=Period(year, year, str(year), "calendar", 1),
                    sex=sex_map.get(row["Sex"].strip(), "Persons"),
                    age_group="All ages",
                    value=value,
                    lower_ci_95=lo,
                    upper_ci_95=hi,
                    count=_num(row.get("DeathsAllAges")),
                    status=ObservationStatus.observed if value is not None else ObservationStatus.missing,
                    ci_missing=lo is None or hi is None,
                    value_note=_qf_note(
                        row,
                        (
                            "SexQF",
                            "EASRLower95pcConfidenceIntervalQF",
                            "EASRUpper95pcConfidenceIntervalQF",
                        ),
                    ),
                    extra={
                        "crude_rate": _num(row.get("CrudeRate")),
                        "icd10": row.get("CancerSiteICD10Code"),
                    },
                    dataset_ref="phs_cancer_csv",
                )
            )
        self.last_parse_stats["cancer"] = {"rows_total": rows, "rows_kept": kept}
        return out
