import { Link } from 'react-router-dom';
import { useMemo, useState } from 'react';
import { csvUrl } from '../api/client';
import type { CompareResponse, TrendResponse } from '../api/types';
import { RankBarChart } from '../components/charts/BarChart';
import { TrendTable } from '../components/charts/tables';
import { TrendLineChart } from '../components/charts/TrendLineChart';
import { IndicatorCard } from '../components/IndicatorCard';
import { Badge, CsvLink, Section } from '../components/ui/Primitives';
import { DataTable } from '../components/ui/DataTable';
import { Field, Select } from '../components/ui/Select';
import { Empty, ErrorState, Loading } from '../components/ui/State';
import { NATION_LABEL, formatDecimal, formatNumber, formatValue, statusLabel } from '../lib/format';
import { indicatorOptions, preferredIndicator, useLookups } from '../lib/lookups';
import { keyOf, useParam } from '../lib/params';
import { useDocumentTitle } from '../lib/title';
import { useApi } from '../lib/useApi';

const NATIONS = ['E92000001', 'W92000004', 'S92000003', 'N92000002'];

export function ExplorePage() {
  const { indicators, byId, loading: catalogueLoading, error: catalogueError } = useLookups();
  const [indicatorParam, setIndicatorParam] = useParam('ind', '');
  const [nation, setNation] = useParam('nation', 'E92000001');
  // nation drives the catalogue; an indicator outside the selected nation falls back to that nation's first
  const options = useMemo(
    () => indicatorOptions(indicators, (i) => i.nation_scope === nation),
    [indicators, nation],
  );
  const indicatorId = preferredIndicator(options, indicatorParam, byId, nation);
  const indicator = byId.get(indicatorId) ?? null;
  useDocumentTitle(`Explore · ${indicator?.short_name ?? indicator?.name ?? 'indicator'}`);
  const scoped = nation;
  const coverage = indicator?.coverage?.[0] ?? null;
  const period = coverage?.last_period_start ?? null;
  const range = coverage?.period_range_years ?? 1;
  const compare = useApi<CompareResponse>(
    indicator && period
      ? keyOf('/compare', {
          indicator_id: indicatorId,
          period_start: period,
          period_range: range,
          nation: scoped,
        })
      : null,
    '/compare',
    { indicator_id: indicatorId, period_start: period ?? 0, period_range: range, nation: scoped },
  );
  const firstGeo = compare.data?.areas[0]?.geo_code ?? null;
  const trend = useApi<TrendResponse>(
    firstGeo
      ? keyOf('/trends', { indicator_id: indicatorId, geo_code: firstGeo, period_range: range })
      : null,
    '/trends',
    { indicator_id: indicatorId, geo_code: firstGeo ?? '', period_range: range },
  );
  const valid = Boolean(byId.get(indicatorId));
  const unit = compare.data?.unit ?? indicator?.unit ?? null;
  const [slice, setSlice] = useState<'top' | 'bottom' | 'all'>('top');
  const shown = useMemo(() => {
    const areas = compare.data?.areas ?? [];
    if (slice === 'top') return areas.slice(0, 15);
    if (slice === 'bottom') return areas.slice(-15).reverse();
    return areas;
  }, [compare.data, slice]);

  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>Explore an indicator</h1>
        <p>
          Definitions, coverage and the latest area ranking. Every figure carries its status and
          provenance.
        </p>
      </div>
      <form
        className="card cluster"
        onSubmit={(e) => e.preventDefault()}
        aria-label="Choose indicator and nation"
      >
        <Field
          label="Indicator"
          htmlFor="explore-indicator"
          hint={
            indicator ? `${indicator.indicator_id} · version ${indicator.version}` : 'Source: code'
          }
        >
          <Select
            id="explore-indicator"
            value={valid ? indicatorId : ''}
            options={options}
            invalid={!valid && !catalogueLoading}
            onChange={(v) => setIndicatorParam(v)}
          />
        </Field>
        <Field
          label="Nation"
          htmlFor="explore-nation"
          hint="Sources are nation-specific; England has the deepest coverage."
        >
          <Select
            id="explore-nation"
            value={scoped}
            options={NATIONS.map((c) => ({ value: c, label: NATION_LABEL[c] }))}
            onChange={(v) => {
              setNation(v);
              setIndicatorParam('');
            }}
          />
        </Field>
      </form>
      {catalogueError ? <ErrorState error={catalogueError} /> : null}
      {catalogueLoading ? (
        <Loading label="Loading indicators" />
      ) : !valid ? (
        <Empty title="Choose an indicator">
          {options.length
            ? 'Pick an indicator from the list above.'
            : `No indicators are ingested for ${NATION_LABEL[scoped ?? ''] ?? ''} yet.`}
        </Empty>
      ) : (
        <>
          <div className="section">
            <IndicatorCard indicator={indicator} />
          </div>
          {compare.error ? (
            <ErrorState error={compare.error} onRetry={compare.retry} />
          ) : !compare.data ? (
            <Loading label="Loading the area ranking" />
          ) : (
            <div className="grid-2 section">
              <Section
                title={`Area ranking · ${period}${range > 1 ? `–${Number(period) + range - 1}` : ''}`}
                actions={
                  <CsvLink
                    href={csvUrl('/exports/comparison.csv', {
                      indicator_id: indicatorId,
                      period_start: period ?? 0,
                      period_range: range,
                      nation: scoped,
                    })}
                  >
                    CSV
                  </CsvLink>
                }
              >
                <RankBarChart
                  title={indicator?.short_name ?? indicator?.name ?? ''}
                  summary={`Bar chart of ${shown.length} of ${compare.data.n_areas} areas ranked by value for ${period}; median ${formatDecimal(compare.data.statistics.median)} ${unit ?? ''}.`}
                  unit={unit}
                  benchmark={compare.data.statistics.median}
                  benchmarkLabel="median"
                  height={Math.max(260, Math.min(900, shown.length * 24 + 80))}
                  data={shown.map((a) => ({
                    key: a.geo_code,
                    label: a.geo_name,
                    value: a.value ?? 0,
                    status: a.status,
                  }))}
                  table={
                    <DataTable
                      caption={`${indicator?.name} by area, ${period}`}
                      columns={[
                        {
                          key: 'area',
                          header: 'Area',
                          render: (a) => (
                            <Link
                              to={`/trends?ind=${encodeURIComponent(indicatorId)}&geo=${encodeURIComponent(a.geo_code)}`}
                            >
                              {a.geo_name}
                            </Link>
                          ),
                          sortValue: (a) => a.geo_name,
                        },
                        {
                          key: 'value',
                          header: `Value (${unit ?? ''})`,
                          numeric: true,
                          render: (a) => formatValue(a.value, unit),
                          sortValue: (a) => a.value,
                        },
                        {
                          key: 'ci',
                          header: '95% CI',
                          render: (a) =>
                            a.lower_ci_95 != null && a.upper_ci_95 != null
                              ? `${formatDecimal(a.lower_ci_95)} – ${formatDecimal(a.upper_ci_95)}`
                              : '–',
                        },
                        {
                          key: 'status',
                          header: 'Status',
                          render: (a) => <Badge status={a.status}>{statusLabel(a.status)}</Badge>,
                          sortValue: (a) => a.status,
                        },
                        {
                          key: 'flags',
                          header: 'Flags',
                          render: (a) =>
                            a.is_provisional ? (
                              <Badge status="suppressed">provisional</Badge>
                            ) : null,
                        },
                      ]}
                      rows={compare.data.areas}
                      rowKey={(a) => a.geo_code}
                    />
                  }
                />
                <div className="segmented" role="group" aria-label="Areas shown in the chart">
                  {(
                    [
                      ['top', 'Top 15'],
                      ['bottom', 'Bottom 15'],
                      ['all', 'All areas'],
                    ] as const
                  ).map(([k, label]) => (
                    <button
                      key={k}
                      type="button"
                      aria-pressed={slice === k}
                      onClick={() => setSlice(k)}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </Section>
              <div className="stack-5">
                <Section title="Summary for this period">
                  <dl className="dl">
                    <dt>Areas with a value</dt>
                    <dd>
                      {formatNumber(compare.data.coverage.n_observed)} of {compare.data.n_areas}
                    </dd>
                    <dt>Suppressed / missing</dt>
                    <dd>
                      {compare.data.coverage.n_suppressed} / {compare.data.coverage.n_missing}
                    </dd>
                    <dt>Median (IQR)</dt>
                    <dd>
                      {formatDecimal(compare.data.statistics.median)} (
                      {formatDecimal(compare.data.statistics.q1)} –{' '}
                      {formatDecimal(compare.data.statistics.q3)})
                    </dd>
                    <dt>Range</dt>
                    <dd>
                      {formatDecimal(compare.data.statistics.min)} –{' '}
                      {formatDecimal(compare.data.statistics.max)}
                    </dd>
                  </dl>
                  <p>
                    <Link
                      className="btn secondary btn-sm"
                      to={`/compare?ind=${encodeURIComponent(indicatorId)}&period=${period}&nation=${scoped}`}
                    >
                      Open full comparison
                    </Link>
                  </p>
                  <p className="xs muted">
                    Ranking is high-to-low by value and says nothing about which is better.
                  </p>
                </Section>
                {trend.error ? (
                  <ErrorState error={trend.error} />
                ) : !trend.data ? (
                  <Loading />
                ) : (
                  <TrendLineChart
                    title={`Trend · ${trend.data.geography.geo_name}`}
                    summary={`Time series for ${trend.data.geography.geo_name}, ${trend.data.statistics.first?.period_start_year ?? ''}–${trend.data.statistics.last?.period_start_year ?? ''}, ${trend.data.statistics.n_observed} observed points.`}
                    series={[
                      {
                        key: 'area',
                        label: trend.data.geography.geo_name,
                        points: trend.data.points,
                      },
                    ]}
                    unit={trend.data.unit}
                    height={260}
                    table={<TrendTable points={trend.data.points} unit={trend.data.unit} />}
                  />
                )}
              </div>
            </div>
          )}
        </>
      )}
    </main>
  );
}
