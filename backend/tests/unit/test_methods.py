"""Known-answer tests for the statistical methods (A04-AT01..AT05, T-004, T-006, T-007).
All fixtures are hand-checkable; synthetic data only."""

from __future__ import annotations

import math

import numpy as np
import pytest

import vectora.analytics.forecasting as forecasting
from vectora.analytics.methods import association, descriptive, trend


def test_descriptive_known_answer():
    s = descriptive([1, 2, 3, 4, 10, None])
    assert s["n"] == 5 and s["n_missing"] == 1
    assert s["mean"] == pytest.approx(4.0)
    assert s["median"] == pytest.approx(3.0)
    assert s["min"] == 1 and s["max"] == 10
    # sample SD of [1,2,3,4,10]: variance = (9+4+1+0+36)/4 = 12.5
    assert s["std_sample"] == pytest.approx(math.sqrt(12.5))
    assert s["coverage_fraction"] == pytest.approx(5 / 6)


def test_descriptive_quartile_convention_type7():
    # numpy default (Hyndman & Fan type 7): for 1..8, Q1 = 2.75, median = 4.5, Q3 = 6.25
    s = descriptive(list(range(1, 9)))
    assert s["q1"] == pytest.approx(2.75)
    assert s["median"] == pytest.approx(4.5)
    assert s["q3"] == pytest.approx(6.25)
    assert s["iqr"] == pytest.approx(3.5)


def test_descriptive_edge_cases():
    one = descriptive([5])
    assert one["std_sample"] is None and one["q1"] == 5
    zero = descriptive([])
    assert zero["n"] == 0 and zero["mean"] is None
    assert descriptive([None, None])["n"] == 0


def test_trend_preserves_gaps_and_slope():
    pts = [
        {"period_start_year": y, "value": v, "status": "observed", "value_note": None}
        for y, v in [(2001, 10.0), (2002, 11.0), (2004, 13.0), (2005, 14.0)]
    ]
    t = trend(pts)
    assert t["n_observed"] == 4 and t["change_abs"] == pytest.approx(4.0)
    assert t["ols"]["slope_per_year"] == pytest.approx(1.0)  # perfectly linear, gap does not distort
    assert t["change_rel_pct"] == pytest.approx(40.0)
    # a suppressed year is reported as a gap, never filled
    pts[2]["value"] = None
    pts[2]["status"] = "suppressed"
    t2 = trend(pts)
    assert [g["period_start_year"] for g in t2["gaps"]] == [2004]
    assert t2["last"]["period_start_year"] == 2005 and t2["first"]["period_start_year"] == 2001


def test_trend_zero_first_value_no_relative_change():
    t = trend(
        [
            {"period_start_year": 2001, "value": 0.0, "status": "observed", "value_note": None},
            {"period_start_year": 2002, "value": 5.0, "status": "observed", "value_note": None},
        ]
    )
    assert t["change_abs"] == 5.0 and t["change_rel_pct"] is None


def test_association_known_and_guards():
    x = [1, 2, 3, 4, 5]
    res = association(x, [2, 4, 6, 8, 10])
    assert res["pearson_r"] == pytest.approx(1.0) and res["n_paired"] == 5
    assert res["spearman_rho"] == pytest.approx(1.0)
    assert res["warning"] and "causation" in res["warning"]
    assert association(x, [5, 5, 5, 5, 5])["reason"] == "constant_input"
    assert association([1, 2], [3, 4])["reason"] == "insufficient_paired_observations"
    # unpaired values are dropped and counted
    res2 = association([1, 2, 3, 4, 5, 6], [1, None, 3, None, 5, 6])
    assert res2["n_paired"] == 4 and res2["n_unpaired_dropped"] == 2


def test_backtest_never_trains_on_test_year():
    years = list(range(2001, 2013))
    values = [float(y) for y in years]
    bt = forecasting.backtest(years, values)
    for f in bt["folds"]:
        assert f["train_window"][1] < f["test_year"]  # training strictly precedes test year
        assert f["train_size"] >= 6
    assert bt["test_years"] == [2009, 2010, 2011, 2012]
    # perfectly linear series: drift is exact, naive carries the error forward
    assert bt["metrics"]["candidate"]["mae"] == pytest.approx(0.0)
    assert bt["metrics"]["baseline"]["mae"] == pytest.approx(1.0)
    assert bt["rule"]["promoted"] is True and bt["folds_candidate_wins"] == 4


def test_backtest_rejects_drift_after_regime_change():
    # A clean upward trend (1..10) followed by a step down (1, 2). Hand-checkable folds:
    #   test 2009 (actual 9):  train 2001-2008, drift predicts 9 (err 0), naive 8 (err 1)  -> drift wins
    #   test 2010 (actual 10): train 2001-2009, drift predicts 10 (err 0), naive 9 (err 1) -> drift wins
    #   test 2011 (actual 1):  drift extrapolates 11 (err 10), naive 10 (err 9)          -> naive wins
    #   test 2012 (actual 2):  OLS on x=2001..2011, y=[1..10, 1]: slope 60/110, so the fit
    #                          predicts 92/11 ~ 8.36 (err 6.36); naive carries 1 (err 1)     -> naive wins
    #   baseline MAE (1+1+9+1)/4 = 3.0; candidate MAE (0+0+10+6.36)/4 ~ 4.09 -> not promoted
    bt = forecasting.backtest(list(range(2001, 2013)), [*range(1, 11), 1.0, 2.0])
    assert bt["test_years"] == [2009, 2010, 2011, 2012]
    assert bt["folds_candidate_wins"] == 2
    assert bt["rule"]["promoted"] is False
    assert not bt["rule"]["beats_baseline_mae"] and not bt["rule"]["stable_across_folds"]
    assert bt["metrics"]["baseline"]["mae"] == pytest.approx(3.0)
    assert bt["metrics"]["candidate"]["mae"] == pytest.approx((0 + 0 + 10 + (92 / 11 - 2)) / 4)
    assert bt["folds"][2]["drift"] == pytest.approx(11.0) and bt["folds"][3]["drift"] == pytest.approx(92 / 11)


def test_backtest_folds_never_train_on_or_after_test_year():
    rng = np.random.default_rng(7)
    years = list(range(2001, 2016))
    random_walk = rng.normal(0, 1, size=len(years)).cumsum()
    for bt in (
        forecasting.backtest(years, [float(v) for v in random_walk]),
        forecasting.backtest(years, [float(y) for y in years]),
    ):
        for f in bt["folds"]:
            assert f["train_year_lt_test_year"] is True and f["train_meets_min"] is True
            assert f["train_window"][1] < f["test_year"] <= f["train_window"][1] + 1
            assert f["train_size"] == f["train_window"][1] - f["train_window"][0] + 1


def test_leakage_guard_raises():
    with pytest.raises(RuntimeError, match="leakage guard"):
        forecasting.backtest(list(range(2001, 2011)), [float(y) for y in range(2001, 2011)], {"min_train": 20})


def test_eligibility_rules():
    e = forecasting.eligibility(list(range(2001, 2013)), [1] * 12)
    assert e["eligible"] and e["reasons"] == []
    assert "fewer_than_12_annual_observations" in forecasting.eligibility(list(range(2001, 2010)), [1] * 9)["reasons"]
    assert (
        "gaps_in_annual_series"
        in forecasting.eligibility([2001, 2002, 2004, 2005, 2006, 2007, 2008, 2009, 2010, 2011, 2012, 2013], [1] * 12)[
            "reasons"
        ]
    )
    assert "non_annual_periods_present" in forecasting.eligibility(list(range(2001, 2013)), [1] * 12 + [3])["reasons"]
    assert "mixed_indicator_versions" in forecasting.eligibility(list(range(2001, 2013)), [1] * 12, {1, 2})["reasons"]


def test_smape_undefined_only_when_a_pair_is_zero_zero():
    # sMAPE = mean(2|p-a| / (|a|+|p|)); it is a ratio (0.4 == 40%), not a percentage
    assert forecasting.smape(np.array([0.0, 1.0]), np.array([1.0, 1.0])) == pytest.approx(1.0)  # 2*1/1, then 0
    assert forecasting.smape(np.array([2.0, 4.0]), np.array([3.0, 2.0])) == pytest.approx((0.4 + 2 / 3) / 2)
    assert forecasting.smape(np.array([0.0, 1.0]), np.array([0.0, 1.0])) is None  # 0/0 pair is undefined
    assert forecasting.smape(np.array([1.0, 1.0]), np.array([1.0, 1.0])) == 0.0


def test_mae_rmse_formulas():
    a, p = np.array([1.0, 2.0, 3.0]), np.array([2.0, 2.0, 5.0])
    assert forecasting.mae(a, p) == pytest.approx(1.0)
    assert forecasting.rmse(a, p) == pytest.approx(math.sqrt(5 / 3))


def test_next_year_forecast_matches_baseline_and_drift():
    f = forecasting.next_year_forecast([2001, 2002, 2003], [1.0, 2.0, 3.0])
    assert f["target_year"] == 2004 and f["naive"] == pytest.approx(3.0) and f["drift"] == pytest.approx(4.0)
    assert f["interval"] is None
