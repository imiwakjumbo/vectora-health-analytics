"""Strictly gated forecasting (A04 §6, P01-P08).

Pre-declared rules (provisional engineering thresholds, not a statistical guarantee):
  * Eligibility: a single indicator/area series with >= 12 *annual* observations
    (period range 1 year only; 3-year rolling windows are overlapping and excluded),
    no missing year between the first and last observation, one indicator version and
    one source definition.
  * Horizon: one year ahead. Longer horizons are not claimed.
  * Evaluation: expanding-window rolling-origin backtest; the last `min_holdout`
    (4) observations are test origins; every training window ends strictly before
    its test year and contains at least `min_train` (6) observations.
  * Baseline: naive (last observation carried forward). Candidate: drift (OLS trend
    extrapolation fitted on the training window only).
  * Metrics: MAE, RMSE in original units; sMAPE only when defined (no zero values).
  * Promotion: the candidate must beat the naive baseline on MAE for the aggregate
    test window AND win on MAE in the majority of folds (stability). Otherwise the
    series is reported as 'rejected' and no candidate forecast is published.
No prediction intervals are produced (P06): no validated calibration method exists.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from vectora.analytics.methods import METHOD_VERSIONS, drift_forecast, mae, naive_forecast, rmse, smape

DEFAULTS = {"min_observations": 12, "min_holdout": 4, "min_train": 6, "horizon": 1}


def eligibility(
    years: list[int],
    period_ranges: list[int],
    indicator_versions: set[int] | None = None,
    thresholds: dict[str, int] | None = None,
) -> dict[str, Any]:
    t = {**DEFAULTS, **(thresholds or {})}
    reasons: list[str] = []
    if any(r != 1 for r in period_ranges):
        reasons.append("non_annual_periods_present")
    obs_years = sorted(years)
    if len(obs_years) < t["min_observations"]:
        reasons.append(f"fewer_than_{t['min_observations']}_annual_observations")
    contiguous = (
        bool(obs_years) and obs_years[-1] - obs_years[0] + 1 == len(obs_years) and len(set(obs_years)) == len(obs_years)
    )
    if not contiguous:
        reasons.append("gaps_in_annual_series")
    if indicator_versions and len(indicator_versions) > 1:
        reasons.append("mixed_indicator_versions")
    eligible = not reasons
    return {
        "eligible": eligible,
        "reasons": reasons,
        "n_observations": len(obs_years),
        "first_year": obs_years[0] if obs_years else None,
        "last_year": obs_years[-1] if obs_years else None,
        "thresholds": t,
    }


def backtest(years: list[int], values: list[float], thresholds: dict[str, int] | None = None) -> dict[str, Any]:
    """Rolling-origin backtest on an annual, contiguous, ordered series."""
    t = {**DEFAULTS, **(thresholds or {})}
    yrs = np.array(sorted(years), dtype=int)
    vals = np.array([v for _, v in sorted(zip(years, values, strict=True))], dtype=float)
    folds: list[dict[str, Any]] = []
    test_start = len(vals) - t["min_holdout"]
    for i in range(test_start, len(vals)):
        train_y, train_v = yrs[:i], vals[:i]
        test_year, actual = int(yrs[i]), float(vals[i])
        leakage = {
            "max_train_year_lt_test_year": int(train_y.max()) < test_year,
            "train_size": int(train_y.size),
            "train_meets_min": int(train_y.size) >= t["min_train"],
        }
        if not all([leakage["max_train_year_lt_test_year"], leakage["train_meets_min"]]):
            raise RuntimeError(f"leakage guard failed for fold ending {test_year}: {leakage}")
        naive = naive_forecast(train_v)
        drift = drift_forecast(train_y.astype(float), train_v, test_year)
        folds.append(
            {
                "test_year": test_year,
                "actual": actual,
                "naive": naive,
                "drift": drift,
                "abs_error_naive": abs(actual - naive),
                "abs_error_drift": abs(actual - drift),
                "sq_error_naive": (actual - naive) ** 2,
                "sq_error_drift": (actual - drift) ** 2,
                "train_window": [int(train_y.min()), int(train_y.max())],
                **{k[4:] if k.startswith("max_") else k: v for k, v in leakage.items()},
            }
        )
    actuals = np.array([f["actual"] for f in folds])
    metrics = {
        "baseline": _metrics(actuals, np.array([f["naive"] for f in folds])),
        "candidate": _metrics(actuals, np.array([f["drift"] for f in folds])),
    }
    wins = sum(1 for f in folds if f["abs_error_drift"] < f["abs_error_naive"])
    beats_aggregate = metrics["candidate"]["mae"] < metrics["baseline"]["mae"]
    stable = wins > len(folds) / 2
    promoted = beats_aggregate and stable
    return {
        "method_version": METHOD_VERSIONS["forecast"],
        "horizon_years": t["horizon"],
        "folds": folds,
        "metrics": metrics,
        "test_years": [f["test_year"] for f in folds],
        "folds_candidate_wins": wins,
        "rule": {
            "beats_baseline_mae": beats_aggregate,
            "stable_across_folds": stable,
            "promoted": promoted,
            "statement": (
                "Candidate (drift) promoted only if MAE < naive MAE on the aggregate test "
                "window and it wins the majority of folds."
            ),
        },
    }


def _metrics(actual: np.ndarray, predicted: np.ndarray) -> dict[str, Any]:
    return {
        "mae": mae(actual, predicted),
        "rmse": rmse(actual, predicted),
        "smape": smape(actual, predicted),
        "n": int(actual.size),
    }


def next_year_forecast(years: list[int], values: list[float]) -> dict[str, Any]:
    """Point forecasts one year ahead from naive and drift fitted on all observations."""
    yrs = np.array(sorted(years), dtype=float)
    vals = np.array([v for _, v in sorted(zip(years, values, strict=True))], dtype=float)
    target = int(yrs.max()) + 1
    return {
        "target_year": target,
        "naive": naive_forecast(vals),
        "drift": drift_forecast(yrs, vals, target),
        "fitted_on": [int(yrs.min()), int(yrs.max())],
        "interval": None,
        "interval_note": "No prediction interval: no validated calibration method is available (P06).",
    }
