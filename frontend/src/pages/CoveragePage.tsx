import { useMemo } from 'react';
import { csvUrl } from '../api/client';
import type { CoverageStatOut, UkCoverage } from '../api/types';
import { StatusHeatmap } from '../components/charts/Heatmap';
import { CsvLink, Notice, Section } from '../components/ui/Primitives';
import { Field, Select } from '../components/ui/Select';
import { ErrorState, Loading } from '../components/ui/State';
import { ScrollRegion } from '../components/ui/ScrollRegion';
import { NATION_LABEL, formatNumber } from '../lib/format';
import { indicatorOptions, useLookups } from '../lib/lookups';
import { keyOf, useParam } from '../lib/params';
import { useDocumentTitle } from '../lib/title';
import { useApi } from '../lib/useApi';

const NATION_ORDER = ['E92000001', 'W92000004', 'S92000003', 'N92000002'];

export function CoveragePage() {
  const { indicators, loading: catalogueLoading, error: catalogueError } = useLookups();
  const [indicatorParam, setIndicatorParam] = useParam('ind', '');
  const options = useMemo(() => indicatorOptions(indicators), [indicators]);
  const indicatorId = indicators?.some((i) => i.indicator_id === indicatorParam)
    ? indicatorParam
    : (options[0]?.value ?? '');
  useDocumentTitle('UK coverage');
  const uk = useApi<UkCoverage>('/uk-coverage', '/uk-coverage');
  const ukData = uk.data;
  const coverage = useApi<CoverageStatOut[]>(
    indicatorId ? keyOf('/coverage', { indicator_id: indicatorId, matrix: 'true' }) : null,
    '/coverage',
    { indicator_id: indicatorId, matrix: 'true' },
  );

  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>UK coverage and missingness</h1>
        <p>
          What each nation contributes, where the gaps are, and what the status of every value
          means. England-only series are never presented as UK-wide.
        </p>
      </div>
      {uk.error ? (
        <ErrorState error={uk.error} onRetry={uk.retry} />
      ) : !ukData ? (
        <Loading />
      ) : (
        <Section
          title="Nations"
          actions={
            <CsvLink href={csvUrl('/exports/coverage.csv', { indicator_id: indicatorId })}>
              CSV
            </CsvLink>
          }
        >
          <ScrollRegion label="Current upper-tier areas, observed rows and sources per nation">
            <table className="table">
              <caption>Current upper-tier areas, observed rows and sources per nation</caption>
              <thead>
                <tr>
                  <th scope="col">Nation</th>
                  <th scope="col" className="num">
                    Upper-tier areas
                  </th>
                  <th scope="col" className="num">
                    Observed rows
                  </th>
                  <th scope="col">Sources with national series</th>
                </tr>
              </thead>
              <tbody>
                {NATION_ORDER.map((code) => (
                  <tr key={code}>
                    <th scope="row">{NATION_LABEL[code]}</th>
                    <td className="num">
                      {formatNumber(ukData.current_upper_tier_areas_by_nation[code] ?? 0)}
                    </td>
                    <td className="num">
                      {formatNumber(ukData.observed_rows_by_nation[code] ?? 0)}
                    </td>
                    <td>
                      {(ukData.sources_by_nation[code] ?? []).join('; ') ||
                        (code === 'S92000003'
                          ? 'Council-area series from NHS Scotland (no national rows)'
                          : 'none')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollRegion>
          <p className="notice neutral">{ukData.statement}</p>
          <p className="notice warn">{ukData.northern_ireland}</p>
        </Section>
      )}
      {catalogueError ? <ErrorState error={catalogueError} /> : null}
      {catalogueLoading || !indicators ? (
        <Loading label="Loading indicators" />
      ) : (
        <>
          <Section
            title="Coverage by indicator"
            actions={
              <Field label="Indicator" htmlFor="coverage-indicator">
                <Select
                  id="coverage-indicator"
                  value={indicatorId}
                  options={options}
                  onChange={setIndicatorParam}
                />
              </Field>
            }
          >
            <ScrollRegion label="Period coverage per indicator, nation and window (upper-tier local authorities)">
              <table className="table">
                <caption>
                  Period coverage per indicator, nation and window (upper-tier local authorities)
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Indicator</th>
                    <th scope="col">Nation</th>
                    <th scope="col">Window</th>
                    <th scope="col" className="num">
                      Areas with data
                    </th>
                    <th scope="col" className="num">
                      Observed
                    </th>
                    <th scope="col" className="num">
                      Suppressed
                    </th>
                    <th scope="col" className="num">
                      Missing / not published
                    </th>
                    <th scope="col">Periods</th>
                  </tr>
                </thead>
                <tbody>
                  {indicators.flatMap((i) =>
                    (i.coverage ?? []).map((c) => (
                      <tr key={`${i.indicator_id}-${c.period_range_years}-${c.nation_code}`}>
                        <td>
                          {i.short_name ?? i.name}
                          <span className="sub">{i.indicator_id}</span>
                        </td>
                        <td>{NATION_LABEL[c.nation_code] ?? c.nation_code}</td>
                        <td>
                          {c.period_range_years === 1 ? '1 year' : `${c.period_range_years} years`}
                        </td>
                        <td className="num">
                          {c.areas_with_data} / {c.total_areas}
                        </td>
                        <td className="num">{formatNumber(c.n_observed)}</td>
                        <td className="num">{c.n_suppressed}</td>
                        <td className="num">{c.n_missing + c.n_not_published}</td>
                        <td className="xs">
                          {c.first_period_start}–{c.last_period_start} ({c.n_periods})
                        </td>
                      </tr>
                    )),
                  )}
                </tbody>
              </table>
            </ScrollRegion>
          </Section>
          {coverage.error ? (
            <ErrorState error={coverage.error} onRetry={coverage.retry} />
          ) : !coverage.data ? (
            <Loading />
          ) : coverage.data.length === 0 ? (
            <Notice>No coverage statistics for this indicator.</Notice>
          ) : (
            <Section
              title={`Area × period status grid · ${indicators.find((i) => i.indicator_id === indicatorId)?.short_name ?? indicatorId}`}
            >
              {coverage.data
                .filter((c) => c.matrix)
                .map((c) => (
                  <div key={`${c.nation_code}-${c.period_range_years}`} className="stack">
                    <p className="small muted">
                      {NATION_LABEL[c.nation_code] ?? c.nation_code},{' '}
                      {c.period_range_years === 1 ? '1-year' : `${c.period_range_years}-year`}{' '}
                      window, {c.areas_with_data} of {c.total_areas} areas with data. Cells encode
                      status; the status is also available as text in each cell.
                    </p>
                    {c.matrix ? <StatusHeatmap matrix={c.matrix} /> : null}
                  </div>
                ))}
            </Section>
          )}
        </>
      )}
      <Section title="How to read a status">
        <dl className="dl">
          <dt>Observed</dt>
          <dd>A numeric value was published for this area and period.</dd>
          <dt>Suppressed</dt>
          <dd>
            The source withheld the value (for example too few cases). It is stored as null with the
            source note; never as zero.
          </dd>
          <dt>Missing</dt>
          <dd>The source reports the cell as missing. Stored as null.</dd>
          <dt>Not published</dt>
          <dd>
            The source states the value is not presented (for example after a coding change). Stored
            as null.
          </dd>
          <dt>Provisional</dt>
          <dd>An observed value the source may revise.</dd>
          <dt>Proxy / combined</dt>
          <dd>
            An observed value for a combined or applied area (for example Cornwall and Isles of
            Scilly combined); flagged, ranked separately.
          </dd>
        </dl>
        <p className="small muted">
          Geography is keyed by GSS code with boundary vintage. Codes terminated by boundary changes
          (for example Barnsley and Sheffield on 1 April 2025) keep their historical series and are
          flagged as terminated.
        </p>
      </Section>
    </main>
  );
}
