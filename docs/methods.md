# Methods and definitions

Every analytical result carries a method version, its parameters, the number of inputs, the
snapshot references of those inputs and a result hash. Versions are recorded in
`vectora.analytics.methods.METHOD_VERSIONS` and exposed by `GET /api/v1/methods`; the same text
appears on the application's Methods page. Research use only: none of this is clinical guidance.

## Missingness before statistics

An observation has one of four states: `observed`, `suppressed` (the source withheld the value,
typically for small numbers or disclosure control), `missing` (the source published no value) and
`not_published`. Only `observed` values enter any statistic. Suppressed, missing and
not-published values are never replaced by zero, never imputed and never interpolated; they are
reported as counts and as gaps. Confidence intervals are those the source published; none are
invented.

## Descriptive statistics (`descriptive`)

- `n`, `n_missing`, `coverage_fraction` (n over n + n_missing).
- `min`, `max`, `mean`, `median`, `std_sample` (sample standard deviation, only for n ≥ 2).
- Quartiles with Hyndman & Fan **type 7** (linear interpolation between order statistics,
  NumPy's default): `q1`, `q3`, `iqr = q3 − q1`. Convention recorded in the result
  (`quantile_convention`).
- With no observed values every statistic is `null`; nothing is reported as zero.

## Ranked comparison (`compare`)

Areas are ranked high to low by value (`rank_high_to_low`); ranking says nothing about which
direction is better. Areas with a suppressed, missing or not-published value are not ranked and
do not enter the statistics. Combined-area proxies are shown but not ranked. The statistics are
those of `descriptive` over the ranked values.

## Trend statistics (`trend`)

For one series (one indicator, area, sex and age group, one period range):

- `first`, `last` (period start year and value), `change_abs = last − first` (in the indicator's
  unit; percentage points for percentage indicators) and `change_rel_pct = 100 × (last − first) /
  |first|`, reported only when the first value is non-zero.
- `gaps`: every period without an observed value, with its status and the source's value note.
- `ols` (only with at least three observed points and a non-constant time axis): the
  least-squares slope per year and R² over the observed points. It is descriptive, assumes a
  linear trend and **is not a forecast**.

## Exploratory association (`associations`)

An association between two indicators across areas at the same period is computed only when the
comparability gate allows it:

| Refusal reason | Condition |
| --- | --- |
| `national_international_mixing` | exactly one of the indicators is a World Bank series |
| `nation_mismatch` | the two series belong to different UK nations |
| `period_range_mismatch` | different period ranges (a 1-year series against a 3-year rolling window) |

When refused, the API answers `409 NOT_COMPARABLE` with the reasons; no coefficient is produced.
When allowed: Pearson r and Spearman rho with their two-sided p-values (SciPy), the descriptive
summary of each variable and the number of paired observations dropped. The result always carries
the warning that this is an ecological association between area-level measures: correlation is
not causation, confounding, selection and reporting bias may explain the pattern, and no causal
or clinical inference is implied. Fewer than three paired observations or a constant input
yields no coefficient (`insufficient_paired_observations`, `constant_input`).

## Forecast evaluation (strictly gated)

Pre-declared engineering thresholds; they are a discipline, not a statistical guarantee.

**Eligibility** (all must hold, otherwise the series is `ineligible` and never evaluated):

- at least **12 annual observations** of one indicator version and one source definition;
- annual periods only (3-year rolling windows overlap and are refused: `non_annual_periods_present`);
- no missing year between the first and the last observation (`gaps_in_annual_series`).

**Evaluation**: expanding-window rolling-origin backtest with a one-year horizon. The last four
observations (`min_holdout = 4`) are test origins; each training window ends strictly before its
test year and contains at least six observations (`min_train = 6`). Two forecasters are fitted on
the training window only:

- baseline **naive**: the last observation carried forward;
- candidate **drift**: an ordinary least-squares trend line extrapolated one year ahead.

Metrics per fold and for the aggregate test window: MAE and RMSE in the indicator's unit, sMAPE
only when defined (never when either value is zero).

**Promotion rule**: the drift forecast is `promoted` only if it beats the naive baseline on MAE
over the aggregate test window **and** wins on MAE in a majority of folds. Otherwise the series
is `rejected` and no candidate forecast is published. Promoted series show the next-year point
forecasts of both methods; **no prediction interval is produced** because no validated
calibration method is available (the API says so in `interval_note`).

**Leakage checks**: every fold's training window ends before its test year; the backtest function
asserts this and the tests include a regime-change series that must not be promoted.

In the development database (ingestion of 2026-12-30, 7,014 annual series evaluated): 1,128
promoted (16%), 4,275 rejected (61%), 1,611 ineligible (23%). Most short, gapped or
3-year-only series never reach the backtest; a promoted forecast is a statistical extrapolation,
not an official projection.

## Derived indicators

- Share of population aged 65 and over: `100 × population aged 65+ / all-age resident population`
  from the same source, year and area (ONS for England and Wales, NHS Scotland for council areas,
  StatsWales for Welsh local authorities). Population counts are aggregated from single years of
  age into 0-17, 18-64 and 65+ bands; the "all ages" band equals the published total and the loader
  records whether the bands sum to that total.
- No other derived measure exists in this release. Population is never used as the denominator
  of a source indicator's own rate.

## Definitions to keep in mind

- **Upper-tier local authority**: county, unitary authority, metropolitan borough or London
  borough (England), council area (Scotland), unitary authority (Wales) keyed by its GSS code.
- **Period**: a calendar, financial or academic year period; `period_range_years` is 1 or 3.
- **Provisional**: the source flags the value as based on provisional data.
- **Proxy**: the source marks the value as a proxy for the indicator definition.
- **Version**: indicator definitions are versioned; a changed definition opens a new version and
  series that mix versions are not forecast.
