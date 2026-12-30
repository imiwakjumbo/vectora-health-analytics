import { useState } from 'react';
import type { InternationalResponse, TrendPoint } from '../api/types';
import { TrendTable } from '../components/charts/tables';
import { TrendLineChart } from '../components/charts/TrendLineChart';
import { CsvLink, Notice, Section } from '../components/ui/Primitives';
import { DataTable } from '../components/ui/DataTable';
import { Field, Select } from '../components/ui/Select';
import { ErrorState, Loading } from '../components/ui/State';
import { formatDecimal, formatNumber } from '../lib/format';
import { useLookups } from '../lib/lookups';
import { keyOf, useParam } from '../lib/params';
import { useDocumentTitle } from '../lib/title';
import { useApi } from '../lib/useApi';

const WB = [
  'WB_WDI:SP.DYN.LE00.IN',
  'WB_WDI:SP.DYN.LE00.FE.IN',
  'WB_WDI:SP.DYN.LE00.MA.IN',
  'WB_WDI:SH.XPD.CHEX.GD.ZS',
  'WB_WDI:SP.POP.TOTL',
];
const DEFAULT_COUNTRIES = ['GBR', 'USA', 'DEU', 'FRA', 'NLD', 'SWE', 'JPN'];
const MAX = 8;

function toPoints(series: { year: number; value: number | null; status: string }[]): TrendPoint[] {
  return series.map((p) => ({
    period_start_year: p.year,
    period_end_year: p.year,
    period_label: String(p.year),
    value: p.value,
    lower_ci_95: null,
    upper_ci_95: null,
    status: p.status,
    value_note: null,
    is_provisional: false,
    is_proxy: false,
    count: null,
    denominator: null,
  }));
}

export function InternationalPage() {
  const { indicators } = useLookups();
  const [indicatorParam, setIndicatorParam] = useParam('ind', WB[0]);
  const [countriesParam, setCountries] = useParam('countries', DEFAULT_COUNTRIES.join(','));
  const [yearFromParam] = useParam('from', '');
  const yearFrom = yearFromParam ? Number(yearFromParam) : undefined;
  const indicatorId = WB.includes(indicatorParam) ? indicatorParam : WB[0];
  const countries = (
    countriesParam
      .split(',')
      .map((c) => c.trim())
      .filter(Boolean).length
      ? countriesParam
          .split(',')
          .map((c) => c.trim())
          .filter(Boolean)
      : DEFAULT_COUNTRIES
  ).slice(0, MAX);
  useDocumentTitle('International context');
  const data = useApi<InternationalResponse>(
    keyOf('/international', { indicator_id: indicatorId, year_from: yearFrom }),
    '/international',
    { indicator_id: indicatorId, year_from: yearFrom },
  );
  const [picked, setPicked] = useState('');
  const panel = data.data;

  const labels: Record<string, string> = {
    'WB_WDI:SP.DYN.LE00.IN': 'Life expectancy at birth, total (years)',
    'WB_WDI:SP.DYN.LE00.FE.IN': 'Life expectancy at birth, female (years)',
    'WB_WDI:SP.DYN.LE00.MA.IN': 'Life expectancy at birth, male (years)',
    'WB_WDI:SH.XPD.CHEX.GD.ZS': 'Current health expenditure (% of GDP)',
    'WB_WDI:SP.POP.TOTL': 'Population, total',
  };
  void indicators;

  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>International context</h1>
        <p>
          World Bank national indicators for the United Kingdom and comparator countries. These are
          national measurements: they sit beside UK local-authority series, never in the same chart
          or statistic.
        </p>
      </div>
      <Notice tone="warn" label="Not comparable with UK local series.">
        National aggregates use different definitions, sources and boundary conventions from the
        England, Wales and Scotland local-authority data elsewhere in VECTORA.
      </Notice>
      <form
        className="card cluster"
        onSubmit={(e) => e.preventDefault()}
        aria-label="Choose indicator and countries"
      >
        <Field label="World Bank indicator" htmlFor="wb-indicator">
          <Select
            id="wb-indicator"
            value={indicatorId}
            options={WB.map((w) => ({
              value: w,
              label: labels[w] ?? w,
              group: 'World Bank WDI (CC BY 4.0)',
            }))}
            onChange={setIndicatorParam}
          />
        </Field>
        <Field label="Year from" htmlFor="wb-from" hint="Leave blank for the full 2000–2024 panel">
          <input
            id="wb-from"
            className="input"
            type="number"
            min={1960}
            max={2100}
            value={yearFrom ?? ''}
            onChange={(e) => setPicked(e.target.value)}
          />
        </Field>
        <button type="button" className="btn secondary" onClick={() => setCountries(picked)}>
          Apply year from
        </button>
      </form>
      {data.error ? (
        <ErrorState error={data.error} onRetry={data.retry} />
      ) : !panel ? (
        <Loading label="Loading the international panel" />
      ) : (
        <>
          <Section
            title={`${panel.indicator.name} (${panel.indicator.unit ?? 'index'})`}
            actions={
              <CsvLink
                href={`/api/v1/exports/observations.csv?indicator_id=${encodeURIComponent(indicatorId)}`}
              >
                CSV
              </CsvLink>
            }
          >
            <TrendLineChart
              title="National series"
              summary={`World Bank ${panel.indicator.name} for ${countries.length} countries, ${panel.latest_year_with_data ? `latest data ${panel.latest_year_with_data}` : 'no data'}.`}
              series={countries
                .filter((c) => panel.series[c])
                .map((c) => ({
                  key: c,
                  label: panel.names[c] ?? c,
                  points: toPoints(panel.series[c]),
                }))}
              unit={panel.indicator.unit}
              height={420}
              table={
                <div className="stack">
                  {countries
                    .filter((c) => panel.series[c])
                    .map((c) => (
                      <TrendTable
                        key={c}
                        points={toPoints(panel.series[c])}
                        unit={panel.indicator.unit}
                        caption={`${panel.names[c] ?? c}: values by year`}
                      />
                    ))}
                </div>
              }
            />
            <p className="small muted">{panel.attribution}</p>
            <ul className="warnings">
              {panel.warnings.map((w) => (
                <li key={w}>{w}</li>
              ))}
            </ul>
          </Section>
          <Section title={`Latest values · ${panel.latest_year_with_data ?? 'no data'}`}>
            <DataTable
              caption="Latest available value per country"
              columns={[
                {
                  key: 'country',
                  header: 'Country',
                  render: (v) => v.geo_name ?? v.geo_code,
                  sortValue: (v) => v.geo_name ?? v.geo_code,
                },
                {
                  key: 'code',
                  header: 'ISO3',
                  render: (v) => <span className="mono">{v.geo_code}</span>,
                },
                {
                  key: 'value',
                  header: `Value (${panel.indicator.unit ?? ''})`,
                  numeric: true,
                  render: (v) => formatDecimal(v.value),
                  sortValue: (v) => v.value,
                },
              ]}
              rows={[...panel.latest_values].sort((a, b) => (b.value ?? -1) - (a.value ?? -1))}
              rowKey={(v) => v.geo_code}
            />
            <p className="xs muted">
              {formatNumber(panel.latest_values.length)} countries in the panel.
            </p>
          </Section>
        </>
      )}
    </main>
  );
}
