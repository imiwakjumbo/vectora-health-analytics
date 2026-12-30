import { useState } from 'react';
import { Link } from 'react-router-dom';
import { csvUrl } from '../api/client';
import type { MultiTrendResponse, TrendResponse } from '../api/types';
import { TrendTable } from '../components/charts/tables';
import { TrendLineChart } from '../components/charts/TrendLineChart';
import { IndicatorCard } from '../components/IndicatorCard';
import { CsvLink, Section, Warnings } from '../components/ui/Primitives';
import { Field, Select } from '../components/ui/Select';
import { Empty, ErrorState, Loading } from '../components/ui/State';
import {
  NATION_LABEL,
  formatDecimal,
  formatNumber,
  formatSigned,
  statusLabel,
} from '../lib/format';
import { indicatorOptions, preferredIndicator, useGeographies, useLookups } from '../lib/lookups';
import { keyOf, useParam, useSetParams } from '../lib/params';
import { useDocumentTitle } from '../lib/title';
import { useApi } from '../lib/useApi';

const NATIONS = ['E92000001', 'W92000004', 'S92000003', 'N92000002'];
const MAX_AREAS = 5;

export function TrendPage() {
  const { indicators, byId, loading: catalogueLoading, error: catalogueError } = useLookups();
  const [nation, setNation] = useParam('nation', 'E92000001');
  const [indicatorParam, setIndicatorParam] = useParam('ind', '');
  const options = indicators ? indicatorOptions(indicators, (i) => i.nation_scope === nation) : [];
  const indicatorId = preferredIndicator(options, indicatorParam, byId, nation);
  const indicator = byId.get(indicatorId) ?? null;
  const [geoParam, setGeoParam] = useParam('geo', '');
  const [rangeParam] = useParam('range', '');
  const range = rangeParam
    ? Number(rangeParam)
    : (indicator?.coverage?.[0]?.period_range_years ?? 1);
  const geographies = useGeographies(nation);
  const [search, setSearch] = useState('');
  const setParams = useSetParams();
  useDocumentTitle(`Trends · ${indicator?.short_name ?? 'areas'}`);
  const geoCodes = geoParam
    .split(',')
    .map((g) => g.trim())
    .filter(Boolean)
    .slice(0, MAX_AREAS);

  const multi = useApi<MultiTrendResponse>(
    indicator && geoCodes.length
      ? keyOf('/trends/multi', {
          indicator_id: indicatorId,
          geo_codes: geoCodes,
          period_range: range,
        })
      : null,
    '/trends/multi',
    { indicator_id: indicatorId, geo_codes: geoCodes, period_range: range },
  );
  const panel = multi.data;
  const matches = (geographies.data?.items ?? [])
    .filter(
      (g) =>
        !geoCodes.includes(g.geo_code) && g.geo_name.toLowerCase().includes(search.toLowerCase()),
    )
    .slice(0, 8);

  const addArea = (code: string) => {
    const next = [...geoCodes, code].slice(0, MAX_AREAS);
    setParams({ geo: next.join(',') });
    setSearch('');
  };

  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>Trends across areas</h1>
        <p>
          Up to {MAX_AREAS} areas on one chart. Gaps stay gaps: a missing or suppressed period
          breaks the line instead of being interpolated.
        </p>
      </div>
      <form
        className="card cluster"
        onSubmit={(e) => e.preventDefault()}
        aria-label="Choose indicator and areas"
      >
        <Field label="Nation" htmlFor="trend-nation">
          <Select
            id="trend-nation"
            value={nation}
            options={NATIONS.map((c) => ({ value: c, label: NATION_LABEL[c] }))}
            onChange={(v) => {
              setNation(v);
              setIndicatorParam('');
              setGeoParam('');
            }}
          />
        </Field>
        <Field
          label="Indicator"
          htmlFor="trend-indicator"
          hint={indicator ? `${indicator.indicator_id} · version ${indicator.version}` : undefined}
        >
          <Select
            id="trend-indicator"
            value={indicatorId}
            options={options}
            onChange={(v) => setIndicatorParam(v)}
          />
        </Field>
        <Field
          label="Add an area"
          htmlFor="trend-search"
          hint={`${geoCodes.length} of ${MAX_AREAS} selected`}
        >
          <input
            id="trend-search"
            className="input"
            type="search"
            list="trend-areas"
            placeholder={geographies.data?.items[0]?.geo_name ?? 'Start typing an area name'}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
          <datalist id="trend-areas">
            {matches.map((g) => (
              <option key={g.geo_code} value={g.geo_name}>
                {g.geo_code}
              </option>
            ))}
          </datalist>
        </Field>
        <button
          type="button"
          className="btn"
          disabled={!matches.length}
          onClick={() => matches[0] && addArea(matches[0].geo_code)}
        >
          Add {matches[0]?.geo_name ?? 'area'}
        </button>
      </form>
      {catalogueError ? <ErrorState error={catalogueError} /> : null}
      {catalogueLoading ? (
        <Loading label="Loading indicators" />
      ) : !indicator ? (
        <Empty title="No indicators for this nation yet" />
      ) : !geoCodes.length ? (
        <Section title="Popular starting points">
          <div className="cluster">
            {(geographies.data?.items ?? []).slice(0, 6).map((g) => (
              <button
                key={g.geo_code}
                type="button"
                className="btn ghost btn-sm"
                onClick={() => addArea(g.geo_code)}
              >
                {g.geo_name}
              </button>
            ))}
          </div>
          <p className="small muted">
            Search for an area above, or pick one of the first areas listed for{' '}
            {NATION_LABEL[nation]}.
          </p>
          <IndicatorCard indicator={indicator} />
        </Section>
      ) : multi.error ? (
        <ErrorState error={multi.error} onRetry={multi.retry} />
      ) : !panel ? (
        <Loading label="Loading the time series" />
      ) : (
        <>
          <div className="cluster">
            {panel.series.map((s, i) => (
              <span key={s.geo_code} className="badge">
                <span
                  aria-hidden="true"
                  style={{
                    display: 'inline-block',
                    width: 12,
                    height: 12,
                    borderRadius: 3,
                    background: ['#0072b2', '#e69f00', '#009e73', '#cc79a7', '#56b4e9'][i],
                  }}
                />{' '}
                {s.geo_name}
                <button
                  type="button"
                  className="btn ghost btn-sm"
                  aria-label={`Remove ${s.geo_name}`}
                  onClick={() =>
                    setParams({ geo: geoCodes.filter((c) => c !== s.geo_code).join(',') })
                  }
                >
                  ×
                </button>
              </span>
            ))}
            <CsvLink
              href={csvUrl('/exports/observations.csv', {
                indicator_id: indicatorId,
                geo_codes: geoCodes,
                period_range: range,
              })}
            >
              CSV (all years)
            </CsvLink>
          </div>
          <div className="section">
            <TrendLineChart
              title={indicator.short_name ?? indicator.name}
              summary={`Time series for ${panel.series.length} areas, ${panel.series[0]?.points[0]?.period_start_year ?? ''} onwards, ${range > 1 ? `${range}-year windows` : 'single years'}.`}
              series={panel.series.map((s) => ({
                key: s.geo_code,
                label: s.geo_name,
                points: s.points,
              }))}
              unit={panel.unit}
              height={400}
              table={
                <div className="stack">
                  {panel.series.map((s) => (
                    <TrendTable
                      key={s.geo_code}
                      points={s.points}
                      unit={panel.unit}
                      caption={`${s.geo_name}: values by period`}
                    />
                  ))}
                </div>
              }
            />
            <Warnings items={panel.warnings} />
          </div>
          <div
            className="grid section"
            style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))' }}
          >
            {panel.series.map((s) => (
              <TrendStats
                key={s.geo_code}
                indicatorId={indicatorId}
                geoCode={s.geo_code}
                geoName={s.geo_name}
                range={range}
                unit={panel.unit}
              />
            ))}
          </div>
          <div className="section">
            <IndicatorCard indicator={panel.indicator} />
          </div>
        </>
      )}
    </main>
  );
}

function TrendStats({
  indicatorId,
  geoCode,
  geoName,
  range,
  unit,
}: {
  indicatorId: string;
  geoCode: string;
  geoName: string;
  range: number;
  unit: string | null;
}) {
  const trend = useApi<TrendResponse>(
    keyOf('/trends', { indicator_id: indicatorId, geo_code: geoCode, period_range: range }),
    '/trends',
    { indicator_id: indicatorId, geo_code: geoCode, period_range: range },
  );
  if (trend.error) return <ErrorState error={trend.error} onRetry={trend.retry} />;
  const st = trend.data?.statistics;
  return (
    <article className="card">
      <h3>{geoName}</h3>
      {!st ? (
        <Loading />
      ) : (
        <>
          <dl className="dl">
            <dt>Observed points</dt>
            <dd>
              {formatNumber(st.n_observed)} of {st.n_points}
            </dd>
            <dt>First → last</dt>
            <dd>
              {st.first ? formatDecimal(st.first.value) : '–'} ({st.first?.period_start_year ?? ''})
              → {st.last ? formatDecimal(st.last.value) : '–'} ({st.last?.period_start_year ?? ''})
            </dd>
            <dt>Change</dt>
            <dd>
              {formatSigned(st.change_abs)} {unit ?? ''} (
              {st.change_rel_pct != null ? `${formatSigned(st.change_rel_pct, 1)}%` : 'n/a'})
            </dd>
            <dt>Descriptive slope</dt>
            <dd>
              {st.ols.slope_per_year != null
                ? `${formatSigned(st.ols.slope_per_year, 3)} ${unit ?? ''} / year (R² ${formatDecimal(st.ols.r_squared, 3)}, n ${st.ols.n})`
                : '–'}
            </dd>
            <dt>Gaps</dt>
            <dd>
              {st.gaps.length
                ? st.gaps.map((g) => `${g.period_start_year} (${statusLabel(g.status)})`).join(', ')
                : 'none'}
            </dd>
          </dl>
          <p className="xs muted">
            {st.change_note} {st.ols.note}
          </p>
          <Warnings items={trend.data?.warnings} />
          {trend.data?.geography.valid_to ? (
            <p className="notice warn">
              Code terminated on {trend.data.geography.valid_to}; the series is retained for history
              under this code.
            </p>
          ) : null}
          <p>
            <Link to={`/explore?ind=${encodeURIComponent(indicatorId)}`}>Indicator details</Link>
          </p>
        </>
      )}
    </article>
  );
}
