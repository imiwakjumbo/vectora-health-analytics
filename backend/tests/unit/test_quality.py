"""Validation/quarantine rules (T-002, T-003, R05: null is distinct from zero; no implicit fill)."""

from __future__ import annotations

from vectora.adapters.base import CanonicalRecord, IndicatorMeta, ObservationStatus, Period
from vectora.ingestion.quality import validate_records
from vectora.ingestion.snapshots import content_hash


def _r(geo="E06000001", value=1.0, status=ObservationStatus.observed, year=2020, **kw) -> CanonicalRecord:
    return CanonicalRecord(
        source_code="SYN",
        source_indicator_code="X",
        indicator_name="x",
        geo_code=geo,
        geo_name="g",
        nation_code="E92000001",
        period=Period(year, year, str(year), "calendar", 1),
        sex="Persons",
        age_group="All ages",
        value=value,
        status=status,
        **kw,
    )


META = {("SYN", "X"): IndicatorMeta(source_code="SYN", source_indicator_code="X", name="x")}
GEO = {"E06000001", "E06000002"}


def test_unknown_geography_quarantined():
    valid, quarantined, findings = validate_records([_r(), _r(geo="E99999999")], GEO, META)
    assert len(valid) == 1 and [q.reason for q in quarantined] == ["unknown_geography"]
    assert any(f.check_code == "unknown_geography" and f.severity.value == "error" for f in findings)


def test_unknown_indicator_quarantined():
    r = _r()
    valid, quarantined, _ = validate_records([r], GEO, {})
    assert valid == [] and quarantined[0].reason == "unknown_indicator"


def test_value_status_mismatch_quarantined():
    # a 'missing' status with a value, or 'observed' without one, is an inconsistency: fail closed
    valid, quarantined, _ = validate_records([_r(value=None), _r(status=ObservationStatus.missing)], GEO, META)
    assert valid == [] and sorted(q.reason for q in quarantined) == ["value_status_mismatch"] * 2


def test_duplicate_key_quarantined_not_averaged():
    valid, quarantined, findings = validate_records([_r(value=1.0), _r(value=9.0), _r(year=2021, value=2.0)], GEO, META)
    assert [v.value for v in valid] == [1.0, 2.0]  # first wins, second quarantined; never averaged
    assert quarantined[0].reason == "duplicate_key" and quarantined[0].record.value == 9.0
    assert any(f.check_code == "duplicate_key" and f.severity.value == "error" for f in findings)


def test_inverted_ci_is_neutralised_and_flagged():
    valid, _, findings = validate_records([_r(lower_ci_95=5.0, upper_ci_95=2.0)], GEO, META)
    assert valid[0].lower_ci_95 is None and valid[0].ci_missing is True
    assert any(f.check_code == "ci_order_invalid" for f in findings)


def test_missing_and_zero_are_distinct():
    valid, _, findings = validate_records(
        [_r(value=0.0), _r(year=2021, value=None, status=ObservationStatus.missing)], GEO, META
    )
    assert valid[0].value == 0.0 and valid[1].value is None and valid[1].status == ObservationStatus.missing
    assert not any(f.check_code == "value_status_mismatch" for f in findings)


def test_unmapped_note_reported_never_dropped():
    valid, _, findings = validate_records(
        [_r(value=None, status=ObservationStatus.missing, value_note="a brand-new note", extra={"note_mapped": False})],
        GEO,
        META,
    )
    assert len(valid) == 1
    assert any(f.check_code == "unmapped_value_note" and f.detail.get("note") == "a brand-new note" for f in findings)


def test_content_hash_is_order_independent_and_sensitive():
    a = [{"x": 1, "y": "b"}, {"x": 2, "y": "a"}]
    assert content_hash(a) == content_hash(list(reversed(a)))
    assert content_hash(a) != content_hash([{"x": 1, "y": "b"}])
