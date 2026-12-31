"""ONS API adapter - mid-year population estimates by local authority.

Verified live (2026-12-30) against https://api.beta.ons.gov.uk/v1 (open, no key;
Open Government Licence v3.0):
  * GET /v1/datasets/mid-year-pop-est                    -> dataset metadata
  * GET /v1/datasets/mid-year-pop-est/editions           -> editions
  * GET {links.latest_version.href}                      -> version metadata (dimensions, downloads)
  * GET {downloads.csv.href}                             -> full CSV (v4 columns)
Edition mid-2022-england-wales version 3 covers 2011-2023 for England and Wales
(nations, regions, counties/unitaries, districts, MSOAs) by single year of age and sex.
Scotland and Northern Ireland are *not* in this edition (their estimates are produced
by NRS and NISRA) - recorded as a coverage limitation, never imputed.

Methodological rule (specification): population is used only as demographic context
(counts, age structure). It is never substituted for a source indicator's own
denominator (e.g. live births, standard population).
"""

from __future__ import annotations

import csv
import io
import json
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

ADAPTER_VERSION = "ons-mye-1.0"
BASE = "https://api.beta.ons.gov.uk/v1"
DATASET_ID = "mid-year-pop-est"
UPPER_TIER_PREFIXES = ("E06", "E08", "E09", "E10", "W06")
NATION_CODES = {"E92": "E92000001", "W92": "W92000004"}
NATION_BY_PREFIX = {"E": "E92000001", "W": "W92000004"}
AGE_GROUPS = ("All ages", "0-17", "18-64", "65+")
BAND_OF_AGE = {**{str(a): "0-17" for a in range(0, 18)}, **{str(a): "18-64" for a in range(18, 65)}}

csv.field_size_limit(10**9)

INDICATORS = {
    "resident-population": IndicatorMeta(
        source_code="ONS_MYE",
        source_indicator_code="resident-population",
        name="Resident population (mid-year estimate)",
        short_name="Mid-year population",
        unit="persons",
        value_type="Count",
        definition=(
            "Estimates of the usual resident population as at 30 June of the reference year, "
            "by administrative area, single year of age and sex. Aggregated from single years of age "
            "into 0-17, 18-64 and 65+ bands; the 'All ages' band equals the published total."
        ),
        denominator_note="None (a count).",
        estimate_type="Count",
        year_type="Calendar",
        typical_period_range_years=1,
        polarity=None,
        ci_method=None,
        domain="Demographic context",
        topic="Population",
        nation_scope="E92000001",
        comparability_note=(
            "ONS mid-year estimates cover England and Wales only in this API edition; Scottish and "
            "Northern Irish estimates come from their own statistical agencies and are held separately."
        ),
        license_note="Open Government Licence v3.0; Crown copyright.",
        data_source_note="Office for National Statistics",
        metadata={
            "dataset_id": DATASET_ID,
            "derived_bands": True,
            "formula": "sum of single-year-of-age counts within band; total = published all-ages value",
        },
    ),
    "pct-population-aged-65-plus": IndicatorMeta(
        source_code="ONS_MYE",
        source_indicator_code="pct-population-aged-65-plus",
        name="Percentage of resident population aged 65 and over (mid-year estimate)",
        short_name="% population aged 65+",
        unit="%",
        value_type="Proportion",
        definition="Population aged 65 and over divided by all-age resident population, x100.",
        denominator_note="Same-source, same-year, same-area all-age resident population.",
        estimate_type="Proportion",
        year_type="Calendar",
        typical_period_range_years=1,
        polarity=None,
        ci_method=None,
        domain="Demographic context",
        topic="Population age structure",
        nation_scope="E92000001",
        comparability_note="Derived measure; formula fixed (65+ / total x100).",
        license_note="Open Government Licence v3.0; Crown copyright.",
        data_source_note="Office for National Statistics",
        metadata={
            "dataset_id": DATASET_ID,
            "derived": True,
            "formula": "100 * pop65plus / pop_all_ages",
        },
    ),
}


class ONSPopulationAdapter:
    source_id = "ONS_MYE"
    code = "ONS_MYE"
    name = "ONS API - Population Estimates for UK, England and Wales, Scotland and Northern Ireland"
    publisher = "Office for National Statistics"
    license_code = "OGL-UK-3.0"
    license_url = "https://www.ons.gov.uk/methodology/geography/licences"
    attribution_text = (
        "Source: Office for National Statistics, Population Estimates for UK, England and Wales, "
        "Scotland and Northern Ireland (API edition mid-2022-england-wales, accessed {date}). "
        "Contains public sector information licensed under the Open Government Licence v3.0. "
        "Modifications: single-year ages aggregated into age bands; 65+ share derived."
    )
    terms_url = "https://developer.ons.gov.uk"
    homepage_url = "https://www.ons.gov.uk/peoplepopulationandcommunity/populationandmigration/populationestimates"
    api_base_url = BASE
    adapter_version = ADAPTER_VERSION
    enabled = True
    notes = (
        "API is in beta; edition mid-2022-england-wales v3 supplies 2011-2023 despite its name. "
        "Scotland/NI absent from this edition."
    )

    def indicator_metadata(self, captures: list[RawCapture] | None = None) -> list[IndicatorMeta]:
        return list(INDICATORS.values())

    def fetch(self, client: ClientLike) -> list[RawCapture]:
        caps: list[RawCapture] = []
        meta_cap = request_raw(
            client,
            f"{BASE}/datasets/{DATASET_ID}",
            dataset_ref="ons_mye_dataset",
            adapter_version=self.adapter_version,
        )
        caps.append(meta_cap)
        if meta_cap.retrieval_status != RetrievalStatus.ok:
            return caps
        links = json.loads(meta_cap.content).get("links", {})
        latest = (links.get("latest_version") or {}).get("href")
        if not latest:
            return caps
        ver_cap = request_raw(client, latest, dataset_ref="ons_mye_version", adapter_version=self.adapter_version)
        caps.append(ver_cap)
        if ver_cap.retrieval_status != RetrievalStatus.ok:
            return caps
        csv_href = (((json.loads(ver_cap.content).get("downloads") or {}).get("csv")) or {}).get("href")
        if not csv_href:
            return caps
        caps.append(
            request_raw(
                client,
                csv_href,
                dataset_ref="ons_mye_csv",
                adapter_version=self.adapter_version,
                expected_content_types=(
                    "text/csv",
                    "application/octet-stream",
                    "binary/octet-stream",
                    "text/plain",
                ),
            )
        )
        return caps

    def geographies(self, captures: list[RawCapture] | None = None) -> list[dict[str, Any]]:
        return []

    def parse(self, captures: list[RawCapture]) -> list[CanonicalRecord]:
        cap = next(
            (c for c in captures if c.dataset_ref == "ons_mye_csv" and c.retrieval_status == RetrievalStatus.ok),
            None,
        )
        if cap is None:
            return []
        self.last_parse_stats = {"rows_total": 0, "rows_kept": 0, "geos": 0}
        # (geo, year, sex) -> {band: count}
        acc: dict[tuple[str, str, str], dict[str, float]] = {}
        names: dict[str, str] = {}
        for row in csv.DictReader(io.StringIO(cap.content.decode("utf-8-sig"))):
            self.last_parse_stats["rows_total"] += 1
            code = row["administrative-geography"]
            if code[:3] not in UPPER_TIER_PREFIXES and code[:3] not in NATION_CODES:
                continue
            year = int(row["Time"])
            sex = {"all": "All", "male": "Male", "female": "Female"}[row["sex"]]
            band = (
                "All ages"
                if row["single-year-of-age"] in ("total", "all")
                else BAND_OF_AGE.get(row["single-year-of-age"], "65+")
            )
            key = (code, str(year), sex)
            d = acc.setdefault(key, dict.fromkeys(AGE_GROUPS, 0.0))
            d[band] += float(row["v4_0"])
            names.setdefault(code, row["Geography"])
        self.last_parse_stats["geos"] = len({k[0] for k in acc})
        records: list[CanonicalRecord] = []
        for (code, year_key, sex), bands in sorted(acc.items()):
            nation = NATION_BY_PREFIX.get(code[:1], "E92000001")
            period = Period(int(year_key), int(year_key), year_key, "calendar", 1)
            geo_name = names.get(code, code)
            for band in AGE_GROUPS:
                records.append(
                    CanonicalRecord(
                        source_code=self.source_id,
                        source_indicator_code="resident-population",
                        indicator_name=INDICATORS["resident-population"].name,
                        geo_code=code,
                        geo_name=geo_name,
                        nation_code=nation,
                        period=period,
                        sex=sex,
                        age_group=band,
                        value=bands[band],
                        count=bands[band],
                        extra={
                            "sum_of_single_years": band != "All ages",
                            "band_sum_matches_total": abs(
                                bands["0-17"] + bands["18-64"] + bands["65+"] - bands["All ages"]
                            )
                            < 0.5,
                        },
                        dataset_ref="ons_mye_csv",
                    )
                )
            if sex == "All" and bands["All ages"] > 0:
                records.append(
                    CanonicalRecord(
                        source_code=self.source_id,
                        source_indicator_code="pct-population-aged-65-plus",
                        indicator_name=INDICATORS["pct-population-aged-65-plus"].name,
                        geo_code=code,
                        geo_name=geo_name,
                        nation_code=nation,
                        period=period,
                        sex="All",
                        age_group="65+",
                        value=100.0 * bands["65+"] / bands["All ages"],
                        denominator=bands["All ages"],
                        count=bands["65+"],
                        extra={"derived": True, "formula": "100 * pop65plus / pop_all_ages"},
                        dataset_ref="ons_mye_csv",
                    )
                )
        self.last_parse_stats["rows_kept"] = len(records)
        return records

    last_parse_stats: dict[str, Any]

    def __init__(self) -> None:
        self.last_parse_stats = {}
