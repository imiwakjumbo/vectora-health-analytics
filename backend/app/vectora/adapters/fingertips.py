"""OHID Fingertips (Public Health Outcomes Framework) adapter.

Verified live (2026-12-30) against https://fingertips.phe.org.uk/swagger/docs/v1:
  * GET /api/indicator_metadata/by_indicator_id?indicator_ids=...&include_definition=yes
  * GET /api/all_data/csv/by_indicator_id?indicator_ids=...&child_area_type_id=502
        &parent_area_code=E92000001
Geography: area type 502 "Counties & UAs (from Apr 2023)" = 153 upper-tier local
authorities plus England (E92000001), keyed by GSS code.

The CSV export supplies values, 95% and 99.8% limits, counts, denominators, value
notes (suppression, provisional data, proxies) and the period range. Missing is
never zero: a blank value with a suppression note is recorded as 'suppressed'.
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vectora.adapters.base import (
    CanonicalRecord,
    ClientLike,
    IndicatorMeta,
    Period,
    RawCapture,
    request_raw,
)
from vectora.enums import ObservationStatus, RetrievalStatus

ADAPTER_VERSION = "ft-1.0"
BASE_URL = "https://fingertips.phe.org.uk"
AREA_TYPE_ID = 502
PARENT_AREA_CODE = "E92000001"
NATION_ENGLAND = "E92000001"
PANEL_FILE = Path(__file__).resolve().parents[4] / "data" / "indicators" / "england_phof_panel.json"
csv.field_size_limit(10**9)

ATTRIBUTION = (
    "Contains public sector information licensed under the Open Government Licence v3.0. "
    "Source: Office for Health Improvement and Disparities, Public Health Outcomes Framework, "
    "Fingertips public health data API. Accessed {date}. Modifications: values parsed, "
    "periods normalised and status flags derived; no figures altered."
)

# Value-note -> (status when value is blank, flags). Order matters: first match wins.
_NOTE_RULES: list[tuple[re.Pattern[str], ObservationStatus | None, tuple[str, ...]]] = [
    (
        re.compile(r"cannot be calculated as number of cases is too small", re.I),
        ObservationStatus.suppressed,
        (),
    ),
    (re.compile(r"suppressed for disclosure control", re.I), ObservationStatus.suppressed, ()),
    (re.compile(r"missing due to small sample size", re.I), ObservationStatus.suppressed, ()),
    (re.compile(r"missing in source data", re.I), ObservationStatus.missing, ()),
    (re.compile(r"^not presented due to", re.I), ObservationStatus.not_published, ()),
    (
        re.compile(r"not published for data quality reasons", re.I),
        ObservationStatus.not_published,
        (),
    ),
    (re.compile(r"provisional", re.I), None, ("is_provisional",)),
    (re.compile(r"\bcombined\b", re.I), None, ("is_proxy",)),
    (re.compile(r"\bapplied to\b", re.I), None, ("is_proxy",)),
    (re.compile(r"^aggregated from", re.I), None, ("is_aggregated",)),
    (re.compile(r"interpret with caution|data quality issue", re.I), None, ("has_caution_note",)),
    (re.compile(r"confidence intervals could not be calculated", re.I), None, ("ci_missing",)),
    (re.compile(r"^value estimated", re.I), None, ("is_estimated",)),
]


def classify_note(note: str | None) -> tuple[ObservationStatus | None, dict[str, bool], bool]:
    """Return (status-if-blank, flags, mapped?). Unmapped notes are reported, never dropped."""
    text = (note or "").strip()
    flags = {
        "is_provisional": False,
        "is_proxy": False,
        "is_aggregated": False,
        "has_caution_note": False,
        "ci_missing": False,
        "is_estimated": False,
    }
    if not text:
        return ObservationStatus.missing, flags, True
    status: ObservationStatus | None = None
    mapped = False
    for pattern, stat, flag_names in _NOTE_RULES:
        if pattern.search(text):
            mapped = True
            if stat is not None and status is None:
                status = stat
            for f in flag_names:
                flags[f] = True
    return status, flags, mapped


def _num(value: str) -> float | None:
    v = value.strip()
    if v == "":
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _range_from_label(value: int | str | None) -> int | None:
    """Accept 3, '3' or '3y' -> 3."""
    if value is None:
        return None
    if isinstance(value, int):
        return value
    m = re.match(r"\s*(\d+)", value)
    return int(m.group(1)) if m else None


def parse_period(label: str, range_years: int | str | None, year_type: str) -> Period:
    """Parse Fingertips period labels.

    Calendar:  '2001' -> 2001..2001; '2001 - 03' -> 2001..2003.
    Financial: '2015/16' -> 2015..2016; '2019/20 - 21' -> 2019..2022.
    """
    label = label.strip()
    nums = re.findall(r"\d+", label)
    if not nums:
        raise ValueError(f"unparseable period label {label!r}")
    start = int(nums[0])
    financial = "/" in label or year_type.lower().startswith("financial")
    rng = _range_from_label(range_years) or (3 if "-" in label else 1)
    end = start + rng - 1 + (1 if financial else 0)
    return Period(
        start_year=start,
        end_year=end,
        label=label,
        year_type="financial"
        if financial
        else ("calendar" if year_type.lower().startswith("calendar") else year_type.lower()),
        range_years=rng,
    )


@dataclass
class ParseStats:
    rows_total: int = 0
    rows_kept: int = 0
    category_rows_skipped: int = 0
    by_status: dict[str, int] | None = None
    unmapped_notes: dict[str, int] | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "rows_total": self.rows_total,
            "rows_kept": self.rows_kept,
            "category_rows_skipped": self.category_rows_skipped,
            "by_status": self.by_status or {},
            "unmapped_notes": self.unmapped_notes or {},
        }


class FingertipsAdapter:
    source_id = "OHID_FINGERTIPS"
    code = "OHID_FINGERTIPS"
    name = "OHID Fingertips - Public Health Outcomes Framework"
    publisher = "Office for Health Improvement and Disparities (OHID)"
    license_code = "OGL-UK-3.0"
    license_url = "https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/"
    attribution_text = ATTRIBUTION
    terms_url = "https://fingertips.phe.org.uk/terms-and-conditions"
    homepage_url = "https://fingertips.phe.org.uk/profile/public-health-outcomes-framework"
    api_base_url = BASE_URL
    adapter_version = ADAPTER_VERSION
    enabled = True
    notes = (
        "Upper-tier local authorities (area type 502, boundaries from April 2023). "
        "Values with notes such as 'Value for Cornwall and Isles of Scilly combined' are "
        "combined-area proxies and are flagged, not treated as pure area values."
    )

    def __init__(self, panel_path: Path = PANEL_FILE) -> None:
        self._panel_path = panel_path
        self.last_parse_stats: dict[str, dict[str, Any]] = {}

    @property
    def panel(self) -> dict[str, Any]:
        return json.loads(self._panel_path.read_text(encoding="utf-8"))

    def panel_entries(self) -> list[dict[str, Any]]:
        return list(self.panel["indicators"])

    def indicator_ids(self) -> list[str]:
        return [e["source_indicator_code"] for e in self.panel_entries()]

    # ----------------------------------------------------------------- metadata
    def indicator_metadata(self, captures: list[RawCapture] | None = None) -> list[IndicatorMeta]:
        """Build indicator metadata from the panel definition plus the live metadata capture."""
        metas: list[IndicatorMeta] = []
        live: dict[str, Any] = {}
        cap = next((c for c in captures or [] if c.dataset_ref == "phof_panel_indicator_metadata"), None)
        if cap is not None and cap.retrieval_status == RetrievalStatus.ok:
            live = json.loads(cap.content.decode("utf-8-sig"))
        for entry in self.panel_entries():
            code = entry["source_indicator_code"]
            m = live.get(code, {})
            descriptive = m.get("Descriptive") or {}
            unit = m.get("Unit") or {}
            vtype = m.get("ValueType") or {}
            ci = m.get("ConfidenceIntervalMethod") or {}
            ytype = m.get("YearType") or {}
            metas.append(
                IndicatorMeta(
                    source_code=self.source_id,
                    source_indicator_code=code,
                    name=descriptive.get("Name") or code,
                    short_name=self._short_name(descriptive.get("Name") or code),
                    unit=unit.get("Label") if isinstance(unit, dict) else None,
                    value_type=vtype.get("Name") if isinstance(vtype, dict) else None,
                    definition=_strip_html(descriptive.get("Definition")),
                    denominator_note=_strip_html(descriptive.get("Denominator")) or None,
                    estimate_type=(vtype.get("Name") if isinstance(vtype, dict) else None),
                    year_type=ytype.get("Name") if isinstance(ytype, dict) else "Calendar",
                    typical_period_range_years=None,
                    polarity=None,
                    ci_method=ci.get("Name") if isinstance(ci, dict) else None,
                    domain=entry.get("domain"),
                    topic=entry.get("topic"),
                    nation_scope=NATION_ENGLAND,
                    comparability_note=entry.get("inclusion_note"),
                    license_note="Open Government Licence v3.0; Crown copyright.",
                    data_source_note=descriptive.get("DataSource"),
                    metadata={
                        "profile_id": self.panel["source"]["profile_id"],
                        "profile_name": self.panel["source"]["profile_name"],
                        "area_type_id": AREA_TYPE_ID,
                        "area_type_name": self.panel["source"]["area_type_name"],
                        "unit_id": unit.get("Id") if isinstance(unit, dict) else None,
                        "unit_value": unit.get("Value") if isinstance(unit, dict) else None,
                        "value_type_id": vtype.get("Id") if isinstance(vtype, dict) else None,
                        "ci_method_id": ci.get("Id") if isinstance(ci, dict) else None,
                        "year_type_id": ytype.get("Id") if isinstance(ytype, dict) else None,
                        "data_quality_note": (m.get("DataQualityNote") or {}).get("Text")
                        if isinstance(m.get("DataQualityNote"), dict)
                        else None,
                    },
                )
            )
        return metas

    @staticmethod
    def _short_name(name: str) -> str:
        # PHOF names carry a code prefix such as 'E10 - Suicide rate'.
        return re.sub(r"^[A-Z]\d{2}[a-z]? - ", "", name).strip()

    # -------------------------------------------------------------------- fetch
    def fetch(self, client: ClientLike) -> list[RawCapture]:
        captures: list[RawCapture] = []
        # 1) indicator metadata for the panel (single request)
        ids = ",".join(self.indicator_ids())
        captures.append(
            request_raw(
                client,
                f"{BASE_URL}/api/indicator_metadata/by_indicator_id",
                params={"indicator_ids": ids, "include_definition": "yes"},
                dataset_ref="phof_panel_indicator_metadata",
                adapter_version=self.adapter_version,
            )
        )
        # 2) one CSV export per indicator
        for code in self.indicator_ids():
            captures.append(
                request_raw(
                    client,
                    f"{BASE_URL}/api/all_data/csv/by_indicator_id",
                    params={
                        "indicator_ids": code,
                        "child_area_type_id": AREA_TYPE_ID,
                        "parent_area_code": PARENT_AREA_CODE,
                    },
                    dataset_ref=f"phof_{code}_at{AREA_TYPE_ID}",
                    adapter_version=self.adapter_version,
                    expected_content_types=("text/csv", "text/plain", "application/octet-stream"),
                )
            )
        return captures

    def geographies(self, captures: list[RawCapture] | None = None) -> list[dict[str, Any]]:
        return []

    # -------------------------------------------------------------------- parse
    def parse(self, captures: list[RawCapture]) -> list[CanonicalRecord]:
        meta_by_code = {m.source_indicator_code: m for m in self.indicator_metadata(captures)}
        stats_by_ref = {c.dataset_ref: ParseStats() for c in captures}
        records: list[CanonicalRecord] = []
        for cap in captures:
            if not cap.dataset_ref.startswith("phof_") or cap.retrieval_status != RetrievalStatus.ok:
                continue
            code = cap.dataset_ref.split("_")[1]
            meta = meta_by_code.get(code)
            if meta is None:
                continue
            year_type = meta.year_type or "Calendar"
            text = cap.content.decode("utf-8-sig", errors="replace")
            reader = csv.DictReader(io.StringIO(text))
            stats = stats_by_ref[cap.dataset_ref]
            for row in reader:
                stats.rows_total += 1
                if (row.get("Category Type") or "").strip():
                    stats.category_rows_skipped += 1
                    continue
                try:
                    period = parse_period(
                        row["Time period"],
                        _range_from_label(row.get("Time period range")),
                        year_type,
                    )
                except ValueError:
                    stats.unmapped_notes = stats.unmapped_notes or {}
                    stats.unmapped_notes[f"period:{row['Time period']}"] = (
                        stats.unmapped_notes.get(f"period:{row['Time period']}", 0) + 1
                    )
                    continue
                status, flags, mapped = classify_note(row.get("Value note"))
                value = _num(row.get("Value", ""))
                if value is not None:
                    # a value is an observation whatever the note says (notes may flag
                    # provisional data or proxies; a suppression note with a value is a
                    # source inconsistency that the note records rather than hides)
                    status = ObservationStatus.observed
                elif status is None:
                    status = ObservationStatus.missing
                records.append(
                    CanonicalRecord(
                        source_code=self.source_id,
                        source_indicator_code=code,
                        indicator_name=row.get("Indicator Name") or meta.name,
                        geo_code=(row.get("Area Code") or "").strip(),
                        geo_name=(row.get("Area Name") or "").strip(),
                        nation_code=NATION_ENGLAND,
                        period=period,
                        sex=(row.get("Sex") or "").strip() or "Persons",
                        age_group=(row.get("Age") or "").strip() or "All ages",
                        value=value,
                        lower_ci_95=_num(row.get("Lower CI 95.0 limit", "")),
                        upper_ci_95=_num(row.get("Upper CI 95.0 limit", "")),
                        lower_ci_998=_num(row.get("Lower CI 99.8 limit", "")),
                        upper_ci_998=_num(row.get("Upper CI 99.8 limit", "")),
                        count=_num(row.get("Count", "")),
                        denominator=_num(row.get("Denominator", "")),
                        status=status,
                        value_note=(row.get("Value note") or "").strip() or None,
                        is_provisional=flags["is_provisional"],
                        is_proxy=flags["is_proxy"],
                        is_aggregated=flags["is_aggregated"],
                        has_caution_note=flags["has_caution_note"],
                        ci_missing=flags["ci_missing"],
                        extra={
                            "compared_to_england": (row.get("Compared to England value or percentiles") or "").strip()
                            or None,
                            "compared_to_percentiles": (row.get("Compared to percentiles") or "").strip() or None,
                            "recent_trend": (row.get("Recent Trend") or "").strip() or None,
                            "is_estimated": flags["is_estimated"],
                            "note_mapped": mapped,
                            "time_period_sortable": (row.get("Time period Sortable") or "").strip() or None,
                            "area_type_source": (row.get("Area Type") or "").strip() or None,
                        },
                        dataset_ref=cap.dataset_ref,
                    )
                )
                stats.rows_kept += 1
                stats.by_status = stats.by_status or {}
                stats.by_status[status.value] = stats.by_status.get(status.value, 0) + 1
                if not mapped and (row.get("Value note") or "").strip():
                    stats.unmapped_notes = stats.unmapped_notes or {}
                    key = (row.get("Value note") or "").strip()
                    stats.unmapped_notes[key] = stats.unmapped_notes.get(key, 0) + 1
        self.last_parse_stats = {ref: s.as_dict() for ref, s in stats_by_ref.items()}
        return records


def _strip_html(text: str | None) -> str | None:
    if not text:
        return None
    t = re.sub(r"<[^>]+>", " ", text)
    t = t.replace("&nbsp;", " ").replace("&rsquo;", "'").replace("&lsquo;", "'").replace("&amp;", "&")
    t = re.sub(r"&#\d+;", "", t)
    return re.sub(r"\s+", " ", t).strip() or None
