import { Link } from 'react-router-dom';
import { useMemo } from 'react';
import { csvUrl } from '../api/client';
import type { CompareResponse, CoverageStatOut } from '../api/types';
import { RankBarChart } from '../components/charts/BarChart';
import { IndicatorCard } from '../components/IndicatorCard';
import { Badge, CsvLink, Kpi, Notice, Section, Warnings } from '../components/ui/Primitives';
import { DataTable } from '../components/ui/DataTable';
import { Field, Select } from '../components/ui/Select';
import { Empty, ErrorState, Loading } from '../components/ui/State';
import { NATION_LABEL, formatDecimal, formatNumber, statusLabel } from '../lib/format';
import { indicatorOptions, preferredIndicator, useLookups } from '../lib/lookups';
import { keyOf, useParam } from '../lib/params';
import { useDocumentTitle } from '../lib/title';
import { useApi } from '../lib/useApi';

const NATIONS = ['E92000001', 'W92000004', 'S92000003', 'N92000002'];

export function ComparePage() {
  const { indicators, byId, loading: catalogueLoading, error: catalogueError } = useLookups();
  const [nation, setNation] = useParam('nation', 'E92000001');
  const [indicatorParam, setIndicatorParam] = useParam('ind', '');
  const options = useMemo(
    () => indicatorOptions(indicators, (i) => i.nation_scope === nation),
    [indicators, nation],
  );
  const indicatorId = preferredIndicator(options, indicatorParam, byId, nation);
  const indicator = byId.get(indicatorId) ?? null;
  const coverageRows = indicator?.coverage ?? [];
  const [periodParam, setPeriod] = useParam('period', '');
  const [rangeParam, setRange] = useParam('range', '');
  const defaultCoverage = coverageRows[0] ?? null;
  const period = periodParam
    ? Number(periodParam)
    : (defaultCoverage?.last_period_start ?? new Date().getFullYear() - 1);
  const range = rangeParam ? Number(rangeParam) : (defaultCoverage?.period_range_years ?? 1);
  useDocumentTitle(`Compare · ${indicator?.short_name ?? 'areas'}`);

  const cov = useApi<CoverageStatOut[]>(
    indicator ? keyOf(`/indicators/${encodeURIComponent(indicatorId)}/coverage`) : null,
    `/indicators/${encodeURIComponent(indicatorId)}/coverage`,
  );
  const compare = useApi<CompareResponse>(
    indicator
      ? keyOf('/compare', {
          indicator_id: indicatorId,
          period_start: period,
          period_range: range,
          nation,
        })
      : null,
    '/compare',
    { indicator_id: indicatorId, period_start: period, period_range: range, nation },
  );
  const stats = compare.data?.statistics;
  const unit = compare.data?.unit ?? indicator?.unit ?? null;

  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>Compare areas</h1>
        <p>
          Every upper-tier area with data for one period, ranked high-to-low, with quartiles,
          confidence intervals and source flags.
        </p>
      </div>
      <form
        className="card cluster"
        onSubmit={(e) => e.preventDefault()}
        aria-label="Choose what to compare"
      >
        <Field label="Nation" htmlFor="compare-nation">
          <Select
            id="compare-nation"
            value={nation}
            options={NATIONS.map((c) => ({ value: c, label: NATION_LABEL[c] }))}
            onChange={(v) => {
              setNation(v);
              setIndicatorParam('');
            }}
          />
        </Field>
        <Field
          label="Indicator"
          htmlFor="compare-indicator"
          hint={indicator ? `${indicator.indicator_id} · version ${indicator.version}` : undefined}
        >
          <Select
            id="compare-indicator"
            value={indicatorId}
            options={options}
            onChange={(v) => {
              setIndicatorParam(v);
              setPeriod('');
              setRange('');
            }}
          />
        </Field>
        <Field
          label="Period (start year)"
          htmlFor="compare-period"
          hint={`${range > 1 ? `${range}-year window` : 'single year'}`}
        >
          <input
            id="compare-period"
            className="input"
            type="number"
            inputMode="numeric"
            min={1900}
            max={2100}
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
          />
        </Field>
        <Field label="Window" htmlFor="compare-range">
          <Select
            id="compare-range"
            value={String(range)}
            options={[
              { value: '1', label: '1 year' },
              { value: '3', label: '3 years' },
              { value: '5', label: '5 years' },
            ]}
            onChange={(v) => setRange(v === '1' ? '' : v)}
          />
        </Field>
      </form>
      {catalogueError ? <ErrorState error={catalogueError} /> : null}
      {catalogueLoading ? (
        <Loading label="Loading indicators" />
      ) : !indicator ? (
        <Empty title="No indicators for this nation yet">
          {NATION_LABEL[nation]} has register coverage only or no ingested indicators.
        </Empty>
      ) : (
        <>
          {cov.data?.length ? (
            <p className="small muted">
              Available periods:{' '}
              {cov.data
                .filter((c) => c.period_range_years === range)
                .map((c) => `${c.first_period_start}–${c.last_period_start}`)
                .join(', ') || 'none for this window'}
              .
            </p>
          ) : null}
          {compare.error ? (
            compare.error instanceof Error &&
            'code' in compare.error &&
            (compare.error as { code?: string }).code === 'NOT_FOUND' ? (
              <Notice tone="warn" label="No data for this period.">
                There are no observations for {indicator.name} starting in {period} with a {range}
                -year window. Choose a period from the available list above.
              </Notice>
            ) : (
              <ErrorState error={compare.error} onRetry={compare.retry} />
            )
          ) : !compare.data ? (
            <Loading label="Loading the comparison" />
          ) : (
            <>
              <div
                className="section grid"
                style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))' }}
              >
                <Kpi value={formatDecimal(stats?.median)} label={`Median (${unit ?? ''})`} />
                <Kpi
                  value={
                    stats?.q1 != null && stats?.q3 != null
                      ? `${formatDecimal(stats.q1)} – ${formatDecimal(stats.q3)}`
                      : '–'
                  }
                  label="Quartiles (Q1 – Q3)"
                />
                <Kpi
                  value={stats ? formatNumber(stats.n) : '–'}
                  label="Areas with a value"
                  hint={`of ${compare.data.n_areas}`}
                />
                <Kpi value={formatNumber(compare.data.coverage.n_suppressed)} label="Suppressed" />
                <Kpi
                  value={formatNumber(
                    compare.data.coverage.n_missing + compare.data.coverage.n_not_published,
                  )}
                  label="Missing / not published"
                />
              </div>
              <div className="grid-2 section">
                <Section
                  title={`${indicator.short_name ?? indicator.name} · ${period}${range > 1 ? `–${period + range - 1}` : ''}`}
                  actions={
                    <CsvLink
                      href={csvUrl('/exports/comparison.csv', {
                        indicator_id: indicatorId,
                        period_start: period,
                        period_range: range,
                        nation,
                      })}
                    >
                      CSV
                    </CsvLink>
                  }
                >
                  <RankBarChart
                    title="Areas ranked by value"
                    summary={`${compare.data.n_areas} areas; median ${formatDecimal(stats?.median)} ${unit ?? ''}; highest ${compare.data.areas.find((a) => a.rank_high_to_low === 1)?.geo_name}, lowest ${[...compare.data.areas].reverse().find((a) => a.value != null)?.geo_name}.`}
                    unit={unit}
                    benchmark={stats?.median}
                    benchmarkLabel="median"
                    height={Math.max(320, Math.min(900, compare.data.areas.length * 22 + 80))}
                    data={compare.data.areas.map((a) => ({
                      key: a.geo_code,
                      label: a.geo_name,
                      value: a.value ?? 0,
                      status: a.status,
                      muted: a.value == null,
                    }))}
                    table={
                      <DataTable
                        caption={`${indicator.name} by area, ${period}`}
                        columns={[
                          {
                            key: 'rank',
                            header: 'Rank',
                            numeric: true,
                            render: (a) => a.rank_high_to_low ?? '–',
                            sortValue: (a) => a.rank_high_to_low ?? null,
                          },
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
                            render: (a) => formatDecimal(a.value),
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
                              ) : a.is_proxy ? (
                                <Badge status="info">proxy / combined</Badge>
                              ) : null,
                          },
                          { key: 'note', header: 'Source note', render: (a) => a.value_note ?? '' },
                        ]}
                        rows={compare.data.areas}
                        rowKey={(a) => a.geo_code}
                      />
                    }
                  />
                  <Warnings items={compare.data.warnings} />
                </Section>
                <div className="stack-5">
                  <IndicatorCard indicator={compare.data.indicator} />
                  <Section title="How to read this">
                    <ul className="warnings">
                      <li>
                        Rank is high-to-low by value and says nothing about which direction is
                        better.
                      </li>
                      <li>Combined-area proxies are shown but not ranked.</li>
                      <li>
                        Suppressed, missing and not-published values are excluded from the
                        statistics and never treated as zero.
                      </li>
                      <li>
                        Quartiles use linear interpolation between order statistics (Hyndman &amp;
                        Fan type 7).
                      </li>
                    </ul>
                    <p className="xs muted">
                      Method version {stats?.method_version}. <Link to="/methods">Methods →</Link>
                    </p>
                  </Section>
                </div>
              </div>
            </>
          )}
        </>
      )}
    </main>
  );
}
