"""StatsWales adapter (Welsh Government) - population estimates by local authority.

Verified live (2026-12-30) against https://api.stats.gov.wales/v1 (new public API;
Swagger at /v1/docs/swagger.json):
  * GET /v1/{dataset_id}            -> dataset metadata (revisions, publisher, dimensions)
  * GET /v1/{dataset_id}/download/csv -> full CSV
Dataset 82d9faea-... "Population estimates by local authority, year, sex and age"
(mid-1991 to mid-2025). The CSV keys areas by *name*; codes are resolved through the
authoritative ONS register (exact name match on the 22 Welsh unitary authorities, W06)
so free-text names never become integration keys.

Coverage note: the new StatsWales API currently lists no life-expectancy or mortality
dataset; this population series is the only verified programmatic Welsh integration.
"""

from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path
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

ADAPTER_VERSION = "statswales-1.0"
BASE = "https://api.stats.gov.wales/v1"
DATASET_ID = "82d9faea-b515-41cd-aedb-8f4594f66ce5"
NATION = "W92000004"
AGE_GROUPS = ("All ages", "0-17", "18-64", "65+")
csv.field_size_limit(10**9)
COMPARATORS = {"England", "Scotland", "Northern Ireland", "Great Britain", "United Kingdom"}

INDICATORS = {
    "resident-population": IndicatorMeta(
        source_code="STATSWALES",
        source_indicator_code="resident-population",
        name="Resident population estimate, local authority (mid-year)",
        short_name="Mid-year population",
        unit="persons",
        value_type="Count",
        definition=(
            "Welsh Government mid-year population estimates by local authority, year, sex and age; "
            "aggregated to 0-17, 18-64 and 65+ bands."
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
            "Conceptually aligned with ONS mid-year estimates for England and Wales; produced by "
            "the Welsh Government (StatsWales)."
        ),
        license_note="Open Government Licence v3.0 (Welsh Government copyright statement).",
        data_source_note="Welsh Government - StatsWales",
        metadata={"dataset_id": DATASET_ID, "derived_bands": True},
    ),
    "pct-population-aged-65-plus": IndicatorMeta(
        source_code="STATSWALES",
        source_indicator_code="pct-population-aged-65-plus",
        name="Percentage of resident population aged 65 and over, local authority",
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
        comparability_note="Derived measure; same formula as the ONS-based English indicator.",
        license_note="Open Government Licence v3.0 (Welsh Government copyright statement).",
        data_source_note="Welsh Government - StatsWales",
        metadata={
            "dataset_id": DATASET_ID,
            "derived": True,
            "formula": "100 * pop65plus / pop_all_ages",
        },
    ),
}


def _num(v: str) -> float | None:
    v = (v or "").strip()
    try:
        return float(v) if v else None
    except ValueError:
        return None


class StatsWalesAdapter:
    source_id = "STATSWALES"
    code = "STATSWALES"
    name = "StatsWales (Welsh Government) - Population estimates by local authority"
    publisher = "Welsh Government"
    license_code = "OGL-UK-3.0"
    license_url = "https://www.gov.wales/copyright-statement"
    attribution_text = (
        "Source: Welsh Government, StatsWales - Population estimates by local authority, year, sex "
        "and age (accessed {date}). Contains information licensed under the Open Government Licence v3.0. "
        "Modifications: age bands aggregated; 65+ share derived; area names resolved to GSS codes."
    )
    terms_url = "https://www.gov.wales/copyright-statement"
    homepage_url = "https://stats.gov.wales/en-GB"
    api_base_url = BASE
    adapter_version = ADAPTER_VERSION
    enabled = True
    notes = (
        "Source CSV keys areas by English name; codes come from the ONS Names and Codes register "
        "(exact match, 22/22). Only Welsh local authorities and Wales are retained."
    )

    def __init__(self, name_to_code: dict[str, str] | None = None) -> None:
        self.name_to_code = dict(name_to_code or {})
        self.last_parse_stats: dict[str, Any] = {}

    def indicator_metadata(self, captures: list[RawCapture] | None = None) -> list[IndicatorMeta]:
        return list(INDICATORS.values())

    def geographies(self, captures: list[RawCapture] | None = None) -> list[dict[str, Any]]:
        return []

    def fetch(self, client: ClientLike) -> list[RawCapture]:
        caps = [
            request_raw(
                client,
                f"{BASE}/{DATASET_ID}",
                dataset_ref="statswales_dataset",
                adapter_version=self.adapter_version,
            )
        ]
        caps.append(
            request_raw(
                client,
                f"{BASE}/{DATASET_ID}/download/csv",
                dataset_ref="statswales_population_csv",
                adapter_version=self.adapter_version,
                expected_content_types=("text/csv", "application/octet-stream", "text/plain"),
            )
        )
        return caps

    def parse(self, captures: list[RawCapture]) -> list[CanonicalRecord]:
        cap = next(
            (
                c
                for c in captures
                if c.dataset_ref == "statswales_population_csv" and c.retrieval_status == RetrievalStatus.ok
            ),
            None,
        )
        if cap is None:
            return []
        acc: dict[tuple[str, str, str], dict[str, float]] = {}
        unmatched: dict[str, int] = {}
        comparators: dict[str, int] = {}
        rows = 0
        for row in csv.DictReader(io.StringIO(cap.content.decode("utf-8-sig"))):
            rows += 1
            area = row["Area"].strip()
            code = NATION if area == "Wales" else self.name_to_code.get(area.strip().lower())
            if code is None:
                # the dataset also publishes non-Welsh comparators (UK nations, English regions)
                bucket = comparators if (area in COMPARATORS or area.startswith("England- ")) else unmatched
                bucket[area] = bucket.get(area, 0) + 1
                continue
            m = re.search(r"(\d{4})", row["Year"])
            if not m:
                continue
            year = int(m.group(1))
            sex = {"Persons": "All", "Male": "Male", "Female": "Female"}[row["Sex"].strip()]
            age = row["Age"].strip()
            key = (code, str(year), sex)
            d = acc.setdefault(key, dict.fromkeys(AGE_GROUPS, 0.0))
            if age == "All Ages":
                d["All ages"] += _num(row["Data values"]) or 0.0
                continue
            if age == "Age 90 and over":
                d["65+"] += _num(row["Data values"]) or 0.0
                continue
            m_age = re.fullmatch(r"Age (\d+)", age)
            if not m_age:
                continue  # published band rows (e.g. 'Age 65 and over') are not summed to avoid double counting
            a = int(m_age.group(1))
            d["0-17" if a < 18 else "18-64" if a < 65 else "65+"] += _num(row["Data values"]) or 0.0
        self.last_parse_stats = {
            "rows_total": rows,
            "keys": len(acc),
            "unmatched_areas": unmatched,
            "excluded_comparators": sum(comparators.values()),
            "mapped_areas": len({k[0] for k in acc}),
        }
        out: list[CanonicalRecord] = []
        for (code, year_key, sex), bands in sorted(acc.items()):
            period = Period(int(year_key), int(year_key), year_key, "calendar", 1)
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
                        status=ObservationStatus.observed,
                        extra={"sum_of_single_years": band != "All ages"},
                        dataset_ref="statswales_population_csv",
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
                        status=ObservationStatus.observed,
                        extra={"derived": True, "formula": "100 * pop65plus / pop_all_ages"},
                        dataset_ref="statswales_population_csv",
                    )
                )
        self.last_parse_stats["rows_kept"] = len(out)
        return out


def load_welsh_name_map(path: Path) -> dict[str, str]:
    return json.loads(path.read_text(encoding="utf-8"))
