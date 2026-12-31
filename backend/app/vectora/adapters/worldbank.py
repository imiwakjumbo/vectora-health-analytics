"""World Bank Indicators API v2 adapter - the four-indicator WDI benchmark panel of the indicator specification.

Verified live (2026-12-30) against https://api.worldbank.org/v2 (WDI, CC BY 4.0):
  * GET /v2/indicator/{code}?format=json           -> metadata
  * GET /v2/country/{a;b;c}/indicator/{code}?format=json&date=2000:2024&per_page=20000
These are NATIONAL measurements for the UK and a bounded comparator set. They are
stored with geo_type 'world_country' and are never mixed with UK local-authority
series; the API exposes them only through the international endpoints/views.
Aggregates (regions, income groups) are excluded by enumerating countries explicitly.
"""

from __future__ import annotations

import json
from typing import Any

from vectora.adapters.base import (
    CanonicalRecord,
    ClientLike,
    IndicatorMeta,
    Period,
    RawCapture,
    request_raw,
)
from vectora.enums import ObservationStatus

ADAPTER_VERSION = "wb-1.0"
BASE = "https://api.worldbank.org/v2"
START_YEAR, END_YEAR = 2000, 2024
CHUNK = 6  # countries per request; the API is slow for large multi-country queries

COUNTRIES = {
    "GBR": "United Kingdom",
    "USA": "United States",
    "DEU": "Germany",
    "FRA": "France",
    "ITA": "Italy",
    "CAN": "Canada",
    "JPN": "Japan",
    "ESP": "Spain",
    "NLD": "Netherlands",
    "SWE": "Sweden",
    "NOR": "Norway",
    "DNK": "Denmark",
    "FIN": "Finland",
    "IRL": "Ireland",
    "PRT": "Portugal",
    "BEL": "Belgium",
    "CHE": "Switzerland",
    "AUT": "Austria",
    "AUS": "Australia",
    "NZL": "New Zealand",
    "KOR": "Republic of Korea",
    "SGP": "Singapore",
}
ISO2_TO_ISO3 = {
    "GB": "GBR",
    "US": "USA",
    "DE": "DEU",
    "FR": "FRA",
    "IT": "ITA",
    "CA": "CAN",
    "JP": "JPN",
    "ES": "ESP",
    "NL": "NLD",
    "SE": "SWE",
    "NO": "NOR",
    "DK": "DNK",
    "FI": "FIN",
    "IE": "IRL",
    "PT": "PRT",
    "BE": "BEL",
    "CH": "CHE",
    "AT": "AUT",
    "AU": "AUS",
    "NZ": "NZL",
    "KR": "KOR",
    "SG": "SGP",
}


def _meta(code: str, **kw: Any) -> IndicatorMeta:
    common: dict[str, Any] = {
        "source_code": "WB_WDI",
        "source_indicator_code": code,
        "year_type": "Calendar",
        "typical_period_range_years": 1,
        "nation_scope": "GBR",
        "license_note": "CC BY 4.0 (World Bank WDI), subject to indicator-specific terms.",
        "data_source_note": "World Bank, World Development Indicators",
        "ci_method": "No confidence intervals available",
    }
    common.update(kw)
    return IndicatorMeta(**common)


INDICATORS = {
    "SP.DYN.LE00.IN": _meta(
        "SP.DYN.LE00.IN",
        name="Life expectancy at birth, total (years)",
        short_name="Life expectancy at birth",
        unit="years",
        value_type="Life expectancy",
        definition=(
            "Life expectancy at birth indicates the number of years a newborn infant would "
            "live if prevailing patterns of mortality at the time of its birth were to stay "
            "the same throughout its life."
        ),
        denominator_note="Period life table; population measure, not an individual prognosis.",
        estimate_type="Life expectancy",
        polarity="RAG - High is good",
        domain="Population health outcomes",
        topic="Life expectancy",
        comparability_note=(
            "National World Bank series; NOT comparable with OHID local-authority life "
            "expectancy series (different vintage and geography)."
        ),
    ),
    "SH.DYN.MORT": _meta(
        "SH.DYN.MORT",
        name="Mortality rate, under-5 (per 1,000 live births)",
        short_name="Under-5 mortality rate",
        unit="per 1,000 live births",
        value_type="Crude rate",
        definition=(
            "Probability per 1,000 that a newborn baby will die before reaching age five, "
            "if subject to age-specific mortality rates of the specified year."
        ),
        denominator_note="Live births; never total population.",
        estimate_type="Crude rate",
        polarity="RAG - Low is good",
        domain="Population health outcomes",
        topic="Child mortality",
        comparability_note=(
            "National series; not comparable with local-authority infant mortality (different age window)."
        ),
    ),
    "SH.XPD.CHEX.GD.ZS": _meta(
        "SH.XPD.CHEX.GD.ZS",
        name="Current health expenditure (% of GDP)",
        short_name="Health expenditure (% GDP)",
        unit="percent GDP",
        value_type="Proportion",
        definition=(
            "Level of current health expenditure expressed as a percentage of GDP. "
            "Estimates of current health expenditures include healthcare goods and "
            "services consumed during each year."
        ),
        denominator_note="Gross domestic product; excludes capital health expenditure.",
        estimate_type="Proportion",
        domain="Health financing context",
        topic="Health expenditure",
        comparability_note=("Financing share only; not a measure of capacity, quality or per-capita spending."),
    ),
    "SP.POP.TOTL": _meta(
        "SP.POP.TOTL",
        name="Population, total",
        short_name="Population, total",
        unit="persons",
        value_type="Count",
        definition=(
            "Total population is based on the de facto definition of population, which "
            "counts all residents regardless of legal status or citizenship. The values "
            "shown are midyear estimates."
        ),
        denominator_note="None (a count); not a denominator for under-5 mortality.",
        estimate_type="Count",
        domain="Demographic context",
        topic="Population",
        comparability_note="National series.",
    ),
}


class WorldBankAdapter:
    source_id = "WB_WDI"
    code = "WB_WDI"
    name = "World Bank Indicators API v2 - World Development Indicators"
    publisher = "The World Bank"
    license_code = "CC-BY-4.0"
    license_url = "https://www.worldbank.org/ext/en/legal/terms-conditions/datasets"
    attribution_text = (
        "The World Bank: World Development Indicators: {indicator}. Licensed under CC BY 4.0, "
        "subject to applicable indicator-specific terms. Accessed {date}. Changes: none to values; "
        "ISO codes and years normalised. World Bank data are national measurements and are not "
        "comparable with UK local-authority series."
    )
    terms_url = "https://data.worldbank.org/summary-terms-of-use"
    homepage_url = "https://data.worldbank.org/"
    api_base_url = BASE
    adapter_version = ADAPTER_VERSION
    enabled = True
    notes = "No implied World Bank endorsement; no World Bank logo used."

    def __init__(self) -> None:
        self.last_parse_stats: dict[str, Any] = {}
        self.last_metadata: dict[str, dict[str, Any]] = {}

    def indicator_metadata(self, captures: list[RawCapture] | None = None) -> list[IndicatorMeta]:
        return list(INDICATORS.values())

    def geographies(self, captures: list[RawCapture] | None = None) -> list[dict[str, Any]]:
        return [
            {
                "geo_code": iso3,
                "geo_name": name,
                "geo_type": "world_country",
                "nation_code": None,
                "parent_geo_code": None,
                "boundary_vintage": "ISO3166-1-alpha3",
                "valid_from": None,
                "valid_to": None,
                "metadata": {"international": True},
            }
            for iso3, name in COUNTRIES.items()
        ]

    def fetch(self, client: ClientLike) -> list[RawCapture]:
        caps: list[RawCapture] = []
        iso2 = list(ISO2_TO_ISO3)
        chunks = [iso2[i : i + CHUNK] for i in range(0, len(iso2), CHUNK)]
        for code in INDICATORS:
            caps.append(
                request_raw(
                    client,
                    f"{BASE}/indicator/{code}",
                    params={"format": "json"},
                    dataset_ref=f"wb_{code}_meta",
                    adapter_version=self.adapter_version,
                )
            )
            for i, chunk in enumerate(chunks):
                caps.append(
                    request_raw(
                        client,
                        f"{BASE}/country/{';'.join(chunk)}/indicator/{code}",
                        params={
                            "format": "json",
                            "date": f"{START_YEAR}:{END_YEAR}",
                            "per_page": 20000,
                        },
                        dataset_ref=f"wb_{code}_obs_{i}",
                        adapter_version=self.adapter_version,
                    )
                )
        return caps

    def parse(self, captures: list[RawCapture]) -> list[CanonicalRecord]:
        records: list[CanonicalRecord] = []
        pages_total = 0
        nulls = 0
        for cap in captures:
            if "_obs_" not in cap.dataset_ref:
                continue
            code = cap.dataset_ref[3:].split("_obs_")[0]
            meta = INDICATORS[code]
            try:
                envelope = json.loads(cap.content.decode("utf-8"))
            except json.JSONDecodeError:
                continue
            if not isinstance(envelope, list) or len(envelope) < 2:
                continue
            page_meta, rows = envelope[0], envelope[1]
            pages_total += int(page_meta.get("pages") or 1)
            # exactly one page per chunk is ever fetched: a multi-page answer would be silently incomplete
            if int(page_meta.get("pages") or 1) > 1:
                raise RuntimeError(f"World Bank pagination not fully fetched for {code}: {page_meta}")
            for r in rows or []:
                iso3 = r.get("countryiso3code")
                if iso3 not in COUNTRIES:
                    continue  # aggregate or unexpected entity
                year = int(r["date"])
                value = r.get("value")
                if value is None:
                    nulls += 1
                records.append(
                    CanonicalRecord(
                        source_code=self.source_id,
                        source_indicator_code=code,
                        indicator_name=meta.name,
                        geo_code=iso3,
                        geo_name=COUNTRIES[iso3],
                        nation_code=iso3,
                        period=Period(year, year, str(year), "calendar", 1),
                        sex="Persons",
                        age_group="All ages",
                        value=float(value) if value is not None else None,
                        status=ObservationStatus.observed if value is not None else ObservationStatus.missing,
                        extra={
                            "obs_status": r.get("obs_status") or None,
                            "decimal": r.get("decimal"),
                            "wb_source_id": r.get("indicator", {}).get("id"),
                        },
                        dataset_ref=cap.dataset_ref,
                    )
                )
        self.last_parse_stats = {
            "rows": len(records),
            "null_values": nulls,
            "pages_total": pages_total,
        }
        return records
