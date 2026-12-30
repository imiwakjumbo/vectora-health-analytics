"""Validation and quarantine rules applied before anything is loaded.

Fail-closed: anything that cannot be represented without corrupting history is
quarantined with a machine-readable reason and an auditable count. Fixable anomalies
(e.g. inverted CI limits) are flagged as findings and neutralised, never silently
repaired.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from vectora.adapters.base import CanonicalRecord, IndicatorMeta
from vectora.enums import ObservationStatus, Severity

CHECK_CODES = {
    "unknown_geography": Severity.error,
    "unknown_indicator": Severity.error,
    "value_status_mismatch": Severity.error,
    "duplicate_key": Severity.error,
    "period_invalid": Severity.error,
    "ci_order_invalid": Severity.warning,
    "negative_count": Severity.warning,
    "count_exceeds_denominator": Severity.info,
    "unmapped_value_note": Severity.warning,
    "category_rows_skipped": Severity.info,
    "suppressed_values": Severity.info,
    "provisional_values": Severity.info,
    "proxy_values": Severity.warning,
    "fetch_failed": Severity.error,
    "unmapped_areas": Severity.error,
}


@dataclass(frozen=True)
class Quarantine:
    record: CanonicalRecord
    reason: str
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class Finding:
    check_code: str
    severity: Severity
    affected_count: int
    indicator_id: str | None = None
    geo_code: str | None = None
    detail: dict[str, Any] = field(default_factory=dict)


def canonical_key(r: CanonicalRecord, snapshot_id: str = "") -> tuple[Any, ...]:
    return (
        snapshot_id,
        f"{r.source_code}:{r.source_indicator_code}",
        r.geo_code,
        r.sex,
        r.age_group,
        r.category_type,
        r.category,
        r.period.start_year,
        r.period.range_years,
    )


def validate_records(
    records: list[CanonicalRecord],
    known_geo_codes: set[str],
    known_indicators: dict[tuple[str, str], IndicatorMeta],
    parse_stats: dict[str, Any] | None = None,
) -> tuple[list[CanonicalRecord], list[Quarantine], list[Finding]]:
    valid: list[CanonicalRecord] = []
    quarantined: list[Quarantine] = []
    counts: Counter[tuple[str, str | None, str | None]] = Counter()
    reasons: Counter[str] = Counter()
    notes_unmapped: Counter[str] = Counter()
    seen: set[tuple[Any, ...]] = set()
    status_counts: Counter[str] = Counter()
    provisional = proxy = 0

    for r in records:
        iid = f"{r.source_code}:{r.source_indicator_code}"
        if (r.source_code, r.source_indicator_code) not in known_indicators:
            quarantined.append(Quarantine(r, "unknown_indicator"))
            counts[("unknown_indicator", iid, r.geo_code)] += 1
            continue
        if r.geo_code not in known_geo_codes:
            quarantined.append(Quarantine(r, "unknown_geography"))
            counts[("unknown_geography", iid, r.geo_code)] += 1
            continue
        if r.period.end_year < r.period.start_year or r.period.range_years < 1:
            quarantined.append(Quarantine(r, "period_invalid", {"label": r.period.label}))
            counts[("period_invalid", iid, r.geo_code)] += 1
            continue
        if (r.status == ObservationStatus.observed) != (r.value is not None):
            quarantined.append(Quarantine(r, "value_status_mismatch", {"status": r.status.value, "value": r.value}))
            counts[("value_status_mismatch", iid, r.geo_code)] += 1
            continue
        key = canonical_key(r)
        if key in seen:
            quarantined.append(Quarantine(r, "duplicate_key", {"key": list(key[1:])}))
            counts[("duplicate_key", iid, r.geo_code)] += 1
            continue
        seen.add(key)
        # fixable anomalies -> neutralise and flag
        if r.lower_ci_95 is not None and r.upper_ci_95 is not None and r.lower_ci_95 > r.upper_ci_95:
            r = _replace(r, lower_ci_95=None, upper_ci_95=None, ci_missing=True)
            counts[("ci_order_invalid", iid, None)] += 1
        if r.lower_ci_998 is not None and r.upper_ci_998 is not None and r.lower_ci_998 > r.upper_ci_998:
            r = _replace(r, lower_ci_998=None, upper_ci_998=None, ci_missing=True)
            counts[("ci_order_invalid", iid, None)] += 1
        if (r.count is not None and r.count < 0) or (r.denominator is not None and r.denominator <= 0):
            counts[("negative_count", iid, r.geo_code)] += 1
            r = _replace(
                r,
                count=None if (r.count is not None and r.count < 0) else r.count,
                denominator=None if (r.denominator is not None and r.denominator <= 0) else r.denominator,
            )
        if r.count is not None and r.denominator is not None and r.count > r.denominator:
            counts[("count_exceeds_denominator", iid, r.geo_code)] += 1
        status_counts[r.status.value] += 1
        provisional += int(r.is_provisional)
        proxy += int(r.is_proxy)
        if r.value_note and not (r.extra or {}).get("note_mapped", True):
            notes_unmapped[r.value_note] += 1
        valid.append(r)

    findings: list[Finding] = []
    for (check_code, indicator_id, geo_code), n in sorted(
        counts.items(), key=lambda kv: (kv[0][0], kv[0][1] or "", kv[0][2] or "")
    ):
        findings.append(
            Finding(
                check_code=check_code,
                severity=CHECK_CODES[check_code],
                affected_count=n,
                indicator_id=indicator_id,
                geo_code=geo_code,
            )
        )
    if status_counts.get("suppressed"):
        findings.append(Finding("suppressed_values", Severity.info, status_counts["suppressed"]))
    if provisional:
        findings.append(Finding("provisional_values", Severity.info, provisional))
    if proxy:
        findings.append(Finding("proxy_values", Severity.warning, proxy))
    for note, n in notes_unmapped.most_common():
        findings.append(Finding("unmapped_value_note", Severity.warning, n, detail={"note": note[:200]}))
    # adapters report either per-dataset stats ({dataset_ref: {...}}) or one flat dict
    normalised: dict[str, dict[str, Any]] = {}
    for ref, st in (parse_stats or {}).items():
        if isinstance(st, dict):
            normalised[ref] = st
        elif isinstance(st, (int, float, list, str)):
            normalised.setdefault("_all", {})[ref] = st
    for ref, st in normalised.items():
        if st.get("category_rows_skipped"):
            findings.append(
                Finding(
                    "category_rows_skipped",
                    Severity.info,
                    int(st["category_rows_skipped"]),
                    detail={
                        "dataset_ref": ref,
                        "reason": "breakdown rows within-area decile; out of P0 scope",
                    },
                )
            )
        if isinstance(st, dict) and st.get("unmapped_notes"):
            for note, n in st["unmapped_notes"].items():
                findings.append(
                    Finding(
                        "unmapped_value_note",
                        Severity.warning,
                        int(n),
                        detail={"note": note[:200], "dataset_ref": ref},
                    )
                )
        if isinstance(st, dict) and st.get("excluded_comparators"):
            findings.append(
                Finding(
                    "excluded_comparator_areas",
                    Severity.info,
                    int(st["excluded_comparators"]),
                    detail={"dataset_ref": ref, "reason": "non-Welsh comparator rows in the same source dataset"},
                )
            )
        if isinstance(st, dict) and st.get("unmapped_areas"):
            findings.append(
                Finding(
                    "unmapped_areas",
                    Severity.error,
                    sum(st["unmapped_areas"].values()),
                    detail={"areas": st["unmapped_areas"]},
                )
            )
    reasons.update(reasons)
    return valid, quarantined, findings


def _replace(r: CanonicalRecord, **changes: Any) -> CanonicalRecord:
    from dataclasses import replace as _replace_dc

    return _replace_dc(r, **changes)
