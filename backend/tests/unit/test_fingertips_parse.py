"""Fingertips adapter parsing tests on a SYNTHETIC CSV that mirrors the verified
export columns (fixture is hand-written; no real observations are used). Rows are
built by column name so that a mis-counted comma cannot silently shift a fixture."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime

from vectora.adapters.base import RawCapture, RetrievalStatus
from vectora.adapters.fingertips import FingertipsAdapter, classify_note, parse_period
from vectora.enums import ObservationStatus

COLUMNS = [
    "Indicator ID",
    "Indicator Name",
    "Parent Code",
    "Parent Name",
    "Area Code",
    "Area Name",
    "Area Type",
    "Sex",
    "Age",
    "Category Type",
    "Category",
    "Time period",
    "Value",
    "Lower CI 95.0 limit",
    "Upper CI 95.0 limit",
    "Lower CI 99.8 limit",
    "Upper CI 99.8 limit",
    "Count",
    "Denominator",
    "Value note",
    "Recent Trend",
    "Compared to England value or percentiles",
    "Compared to percentiles",
    "Time period Sortable",
    "New data",
    "Compared to goal",
    "Time period range",
]
UA = "Counties & UAs (from Apr 2023)"
LE = {
    "Indicator ID": "90366",
    "Indicator Name": "Life expectancy at birth",
    "Parent Name": "England",
    "Sex": "Female",
    "Age": "All ages",
}
A = {"Area Code": "E06000001", "Area Name": "Synthetic Unit A", "Area Type": UA}
B = {"Area Code": "E06000002", "Area Name": "Synthetic Unit B", "Area Type": UA}
NC = {
    "Compared to England value or percentiles": "Not compared",
    "Compared to percentiles": "Not compared",
    "Time period range": "3y",
}
ENG = {
    "Area Code": "E92000001",
    "Area Name": "England",
    "Area Type": "England",
    "Time period": "2023 - 25",
    "Value": "83.1",
    "Lower CI 95.0 limit": "82.9",
    "Upper CI 95.0 limit": "83.3",
    "Value note": "Value based on provisional population data",
    "Recent Trend": "No significant change",
    "Compared to England value or percentiles": "Similar",
    "Compared to percentiles": "Not compared",
    "Time period Sortable": "20230000",
    "Time period range": "3y",
}
A_2325 = {
    **A,
    **NC,
    "Time period": "2023 - 25",
    "Value": "81.2",
    "Lower CI 95.0 limit": "80.4",
    "Upper CI 95.0 limit": "82.0",
    "Compared to England value or percentiles": "Better",
    "Time period Sortable": "20230000",
}
A_0103 = {
    **A,
    **NC,
    "Time period": "2001 - 03",
    "Value": "79.0",
    "Lower CI 95.0 limit": "78.1",
    "Upper CI 95.0 limit": "79.9",
    "Time period Sortable": "20010000",
}
B_SUPPRESSED = {
    **B,
    **NC,
    "Time period": "2001 - 03",
    "Value note": "Value cannot be calculated as number of cases is too small",
    "Time period Sortable": "20010000",
}
B_DECILE = {
    **B,
    **NC,
    "Category Type": "Within-area deciles (SYNTHETIC)",
    "Category": "Most deprived",
    "Time period": "2001 - 03",
    "Value": "70.0",
    "Lower CI 95.0 limit": "69.0",
    "Upper CI 95.0 limit": "71.0",
    "Time period Sortable": "20010000",
}
IMR = {
    **A,
    **NC,
    "Indicator ID": "92196",
    "Indicator Name": "Infant mortality rate",
    "Sex": "Persons",
    "Age": "<1 yr",
    "Time period": "2022 - 24",
    "Value": "3.2",
    "Lower CI 95.0 limit": "2.9",
    "Upper CI 95.0 limit": "3.5",
    "Count": "12",
    "Denominator": "3750",
    "Value note": "Value for X and Y combined",
    "Time period Sortable": "20220000",
}
ALC = {
    **A,
    **NC,
    "Indicator ID": "93764",
    "Indicator Name": "Alcohol",
    "Sex": "Persons",
    "Time period": "2023/24",
    "Value": "150.0",
    "Lower CI 95.0 limit": "145.0",
    "Upper CI 95.0 limit": "155.0",
    "Time period Sortable": "20230000",
    "Time period range": "1y",
}
ALC_WITHHELD = {
    **ALC,
    "Value": "",
    "Lower CI 95.0 limit": "",
    "Upper CI 95.0 limit": "",
    "Value note": "Not presented due to SYNTHETIC coding issue",
}
ALC_CAUTION = {
    **ALC,
    "Time period": "2022/23",
    "Value note": "Interpret with caution: SYNTHETIC data quality issue",
    "Compared to England value or percentiles": "Better",
}
META = (
    b'{"90366": {"Descriptive": {"Name": "A01b - Life expectancy at birth", '
    b'"Definition": "<div>Synthetic definition &amp; text</div>", '
    b'"DataSource": "Office for National Statistics"}, '
    b'"Unit": {"Id": 11, "Value": 1.0, "Label": "Years"}, "ValueType": {"Id": 11, "Name": "Life expectancy"}, '
    b'"YearType": {"Id": 1, "Name": "Calendar"}, '
    b'"ConfidenceIntervalMethod": {"Id": 97, "Name": "Other method - see below"}}}'
)


def _row(*parts: dict) -> dict:
    row = dict.fromkeys(COLUMNS, "")
    for part in parts:
        row.update(part)
    return row


def _csv(*rows: dict) -> bytes:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n", extrasaction="raise")
    w.writeheader()
    for r in rows:
        w.writerow(r)
    return buf.getvalue().encode("utf-8-sig")


def _captures() -> list[RawCapture]:
    now = datetime.now(UTC)
    ok = {"content-type": "text/csv"}
    life_expectancy = _csv(*[_row(LE, part) for part in (ENG, A_2325, A_0103, B_SUPPRESSED, B_DECILE)])
    return [
        RawCapture(
            "phof_panel_indicator_metadata",
            "https://example.invalid/meta",
            now,
            200,
            {"content-type": "application/json"},
            META,
            "ft-test",
        ),
        RawCapture(
            "phof_90366_at502",
            "https://example.invalid/90366",
            now,
            200,
            ok,
            life_expectancy,
            "ft-test",
        ),
        RawCapture("phof_92196_at502", "https://example.invalid/92196", now, 200, ok, _csv(_row(IMR)), "ft-test"),
        RawCapture(
            "phof_93764_at502",
            "https://example.invalid/93764",
            now,
            200,
            ok,
            _csv(_row(ALC_WITHHELD), _row(ALC_CAUTION)),
            "ft-test",
        ),
    ]


def test_parse_period_labels():
    p = parse_period("2001 - 03", "3y", "Calendar")
    assert (p.start_year, p.end_year, p.range_years) == (2001, 2003, 3)
    p = parse_period("2015/16", "1y", "Financial")
    assert (p.start_year, p.end_year, p.year_type, p.range_years) == (2015, 2016, "financial", 1)
    p = parse_period("2019/20 - 21", "3y", "Financial")
    assert (p.start_year, p.end_year) == (2019, 2022)
    assert parse_period("1999 - 01", "3y", "Calendar").end_year == 2001
    assert parse_period("2025", "1y", "Calendar").range_years == 1
    assert parse_period("2020 - 22", 3, "Calendar").range_years == 3


def test_classify_note_rules():
    assert (
        classify_note("Value cannot be calculated as number of cases is too small")[0] == ObservationStatus.suppressed
    )
    assert (
        classify_note("Value suppressed for disclosure control due to small count")[0] == ObservationStatus.suppressed
    )
    assert classify_note("Value missing in source data")[0] == ObservationStatus.missing
    st, flags, mapped = classify_note("Value based on provisional mortality and population data")
    assert st is None and flags["is_provisional"] and mapped
    _, flags, _ = classify_note("Value for Cornwall and Isles of Scilly combined")
    assert flags["is_proxy"]
    _, flags, _ = classify_note("Aggregated from all known lower geography values")
    assert flags["is_aggregated"]
    _, _, mapped = classify_note("A note nobody has mapped")
    assert mapped is False
    st, _, _ = classify_note("")
    assert st == ObservationStatus.missing


def test_parse_synthetic_export():
    caps = _captures()
    records = FingertipsAdapter().parse(caps)
    by = {(r.source_indicator_code, r.geo_code, r.period.label, r.category): r for r in records}
    # within-area breakdown rows are skipped and counted, never mixed into the core series
    assert ("90366", "E06000002", "2001 - 03", "Within-area deciles (SYNTHETIC)") not in by
    assert len(records) == 7
    eng = by[("90366", "E92000001", "2023 - 25", "")]
    assert eng.value == 83.1 and eng.is_provisional and eng.status == ObservationStatus.observed
    assert eng.lower_ci_95 == 82.9 and eng.upper_ci_95 == 83.3 and eng.nation_code == "E92000001"
    assert eng.period.range_years == 3 and eng.period.end_year == 2025 and eng.period.year_type == "calendar"
    assert eng.extra["compared_to_england"] == "Similar" and eng.extra["recent_trend"] == "No significant change"
    sup = by[("90366", "E06000002", "2001 - 03", "")]
    assert sup.status == ObservationStatus.suppressed and sup.value is None  # missing is not zero
    assert sup.value_note and "too small" in sup.value_note
    im = by[("92196", "E06000001", "2022 - 24", "")]
    assert im.count == 12 and im.denominator == 3750 and im.is_proxy and im.sex == "Persons" and im.age_group == "<1 yr"
    withheld = by[("93764", "E06000001", "2023/24", "")]
    assert withheld.status == ObservationStatus.not_published and withheld.value is None
    assert withheld.period.year_type == "financial" and withheld.period.range_years == 1
    # a value is an observation whatever the note says; caution notes are kept, never hide values
    caution = by[("93764", "E06000001", "2022/23", "")]
    assert caution.value == 150.0 and caution.status == ObservationStatus.observed and caution.has_caution_note
    assert caution.value_note == "Interpret with caution: SYNTHETIC data quality issue"
    again = FingertipsAdapter().parse(caps)  # parsing is deterministic
    assert [(r.geo_code, r.value) for r in again] == [(r.geo_code, r.value) for r in records]
    assert all(r.indicator_name for r in records)


def test_metadata_from_capture_strips_html():
    metas = FingertipsAdapter().indicator_metadata(_captures())
    le = next(m for m in metas if m.source_indicator_code == "90366")
    assert le.indicator_id == "OHID_FINGERTIPS:90366" and le.unit == "Years" and le.value_type == "Life expectancy"
    assert le.definition == "Synthetic definition & text" and le.data_source_note == "Office for National Statistics"
    assert le.metadata["area_type_id"] == 502 and le.year_type == "Calendar"


def test_failed_capture_is_not_parsed():
    caps = _captures()
    caps[1] = RawCapture(
        "phof_90366_at502",
        "u",
        datetime.now(UTC),
        500,
        {},
        b"error",
        "ft-test",
        retrieval_status=RetrievalStatus.failed,
        error_message="HTTP 500",
    )
    records = FingertipsAdapter().parse(caps)
    assert all(r.source_indicator_code != "90366" for r in records)
