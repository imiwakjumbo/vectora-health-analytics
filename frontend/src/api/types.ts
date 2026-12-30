/**
 * Hand-written interfaces for the endpoints whose responses are typed as open dictionaries
 * in the API (analytical results). Schema-backed entities come from the generated
 * OpenAPI types (src/api/schema.d.ts, produced from data/schemas/openapi.json).
 */
import type { components } from './schema';

export interface IndicatorCoverageRow {
  geo_type: string;
  nation_code: string;
  period_range_years: number;
  total_areas: number;
  areas_with_data: number;
  n_observed: number;
  n_missing: number;
  n_suppressed: number;
  n_not_published: number;
  first_period_start: number | null;
  last_period_start: number | null;
  n_periods: number;
}

export type IndicatorOut = Omit<components['schemas']['IndicatorOut'], 'coverage'> & {
  coverage: IndicatorCoverageRow[] | null;
};
export type IndicatorList = components['schemas']['IndicatorList'];
export type SourceOut = Omit<components['schemas']['SourceOut'], 'last_run'> & {
  last_run: RunSummary | null;
};
export type SnapshotOut = components['schemas']['SnapshotOut'];
export type SnapshotList = components['schemas']['SnapshotList'];
export type FindingOut = components['schemas']['FindingOut'];
export type GeographyOut = components['schemas']['GeographyOut'];
export type GeographyList = components['schemas']['GeographyList'];
export type GeographyDetail = components['schemas']['GeographyDetail'];
export type ObservationOut = components['schemas']['ObservationOut'];
export type ObservationList = components['schemas']['ObservationList'];
export type CoverageOut = components['schemas']['CoverageOut'];
export type ExportManifestOut = components['schemas']['ExportManifestOut'];
export type Health = components['schemas']['Health'];
export type Readiness = components['schemas']['Readiness'];
export type Pagination = components['schemas']['Pagination'];

export interface IndicatorEnvelope {
  indicator_id: string;
  version: number;
  name: string;
  short_name: string | null;
  unit: string | null;
  value_type: string | null;
  year_type: string | null;
  estimate_type: string | null;
  ci_method: string | null;
  domain: string | null;
  topic: string | null;
  nation_scope: string;
  comparability_note: string | null;
  data_source_note: string | null;
  license_note: string | null;
}

export interface GeoEnvelope {
  geo_code: string;
  geo_name: string;
  geo_type: string;
  nation_code: string | null;
  parent_geo_code: string | null;
  boundary_vintage: string;
  valid_to: string | null;
  succeeded_by: string | null;
}

export interface SnapshotRef {
  snapshot_id: string;
  source_id: string;
  dataset_ref: string;
  retrieved_at: string;
  raw_sha256: string | null;
  http_status: number | null;
}

export interface Descriptive {
  method_version: string;
  n: number;
  n_missing: number;
  coverage_fraction: number;
  quantile_convention: string;
  min: number | null;
  max: number | null;
  mean: number | null;
  median: number | null;
  std_sample: number | null;
  q1: number | null;
  q3: number | null;
  iqr: number | null;
}

export interface RunSummary {
  run_id: string;
  status: string;
  started_at: string;
  finished_at: string | null;
  records_read: number | null;
  records_loaded: number | null;
  records_quarantined: number | null;
}

export interface Overview {
  observations_observed: number;
  observations_suppressed: number;
  observations_missing: number;
  current_upper_tier_areas_by_nation: Record<string, number>;
  indicators: number;
  sources: {
    source_id: string;
    name: string;
    last_run: RunSummary | null;
    observation_count: number;
  }[];
  forecast_runs_by_decision: Record<string, number>;
  notice: string;
}

export interface UkCoverage {
  current_upper_tier_areas_by_nation: Record<string, number>;
  observed_rows_by_nation: Record<string, number>;
  sources_by_nation: Record<string, string[]>;
  northern_ireland: string;
  statement: string;
}

export interface NationItem {
  nation_code: string;
  name: string;
  is_uk_aggregate: boolean;
  current_upper_tier_areas: number;
  coverage_note: string;
}

export interface TrendPoint {
  period_start_year: number;
  period_end_year: number;
  period_label: string;
  value: number | null;
  lower_ci_95: number | null;
  upper_ci_95: number | null;
  status: string;
  value_note: string | null;
  is_provisional: boolean;
  is_proxy: boolean;
  count: number | null;
  denominator: number | null;
}

export interface TrendStatistics {
  method_version: string;
  n_points: number;
  n_observed: number;
  gaps: { period_start_year: number; status: string; value_note: string | null }[];
  first: { period_start_year: number; value: number } | null;
  last: { period_start_year: number; value: number } | null;
  change_abs: number | null;
  change_rel_pct: number | null;
  change_note: string;
  ols: {
    slope_per_year: number | null;
    r_squared: number | null;
    fit_period: [number, number] | null;
    n: number;
    note: string;
  };
}

export interface TrendResponse {
  indicator: IndicatorEnvelope;
  geography: GeoEnvelope;
  sex: string;
  age_group: string;
  period_range_years: number;
  points: TrendPoint[];
  statistics: TrendStatistics;
  unit: string | null;
  provenance: SnapshotRef[];
  warnings: string[];
}

export interface MultiTrendResponse {
  indicator: IndicatorEnvelope;
  unit: string | null;
  sex: string;
  age_group: string;
  period_range_years: number;
  series: { geo_code: string; geo_name: string; points: TrendPoint[] }[];
  warnings: string[];
}

export interface CompareArea {
  geo_code: string;
  geo_name: string;
  value: number | null;
  lower_ci_95: number | null;
  upper_ci_95: number | null;
  status: string;
  value_note: string | null;
  is_provisional: boolean;
  is_proxy: boolean;
  count: number | null;
  rank_high_to_low?: number;
}

export interface CoverageCounts {
  n_observed: number;
  n_suppressed: number;
  n_missing: number;
  n_not_published: number;
  n_provisional: number;
  n_proxy: number;
}

export interface CompareResponse {
  indicator: IndicatorEnvelope;
  period: { period_start_year: number; period_range_years: number; label: string };
  nation: string;
  sex: string;
  age_group: string;
  unit: string | null;
  n_areas: number;
  coverage: CoverageCounts;
  areas: CompareArea[];
  statistics: Descriptive;
  provenance: SnapshotRef[];
  warnings: string[];
}

export interface CoverageMatrix {
  kind: 'area_by_period';
  periods: number[];
  cells: { period_start_year: number; status: string; areas: number }[];
  rows: { geo_code: string; geo_name: string; statuses: (string | null)[] }[];
}

export interface CoverageStatOut extends Omit<CoverageOut, 'matrix'> {
  matrix: CoverageMatrix | null;
}

export interface AssociationPair {
  geo_code: string;
  geo_name: string;
  x: number | null;
  y: number | null;
}

export interface AssociationStatistics {
  method_version: string;
  n_paired: number;
  n_unpaired_dropped: number;
  pearson_r: number | null;
  pearson_p: number | null;
  spearman_rho: number | null;
  spearman_p: number | null;
  warning: string | null;
  x_summary: Descriptive;
  y_summary: Descriptive;
}

export interface AssociationResponse {
  x: IndicatorEnvelope;
  y: IndicatorEnvelope;
  dimension_x: { sex: string; age_group: string; period_range_years: number };
  dimension_y: { sex: string; age_group: string; period_range_years: number };
  period_start_year: number;
  nation: string;
  n_x: number;
  n_y: number;
  pairs: AssociationPair[];
  statistics: AssociationStatistics;
  provenance: SnapshotRef[];
  warnings: string[];
}

export interface Fold {
  test_year: number;
  actual: number;
  naive: number;
  drift: number;
  abs_error_naive: number;
  abs_error_drift: number;
  sq_error_naive: number;
  sq_error_drift: number;
  train_window: [number, number];
  train_size: number;
  train_meets_min: boolean;
  train_year_lt_test_year: boolean;
}

export interface Metrics {
  n: number;
  mae: number | null;
  rmse: number | null;
  smape: number | null;
}

export interface ForecastRunFull {
  run_id: string;
  indicator_id: string;
  geo_code: string;
  series_key: string;
  decision: 'promoted' | 'rejected' | 'ineligible';
  baseline_mae: number | null;
  candidate_mae: number | null;
  forecast: {
    drift: number;
    naive: number;
    interval: null;
    fitted_on: [number, number] | null;
    target_year: number;
    interval_note: string;
  } | null;
  generated_at: string;
  eligibility: {
    reasons: string[];
    eligible: boolean;
    first_year: number | null;
    last_year: number | null;
    thresholds: Record<string, number>;
    n_observations: number;
  };
  baseline_name: string;
  candidate_name: string;
  baseline_metrics: Metrics;
  candidate_metrics: Metrics;
  folds: Fold[];
  leakage_checks: Record<string, boolean | number>;
  snapshot_refs: string[];
}

export interface ForecastListResponse {
  method_version: string;
  rule: string;
  summary: { total_runs: number; by_decision: Record<string, number> };
  runs: ForecastRunFull[];
  notice: string;
}

export interface MethodsResponse {
  software_version: string;
  method_versions: Record<string, string>;
  quantile_convention: string;
  descriptive: string;
  trend: string;
  association: string;
  forecast: Record<string, string | number>;
  non_clinical: string;
}

export interface InternationalResponse {
  indicator: {
    indicator_id: string;
    name: string;
    unit: string | null;
    definition: string | null;
    license_note: string | null;
    comparability_note: string | null;
  };
  latest_year_with_data: number | null;
  latest_values: { geo_code: string; geo_name: string | null; value: number | null }[];
  series: Record<string, { year: number; value: number | null; status: string }[]>;
  names: Record<string, string>;
  attribution: string;
  warnings: string[];
}

export interface AnalysisRun {
  run_id: string;
  analysis_type: string;
  method_version: string;
  parameters: Record<string, unknown>;
  indicator_ids: string[];
  n: number;
  result_sha256: string;
  snapshot_refs: string[];
  warnings: string[];
  generated_at: string;
}
