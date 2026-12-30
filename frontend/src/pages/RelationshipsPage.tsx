import { useMemo } from 'react';
import { csvUrl } from '../api/client';
import { ApiError } from '../api/client';
import type { AssociationResponse } from '../api/types';
import { ScatterPlot } from '../components/charts/ScatterChart';
import { IndicatorCard } from '../components/IndicatorCard';
import { CsvLink, Kpi, Notice, Section, Warnings } from '../components/ui/Primitives';
import { DataTable } from '../components/ui/DataTable';
import { Field, Select } from '../components/ui/Select';
import { Empty, ErrorState, Loading } from '../components/ui/State';
import { formatDecimal, formatP } from '../lib/format';
import { indicatorOptions, useLookups } from '../lib/lookups';
import { keyOf, useParam } from '../lib/params';
import { useDocumentTitle } from '../lib/title';
import { useApi } from '../lib/useApi';

export function RelationshipsPage() {
  const { indicators, byId, loading, error: catalogueError } = useLookups();
  const [xParam, setX] = useParam('x', '');
  const [yParam, setY] = useParam('y', '');
  const [periodParam, setPeriod] = useParam('period', '2023');
  const [rangeParam, setRange] = useParam('range', '');
  const england = useMemo(
    () =>
      indicatorOptions(
        indicators,
        (i) => i.nation_scope === 'E92000001' && !i.indicator_id.startsWith('WB_WDI'),
      ),
    [indicators],
  );
  const x = byId.get(xParam)
    ? xParam
    : (england.find((o) => o.value === 'OHID_FINGERTIPS:40401')?.value ?? england[0]?.value ?? '');
  const y = byId.get(yParam)
    ? yParam
    : (england.find((o) => o.value === 'OHID_FINGERTIPS:93759')?.value ?? england[1]?.value ?? '');
  const range = rangeParam ? Number(rangeParam) : 1;
  const period = periodParam ? Number(periodParam) : 2023;
  useDocumentTitle('Relationships');
  const assoc = useApi<AssociationResponse>(
    x && y
      ? keyOf('/associations', {
          indicator_x: x,
          indicator_y: y,
          period_start: period,
          period_range: range,
          nation: 'E92000001',
        })
      : null,
    '/associations',
    {
      indicator_x: x,
      indicator_y: y,
      period_start: period,
      period_range: range,
      nation: 'E92000001',
    },
  );
  const stats = assoc.data?.statistics;

  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>Relationships between indicators</h1>
        <p>
          An exploratory, area-level association between two English indicators for one period,
          behind a comparability gate: nation, source type and period window must agree, otherwise
          nothing is computed. Correlation is not causation.
        </p>
      </div>
      <form
        className="card cluster"
        onSubmit={(e) => e.preventDefault()}
        aria-label="Choose two indicators"
      >
        <Field label="Indicator X" htmlFor="assoc-x">
          <Select id="assoc-x" value={x} options={england} onChange={setX} />
        </Field>
        <Field label="Indicator Y" htmlFor="assoc-y">
          <Select id="assoc-y" value={y} options={england} onChange={setY} />
        </Field>
        <Field label="Period (start year)" htmlFor="assoc-period">
          <input
            id="assoc-period"
            className="input"
            type="number"
            min={1900}
            max={2100}
            value={period}
            onChange={(e) => setPeriod(e.target.value)}
          />
        </Field>
        <Field label="Window" htmlFor="assoc-range">
          <Select
            id="assoc-range"
            value={String(range)}
            options={[
              { value: '1', label: '1 year' },
              { value: '3', label: '3 years' },
            ]}
            onChange={(v) => setRange(v === '1' ? '' : v)}
          />
        </Field>
        {x && y ? (
          <CsvLink
            href={csvUrl('/exports/association.csv', {
              indicator_x: x,
              indicator_y: y,
              period_start: period,
              period_range: range,
              nation: 'E92000001',
            })}
          >
            CSV
          </CsvLink>
        ) : null}
      </form>
      {catalogueError ? <ErrorState error={catalogueError} /> : null}
      {loading ? (
        <Loading label="Loading indicators" />
      ) : !england.length ? (
        <Empty title="No English indicators available" />
      ) : assoc.error ? (
        assoc.error instanceof ApiError && assoc.error.code === 'NOT_COMPARABLE' ? (
          <Notice tone="warn" label="Not comparable.">
            These indicators cannot be compared for this request:{' '}
            {Array.isArray((assoc.error.details as { reasons?: string[] } | null)?.reasons)
              ? (assoc.error.details as { reasons: string[] }).reasons.join('; ')
              : assoc.error.message}
            . Choose two indicators from the same nation and the same period window.
          </Notice>
        ) : (
          <ErrorState error={assoc.error} onRetry={assoc.retry} />
        )
      ) : !assoc.data ? (
        <Loading label="Computing the association" />
      ) : (
        <>
          <div
            className="section grid"
            style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))' }}
          >
            <Kpi
              value={stats?.pearson_r != null ? formatDecimal(stats.pearson_r) : '–'}
              label="Pearson r (p-value)"
              hint={formatP(stats?.pearson_p)}
            />
            <Kpi
              value={stats?.spearman_rho != null ? formatDecimal(stats.spearman_rho) : '–'}
              label="Spearman ρ (p-value)"
              hint={formatP(stats?.spearman_p)}
            />
            <Kpi
              value={formatDecimal(stats?.n_paired)}
              label="Paired areas"
              hint={`${assoc.data.n_x} with x, ${assoc.data.n_y} with y; ${stats?.n_unpaired_dropped ?? 0} unpaired dropped`}
            />
            <Kpi
              value={
                assoc.data.dimension_x.period_range_years === 1
                  ? '1 year'
                  : `${assoc.data.dimension_x.period_range_years} years`
              }
              label="Period window"
              hint={`starting ${assoc.data.period_start_year}`}
            />
          </div>
          <div className="grid-2 section">
            <Section
              title={`${assoc.data.x.short_name ?? assoc.data.x.name} vs ${assoc.data.y.short_name ?? assoc.data.y.name} · ${assoc.data.period_start_year}`}
            >
              <ScatterPlot
                title="Areas of England"
                summary={`Scatter of ${stats?.n_paired} areas; Pearson r ${formatDecimal(stats?.pearson_r)}, Spearman rho ${formatDecimal(stats?.spearman_rho)}.`}
                pairs={assoc.data.pairs}
                xUnit={assoc.data.x.unit}
                yUnit={assoc.data.y.unit}
                table={
                  <DataTable
                    caption="Paired values by area"
                    columns={[
                      {
                        key: 'area',
                        header: 'Area',
                        render: (p) => p.geo_name,
                        sortValue: (p) => p.geo_name,
                      },
                      {
                        key: 'x',
                        header: `x (${assoc.data.x.unit ?? ''})`,
                        numeric: true,
                        render: (p) => formatDecimal(p.x),
                        sortValue: (p) => p.x,
                      },
                      {
                        key: 'y',
                        header: `y (${assoc.data.y.unit ?? ''})`,
                        numeric: true,
                        render: (p) => formatDecimal(p.y),
                        sortValue: (p) => p.y,
                      },
                    ]}
                    rows={assoc.data.pairs}
                    rowKey={(p) => p.geo_code}
                  />
                }
              />
              <Warnings
                items={[...(stats?.warning ? [stats.warning] : []), ...(assoc.data.warnings ?? [])]}
              />
            </Section>
            <div className="stack-5">
              <IndicatorCard indicator={byId.get(assoc.data.x.indicator_id) ?? assoc.data.x} />
              <IndicatorCard indicator={byId.get(assoc.data.y.indicator_id) ?? assoc.data.y} />
            </div>
          </div>
        </>
      )}
    </main>
  );
}
