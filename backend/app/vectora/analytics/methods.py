"""Statistical methods (pure functions, no I/O).

Every function is deterministic and returns plain Python types with units, n and
caveats attached by the service layer. Method versions are declared in
METHOD_VERSIONS and stored with each persisted result so historical analyses
remain interpretable after code changes (A04 §7, A05 NFR-01).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy import stats

METHOD_VERSIONS = {
    "descriptive": "stat-1.0",
    "trend": "stat-1.0",
    "association": "stat-1.0",
    "forecast": "fc-1.0",
}

QUANTILE_CONVENTION = "linear interpolation between order statistics (Hyndman & Fan type 7; numpy default)"


def _clean(values: list[Any]) -> np.ndarray:
    return np.array([float(v) for v in values if v is not None and not (isinstance(v, float) and math.isnan(v))])


def descriptive(values: list[Any]) -> dict[str, Any]:
    """Count, missing count, coverage, min, max, mean, median, sample SD (n>=2),
    quartiles (type 7) and IQR. Never invents intervals."""
    n_total = len(values)
    arr = _clean(values)
    n = int(arr.size)
    out: dict[str, Any] = {
        "method_version": METHOD_VERSIONS["descriptive"],
        "n": n,
        "n_missing": n_total - n,
        "coverage_fraction": (n / n_total) if n_total else 0.0,
        "quantile_convention": QUANTILE_CONVENTION,
    }
    if n == 0:
        out.update(
            {
                "min": None,
                "max": None,
                "mean": None,
                "median": None,
                "std_sample": None,
                "q1": None,
                "q3": None,
                "iqr": None,
            }
        )
        return out
    out["min"] = float(arr.min())
    out["max"] = float(arr.max())
    out["mean"] = float(arr.mean())
    q1, med, q3 = (float(x) for x in np.percentile(arr, [25, 50, 75], method="linear"))
    out.update({"median": med, "q1": q1, "q3": q3, "iqr": q3 - q1})
    out["std_sample"] = float(arr.std(ddof=1)) if n >= 2 else None
    return out


def _to_float(v: Any) -> float | None:
    if v is None:
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def trend(points: list[dict[str, Any]]) -> dict[str, Any]:
    """points: [{"period_start_year": int, "value": float|None, "status": str, "value_note": str}]
    for ONE series (one indicator, area, sex, age, period range).

    Gaps (missing/suppressed years) are reported, never filled or interpolated.
    The OLS slope is descriptive; nothing is extrapolated here.
    """
    pts = sorted(points, key=lambda p: int(p["period_start_year"]))
    observed = [(int(p["period_start_year"]), _to_float(p["value"]), p) for p in pts]
    valid = [(yr, v) for yr, v, _ in observed if v is not None]
    x = np.array([yr for yr, _ in valid], dtype=float)
    y = np.array([v for _, v in valid], dtype=float)
    out: dict[str, Any] = {
        "method_version": METHOD_VERSIONS["trend"],
        "n_points": len(pts),
        "n_observed": int(y.size),
        "gaps": [
            {"period_start_year": yr, "status": str(p.get("status") or ""), "value_note": p.get("value_note")}
            for yr, v, p in observed
            if v is None
        ],
    }
    if y.size == 0:
        out.update({"first": None, "last": None, "change_abs": None, "change_rel_pct": None, "ols": None})
        return out
    first_year, first_v = valid[0]
    last_year, last_v = valid[-1]
    out["first"] = {"period_start_year": first_year, "value": first_v}
    out["last"] = {"period_start_year": last_year, "value": last_v}
    out["change_abs"] = last_v - first_v
    # relative change only where the first value is non-zero
    out["change_rel_pct"] = (100.0 * (last_v - first_v) / abs(first_v)) if first_v != 0 else None
    out["change_note"] = (
        "Absolute change = last observed minus first observed value. Relative change is reported only "
        "when the first value is non-zero. For percentage indicators the absolute change is in percentage points."
    )
    if y.size >= 3 and np.ptp(x) > 0:
        slope, intercept = np.polyfit(x, y, 1)
        pred = slope * x + intercept
        ss_res = float(((y - pred) ** 2).sum())
        ss_tot = float(((y - y.mean()) ** 2).sum())
        out["ols"] = {
            "slope_per_year": float(slope),
            "r_squared": 1.0 - ss_res / ss_tot if ss_tot > 0 else None,
            "fit_period": [int(x.min()), int(x.max())],
            "n": int(y.size),
            "note": (
                "Descriptive least-squares slope over observed points only; not a forecast; assumes a linear trend."
            ),
        }
    else:
        out["ols"] = None
    return out


def association(x: list[Any], y: list[Any]) -> dict[str, Any]:
    """Pearson r and Spearman rho on paired observations with n. Exploratory only."""
    pairs = [(a, b) for a, b in zip(x, y, strict=True) if _to_float(a) is not None and _to_float(b) is not None]
    n = len(pairs)
    out: dict[str, Any] = {
        "method_version": METHOD_VERSIONS["association"],
        "n_paired": n,
        "n_unpaired_dropped": len(x) - n,
        "pearson_r": None,
        "pearson_p": None,
        "spearman_rho": None,
        "spearman_p": None,
        "warning": (
            "Ecological association between area-level measures. Correlation is not causation; confounding, "
            "selection and reporting bias may explain the pattern. No causal or clinical inference is implied."
        ),
    }
    if n < 3:
        out["reason"] = "insufficient_paired_observations"
        return out
    ax = np.array([_to_float(a) for a, _ in pairs], dtype=float)
    ay = np.array([_to_float(b) for _, b in pairs], dtype=float)
    if np.ptp(ax) == 0 or np.ptp(ay) == 0:
        out["reason"] = "constant_input"
        return out
    r, p = stats.pearsonr(ax, ay)
    rho, p_s = stats.spearmanr(ax, ay)
    out.update(
        {
            "pearson_r": float(r),
            "pearson_p": float(p),
            "spearman_rho": float(rho),
            "spearman_p": float(p_s),
            "x_summary": descriptive([_to_float(a) for a, _ in pairs]),
            "y_summary": descriptive([_to_float(b) for _, b in pairs]),
            "reason": None,
        }
    )
    return out


def mae(actual: np.ndarray, predicted: np.ndarray) -> float:
    return float(np.mean(np.abs(actual - predicted)))


def rmse(actual: np.ndarray, predicted: np.ndarray) -> float:
    return float(np.sqrt(np.mean((actual - predicted) ** 2)))


def smape(actual: np.ndarray, predicted: np.ndarray) -> float | None:
    denom = np.abs(actual) + np.abs(predicted)
    if np.any(denom == 0):
        return None  # undefined for zero/near-zero values
    return float(np.mean(2.0 * np.abs(predicted - actual) / denom))


def naive_forecast(train: np.ndarray, horizon: int = 1) -> float:
    """Last-observation-carried-forward."""
    return float(train[-1])


def drift_forecast(train_years: np.ndarray, train: np.ndarray, target_year: int) -> float:
    """Linear-trend (drift) extrapolation fitted on the training window only."""
    slope, intercept = np.polyfit(train_years, train, 1)
    return float(slope * target_year + intercept)
