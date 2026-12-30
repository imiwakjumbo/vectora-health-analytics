import { useState } from 'react';
import { csvUrl } from '../api/client';
import type { ForecastListResponse, ForecastRunFull } from '../api/types';
import { IndicatorCard } from '../components/IndicatorCard';
import { Badge, CsvLink, Kpi, Notice, Section } from '../components/ui/Primitives';
import { DataTable } from '../components/ui/DataTable';
import { Field, Select } from '../components/ui/Select';
import { Empty, ErrorState, Loading } from '../components/ui/State';
import { ScrollRegion } from '../components/ui/ScrollRegion';
import { formatDateTime, formatDecimal, formatNumber, statusLabel } from '../lib/format';
import { indicatorOptions, preferredIndicator, useLookups } from '../lib/lookups';
import { keyOf, useParam } from '../lib/params';
import { useDocumentTitle } from '../lib/title';
import { useApi } from '../lib/useApi';

const REASON_TEXT: Record<string, string> = {
  fewer_than_12_annual_observations: 'fewer than 12 annual observations',
  gaps_in_annual_series: 'gaps in the annual series',
  non_annual_periods_present: 'non-annual periods present (3-year windows are overlapping)',
  mixed_indicator_versions: 'more than one indicator version in the series',
};

const DECISIONS: [string, string, string][] = [
  ['promoted', 'Promoted', 'beat the naive baseline on MAE and most folds'],
  ['rejected', 'Rejected', 'backtested; did not beat the naive baseline'],
  ['ineligible', 'Ineligible', 'too short, gapped, overlapping or mixed-version series'],
];

export function ForecastPage() {
  const { indicators, byId, loading } = useLookups();
  const [decision, setDecision] = useParam('decision', 'promoted');
  const [indicatorParam, setIndicatorParam] = useParam('ind', '');
  const options = indicatorOptions(indicators);
  const indicatorId =
    preferredIndicator(options, indicatorParam, byId, 'E92000001') || (options[0]?.value ?? '');
  const [selected, setSelected] = useState<string | null>(null);
  useDocumentTitle('Forecast evaluation');
  const list = useApi<ForecastListResponse>(
    keyOf('/forecasts', { limit: 100, decision, indicator_id: indicatorId || undefined }),
    '/forecasts',
    { limit: 100, decision, indicator_id: indicatorId || undefined },
  );
  const all = useApi<ForecastListResponse>('/forecasts?limit=1', '/forecasts', { limit: 1 });
  const run = list.data?.runs.find((r) => r.run_id === selected) ?? list.data?.runs[0] ?? null;
  const runMeta = run ? (byId.get(run.indicator_id) ?? null) : null;
  const summary = all.data?.summary;

  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>Forecast evaluation</h1>
        <p>
          One-year-ahead exploratory forecasts that exist only if they earn it: each annual series
          is backtested on an expanding window against a naive baseline, and the trend forecast is
          published only when it beats the baseline on error and wins most folds. Everything else is
          reported as rejected or ineligible.
        </p>
      </div>
      <form
        className="card cluster"
        onSubmit={(e) => e.preventDefault()}
        aria-label="Filter forecast runs"
      >
        <Field label="Indicator" htmlFor="fc-indicator">
          <Select
            id="fc-indicator"
            value={indicatorId}
            options={options}
            onChange={(v) => {
              setIndicatorParam(v);
              setSelected(null);
            }}
          />
        </Field>
        <Field
          label="Decision"
          htmlFor="fc-decision"
          hint="Promoted = published; rejected = evaluated and failed the rule; ineligible = never evaluated."
        >
          <Select
            id="fc-decision"
            value={decision}
            options={DECISIONS.map(([value, label]) => ({ value, label }))}
            onChange={(v) => {
              setDecision(v);
              setSelected(null);
            }}
          />
        </Field>
        <CsvLink href={csvUrl('/exports/forecasts.csv', { decision })}>CSV</CsvLink>
      </form>
      {loading || !all.data ? (
        all.error ? (
          <ErrorState error={all.error} onRetry={all.retry} />
        ) : (
          <Loading label="Loading forecast evaluations" />
        )
      ) : (
        <>
          <div
            className="section grid"
            style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}
          >
            {DECISIONS.map(([d, label, hint]) => (
              <Kpi
                key={d}
                value={formatNumber(summary?.by_decision[d] ?? 0)}
                label={
                  <span>
                    <Badge status={d}>{statusLabel(label)}</Badge> series
                  </span>
                }
                hint={hint}
              />
            ))}
            <Kpi
              value={formatNumber(summary?.total_runs ?? 0)}
              label="Series evaluated"
              hint={`method ${all.data.method_version}`}
            />
          </div>
          <p className="notice neutral">{all.data.rule}</p>
          {list.error ? (
            <ErrorState error={list.error} onRetry={list.retry} />
          ) : !list.data ? (
            <Loading />
          ) : list.data.runs.length === 0 ? (
            <Empty title="No runs for this filter">Try another decision or indicator.</Empty>
          ) : (
            <>
              <Section
                title={`Runs · ${statusLabel(decision)}`}
                actions={<span className="small muted">{list.data.runs.length} shown</span>}
              >
                <DataTable
                  caption={`Forecast runs with decision ${decision}`}
                  columns={[
                    {
                      key: 'indicator',
                      header: 'Indicator',
                      render: (r: ForecastRunFull) => (
                        <button
                          type="button"
                          className="btn ghost btn-sm"
                          onClick={() => setSelected(r.run_id)}
                          aria-pressed={run?.run_id === r.run_id}
                        >
                          {byId.get(r.indicator_id)?.short_name ?? r.indicator_id}
                        </button>
                      ),
                      sortValue: (r) => byId.get(r.indicator_id)?.short_name ?? r.indicator_id,
                    },
                    {
                      key: 'area',
                      header: 'Area',
                      render: (r) => r.geo_code,
                      sortValue: (r) => r.geo_code,
                    },
                    {
                      key: 'series',
                      header: 'Series (sex | age | window)',
                      render: (r) => r.series_key,
                    },
                    {
                      key: 'mae',
                      header: 'MAE naive → drift',
                      numeric: true,
                      render: (r) =>
                        r.baseline_mae != null
                          ? `${formatDecimal(r.baseline_mae, 4)} → ${formatDecimal(r.candidate_mae, 4)}`
                          : '–',
                      sortValue: (r) => r.candidate_mae,
                    },
                    {
                      key: 'target',
                      header: 'Target year',
                      numeric: true,
                      render: (r) => r.forecast?.target_year ?? '–',
                      sortValue: (r) => r.forecast?.target_year,
                    },
                    {
                      key: 'when',
                      header: 'Generated',
                      render: (r) => formatDateTime(r.generated_at),
                      sortValue: (r) => r.generated_at,
                    },
                  ]}
                  rows={list.data.runs}
                  rowKey={(r) => r.run_id}
                  maxHeight="440px"
                />
              </Section>
              <div className="grid-2 section">
                {run ? <RunDetail run={run} /> : null}
                {runMeta ? <IndicatorCard indicator={runMeta} /> : null}
              </div>
            </>
          )}
        </>
      )}
    </main>
  );
}

function RunDetail({ run }: { run: ForecastRunFull }) {
  const folds = run.folds ?? [];
  const driftWins = folds.filter((f) => f.abs_error_drift < f.abs_error_naive).length;
  const eligible = run.eligibility.eligible;
  return (
    <Section
      title="Selected run"
      actions={<Badge status={run.decision}>{statusLabel(run.decision)}</Badge>}
    >
      <dl className="dl">
        <dt>Series</dt>
        <dd>
          <span className="mono xs">{run.indicator_id}</span> · {run.geo_code} · {run.series_key}
        </dd>
        <dt>Eligibility</dt>
        <dd>
          {eligible
            ? `eligible (${run.eligibility.n_observations} annual observations, ${run.eligibility.first_year}–${run.eligibility.last_year})`
            : `ineligible: ${run.eligibility.reasons.map((r) => REASON_TEXT[r] ?? r).join('; ') || 'see reasons'}`}
        </dd>
        <dt>Rule</dt>
        <dd>
          promote only if drift MAE &lt; naive MAE on the aggregate test window and it wins the
          majority of folds. This run:{' '}
          {folds.length
            ? `${driftWins} of ${folds.length} folds won; aggregate MAE naive ${formatDecimal(run.baseline_metrics.mae, 4)} vs drift ${formatDecimal(run.candidate_metrics.mae, 4)}.`
            : 'no backtest (ineligible).'}
        </dd>
        {run.forecast ? (
          <>
            <dt>Next-year point forecasts ({run.forecast.target_year})</dt>
            <dd>
              naive (last value carried forward) {formatDecimal(run.forecast.naive)} · drift{' '}
              {formatDecimal(run.forecast.drift)}. {run.forecast.interval_note}
            </dd>
          </>
        ) : null}
        <dt>Leakage checks</dt>
        <dd>
          {Object.entries(run.leakage_checks ?? {})
            .map(([k, v]) => `${k}: ${String(v)}`)
            .join(' · ')}
        </dd>
      </dl>
      {folds.length ? (
        <ScrollRegion label="Rolling-origin backtest folds">
          <table className="table">
            <caption>
              Rolling-origin backtest: each fold trains only on years before its test year
            </caption>
            <thead>
              <tr>
                <th scope="col">Test year</th>
                <th scope="col" className="num">
                  Actual
                </th>
                <th scope="col" className="num">
                  Naive
                </th>
                <th scope="col" className="num">
                  Drift
                </th>
                <th scope="col" className="num">
                  |error| naive
                </th>
                <th scope="col" className="num">
                  |error| drift
                </th>
                <th scope="col">Training window</th>
              </tr>
            </thead>
            <tbody>
              {folds.map((f) => (
                <tr key={f.test_year}>
                  <td>{f.test_year}</td>
                  <td className="num">{formatDecimal(f.actual)}</td>
                  <td className="num">{formatDecimal(f.naive)}</td>
                  <td className="num">{formatDecimal(f.drift)}</td>
                  <td className="num">{formatDecimal(f.abs_error_naive)}</td>
                  <td className="num">{formatDecimal(f.abs_error_drift)}</td>
                  <td className="xs">
                    {f.train_window[0]}–{f.train_window[1]} (n={f.train_size})
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      ) : null}
      <Notice tone="warn">
        Exploratory and non-clinical. A promoted forecast is a statistical extrapolation, not an
        official projection. No prediction interval is produced because no validated calibration
        method is available.
      </Notice>
    </Section>
  );
}
