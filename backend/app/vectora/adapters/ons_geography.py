"""ONS Open Geography Portal adapter - authoritative GSS code registers.

Verified live (2026-12-30) via ArcGIS REST on org ESMARspQHYMw9BZ9:
  * County and Unitary Authority (December 2026) Names and Codes in the UK
  * Local Authority Districts (December 2026) Names and Codes in the UK
  * Countries (December 2026) Names and Codes in the UK
  * Code History Database (June 2026) for the UK (ZIP: Equivalents.csv, Changes.csv)

These give 218 upper-tier areas (England 153, Scotland 32, Wales 22, NI 11), 361
districts and 7 countries keyed by GSS code. The Code History Database supplies
upper-tier codes *terminated* since April 2023 (e.g. E08000016 Barnsley and
E08000019 Sheffield, replaced 1 April 2025 by E08000038/E08000039 under the
Barnsley and Sheffield (Boundary Changes) Order 2024): those are kept as historical
geographies with valid_to and an official successor link so source series keyed on
old codes (OHID Fingertips still uses the 2023 structure) are never silently lost or
remapped. ONS geography products are OGL v3.
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from datetime import date, datetime
from typing import Any

from vectora.adapters.base import ClientLike, RawCapture, request_raw

csv.field_size_limit(10**9)

ADAPTER_VERSION = "ons-geo-1.1"
SERVICES = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services"
REGISTERS = {
    "ctyua": ("CTYUA_DEC_2026_UK_NC", "CTYUA26CD", "CTYUA26NM"),
    "lad": ("LAD_DEC_2026_UK_NC", "LAD26CD", "LAD26NM"),
    "countries": ("CTRY_DEC_2026_UK_NC", "CTRY26CD", "CTRY26NM"),
}
CODE_HISTORY_ITEM = "e0bc41722b1a4b76a6ecfff14f91cbb4"  # Code History Database (June 2026)
CODE_HISTORY_URL = f"https://www.arcgis.com/sharing/rest/content/items/{CODE_HISTORY_ITEM}/data"
UPPER_TIER_ENTITIES = ("E06", "E08", "E09", "E10", "S12", "W06", "N09")
HISTORICAL_FROM = date(2023, 4, 1)  # OHID Fingertips structure date (area type 502)
BOUNDARY_VINTAGE = "DEC_2026"
NATION_BY_PREFIX = {"E": "E92000001", "W": "W92000004", "S": "S92000003", "N": "N92000002", "K": "K02000001"}
NATIONS = [
    ("E92000001", "England", False),
    ("W92000004", "Wales", False),
    ("S92000003", "Scotland", False),
    ("N92000002", "Northern Ireland", False),
    ("K02000001", "United Kingdom", True),
]
QUERY = {
    "where": "1=1",
    "outFields": "*",
    "returnGeometry": "false",
    "resultRecordCount": 5000,
    "f": "json",
}


def parse_uk_date(value: str) -> date | None:
    value = value.strip()
    if not value:
        return None
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d/%m/%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    return None


def terminated_geographies(content: bytes) -> list[dict[str, Any]]:
    """Upper-tier codes terminated since HISTORICAL_FROM -> historical geography rows
    with valid_to and an official successor (Changes.csv, predecessor name identical)."""
    z = zipfile.ZipFile(io.BytesIO(content))
    latest: dict[str, dict[str, str]] = {}
    with z.open("Equivalents.csv") as f:
        for row in csv.DictReader(io.TextIOWrapper(f, encoding="cp1252", errors="replace")):
            if row["ENTITYCD"] not in UPPER_TIER_ENTITIES or row["STATUS"].strip().lower() != "terminated":
                continue
            term = parse_uk_date(row["TERM_DATE"])
            if term is None or term < HISTORICAL_FROM:
                continue
            cur = latest.get(row["GEOGCD"])
            if cur is None or (parse_uk_date(row["OPER_DATE"]) or date.min) > (
                parse_uk_date(cur["OPER_DATE"]) or date.min
            ):
                latest[row["GEOGCD"]] = row
    successors: dict[str, str] = {}
    if latest:
        with z.open("Changes.csv") as f:
            for row in csv.DictReader(io.TextIOWrapper(f, encoding="cp1252", errors="replace")):
                old = row["GEOGCD_P"].strip()
                if old in latest and row["GEOGNM_P"].strip() == row["GEOGNM"].strip() == latest[old]["GEOGNM"].strip():
                    successors[old] = row["GEOGCD"].strip()
    out: list[dict[str, Any]] = []
    for code, row in sorted(latest.items()):
        nation = NATION_BY_PREFIX.get(code[:1], "K02000001")
        out.append(
            {
                "geo_code": code,
                "geo_name": row["GEOGNM"].strip(),
                "geo_type": "upper_tier_la",
                "nation_code": nation,
                "parent_geo_code": nation,
                "boundary_vintage": "CODE_HISTORY_JUN_2026",
                "valid_from": parse_uk_date(row["OPER_DATE"]),
                "valid_to": parse_uk_date(row["TERM_DATE"]),
                "metadata": {
                    "register": "Code History Database (June 2026)",
                    "status": "terminated",
                    "succeeded_by": successors.get(code),
                    "note": "Historical code retained so source series keyed on it are preserved",
                },
            }
        )
    return out


class ONSGeographyAdapter:
    source_id = "ONS_GEOGRAPHY"
    code = "ONS_GEOGRAPHY"
    name = "ONS Open Geography Portal - Names and Codes registers and Code History Database"
    publisher = "Office for National Statistics"
    license_code = "OGL-UK-3.0"
    license_url = "https://www.ons.gov.uk/methodology/geography/licences"
    attribution_text = (
        "Source: Office for National Statistics, Open Geography Portal, Names and Codes "
        "registers (December 2026) and Code History Database (June 2026). Contains public "
        "sector information licensed under the Open Government Licence v3.0."
    )
    terms_url = "https://www.ons.gov.uk/methodology/geography/licences"
    homepage_url = "https://geoportal.statistics.gov.uk/"
    api_base_url = SERVICES
    adapter_version = ADAPTER_VERSION
    enabled = True
    notes = (
        "Geography spine only (no observations). Nation membership derives from the GSS code "
        "prefix and is confirmed by the Countries register. Terminated upper-tier codes since "
        "April 2023 are retained with valid_to and succeeded_by from the Code History Database."
    )

    def indicator_metadata(self, captures: list[RawCapture] | None = None) -> list[Any]:
        return []

    def fetch(self, client: ClientLike) -> list[RawCapture]:
        captures: list[RawCapture] = []
        for key in REGISTERS:
            service = REGISTERS[key][0]
            captures.append(
                request_raw(
                    client,
                    f"{SERVICES}/{service}/FeatureServer/0/query",
                    params=QUERY,
                    dataset_ref=f"ons_geography_{key}",
                    adapter_version=self.adapter_version,
                    expected_content_types=("application/json",),
                )
            )
        captures.append(
            request_raw(
                client,
                CODE_HISTORY_URL,
                dataset_ref="ons_geography_code_history",
                adapter_version=self.adapter_version,
                expected_content_types=("application/zip", "application/octet-stream", "binary/octet-stream"),
            )
        )
        return captures

    def geographies(self, captures: list[RawCapture] | None = None) -> list[dict[str, Any]]:
        if captures is None:
            return []
        out: list[dict[str, Any]] = []
        for code, name, is_uk in NATIONS:
            out.append(
                {
                    "geo_code": code,
                    "geo_name": name,
                    "geo_type": "nation",
                    "nation_code": code,
                    "parent_geo_code": "K02000001" if not is_uk else None,
                    "boundary_vintage": BOUNDARY_VINTAGE,
                    "valid_from": None,
                    "valid_to": None,
                    "metadata": {"is_uk_aggregate": is_uk},
                }
            )
        for cap in captures:
            key = cap.dataset_ref.rsplit("_", 1)[-1]
            if key not in REGISTERS or not cap.content:
                continue
            service, code_field, name_field = REGISTERS[key]
            for f in json.loads(cap.content.decode("utf-8")).get("features", []):
                a = f["attributes"]
                code, name = a[code_field], a[name_field]
                nation = NATION_BY_PREFIX.get(code[:1], "K02000001")
                parent: str | None
                if key == "ctyua":
                    geo_type, parent = "upper_tier_la", nation
                elif key == "lad":
                    geo_type = "district" if code.startswith("E07") else "upper_tier_la"
                    parent = nation if geo_type == "upper_tier_la" else None
                else:
                    geo_type, parent = "nation", ("K02000001" if code != "K02000001" else None)
                out.append(
                    {
                        "geo_code": code,
                        "geo_name": name,
                        "geo_type": geo_type,
                        "nation_code": nation,
                        "parent_geo_code": parent,
                        "boundary_vintage": BOUNDARY_VINTAGE,
                        "valid_from": None,
                        "valid_to": None,
                        "metadata": {"register": service, "register_name_field": name_field},
                    }
                )
        ch = next((c for c in captures if c.dataset_ref == "ons_geography_code_history" and c.content), None)
        if ch is not None:
            out += terminated_geographies(ch.content)
        return out

    def parse(self, captures: list[RawCapture]) -> list[Any]:
        return []
