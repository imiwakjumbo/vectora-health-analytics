import { Link } from 'react-router-dom';
import { useApi } from '../lib/useApi';
import { useDocumentTitle } from '../lib/title';
import { formatDateTime, formatNumber, NATION_LABEL, statusLabel } from '../lib/format';
import type { Overview, UkCoverage } from '../api/types';
import { Hero } from '../components/brand/Hero';
import { CsvLink, Kpi, Section } from '../components/ui/Primitives';
import { Badge } from '../components/ui/Primitives';
import { ErrorState, Loading } from '../components/ui/State';
import { ScrollRegion } from '../components/ui/ScrollRegion';
import { csvUrl } from '../api/client';

const NATION_ORDER = ['E92000001', 'W92000004', 'S92000003', 'N92000002'];
const DECISION_ORDER = ['promoted', 'rejected', 'ineligible'];

export function OverviewPage() {
  useDocumentTitle();
  const overview = useApi<Overview>('/overview', '/overview');
  const uk = useApi<UkCoverage>('/uk-coverage', '/uk-coverage');
  const ukData = uk.data;
  const forecastByDecision: Record<string, number> = overview.data?.forecast_runs_by_decision ?? {};

  return (
    // the hero carries the page's h1, so it sits inside the main landmark
    <main id="main" tabIndex={-1}>
      <Hero
        title="UK public-health data, engineered for comparison"
        lead="Local-authority indicators for England with national context for Wales and Scotland, coverage and missingness made explicit, and exploratory statistics with their methods on display."
      >
        <p className="cluster">
          <Link className="btn" to="/explore">
            Explore indicators
          </Link>
          <Link className="btn secondary" to="/compare">
            Compare areas
          </Link>
          <Link className="btn ghost" to="/coverage">
            What is covered
          </Link>
        </p>
      </Hero>

      <div className="page container">
        {overview.error ? (
          <ErrorState error={overview.error} onRetry={overview.retry} />
        ) : !overview.data ? (
          <Loading label="Loading the overview" />
        ) : (
          <>
            <section className="section" aria-label="Headline counts">
              <div
                className="grid"
                style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))' }}
              >
                <Kpi
                  value={formatNumber(overview.data.observations_observed)}
                  label="Observed values"
                  hint="Rows with a published numeric value"
                />
                <Kpi
                  value={formatNumber(overview.data.observations_suppressed)}
                  label="Suppressed values"
                  hint="Source withheld the value (e.g. small counts); never zero"
                />
                <Kpi
                  value={formatNumber(overview.data.observations_missing)}
                  label="Missing / not published"
                  hint="Distinct from zero and from suppression"
                />
                <Kpi
                  value={formatNumber(overview.data.indicators)}
                  label="Indicators"
                  hint="Versioned definitions; every source is registered and labelled"
                />
              </div>
            </section>

            <div className="grid-2 equal section">
              <Section title="Coverage by UK nation">
                {uk.error ? (
                  <ErrorState error={uk.error} onRetry={uk.retry} />
                ) : !ukData ? (
                  <Loading />
                ) : (
                  <div className="stack">
                    <ScrollRegion label="Current upper-tier local authorities and observed rows per nation">
                      <table className="table">
                        <caption>
                          Current upper-tier local authorities and observed rows per nation
                        </caption>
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
                                {(ukData.sources_by_nation[code] ?? []).length ? (
                                  (ukData.sources_by_nation[code] ?? []).map((s) => (
                                    <Badge key={s}>{s}</Badge>
                                  ))
                                ) : code === 'S92000003' ? (
                                  <span className="small">
                                    Council-area series (NHS Scotland); no national rows
                                  </span>
                                ) : (
                                  <Badge status="not_published">register only</Badge>
                                )}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </ScrollRegion>
                    <p className="notice neutral">{ukData.statement}</p>
                    <p className="small muted">{ukData.northern_ireland}</p>
                    <p>
                      <Link to="/coverage">Coverage detail →</Link>
                    </p>
                  </div>
                )}
              </Section>

              <Section title="Data sources and last ingestion">
                <ScrollRegion label="Most recent ingestion run per registered source">
                  <table className="table">
                    <caption>Most recent ingestion run per registered source</caption>
                    <thead>
                      <tr>
                        <th scope="col">Source</th>
                        <th scope="col">Last run</th>
                        <th scope="col" className="num">
                          Loaded
                        </th>
                        <th scope="col" className="num">
                          Quarantined
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {overview.data.sources.map((s) => (
                        <tr key={s.source_id}>
                          <th scope="row">{s.name}</th>
                          <td>
                            {s.last_run ? (
                              <>
                                <Badge status={s.last_run.status}>
                                  {statusLabel(s.last_run.status)}
                                </Badge>{' '}
                                <span className="small muted">
                                  {formatDateTime(s.last_run.finished_at ?? s.last_run.started_at)}
                                </span>
                              </>
                            ) : (
                              <span className="small muted">never run</span>
                            )}
                          </td>
                          <td className="num">{formatNumber(s.observation_count)}</td>
                          <td className="num">
                            {s.last_run ? formatNumber(s.last_run.records_quarantined) : '–'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </ScrollRegion>
                <p className="small muted">
                  Every run records immutable raw snapshots (sha256), the adapter and transformation
                  versions and a content hash, so any figure can be traced to the bytes it came
                  from. <Link to="/data">Data catalogue →</Link>
                </p>
              </Section>
            </div>

            <Section title="What you can do here">
              <div className="grid">
                <article className="card on-milk">
                  <h3>Explore an indicator</h3>
                  <p className="small">
                    Definition, unit, period range, coverage and the area ranking for the latest
                    period. England depth first.
                  </p>
                  <Link to="/explore">Open Explore →</Link>
                </article>
                <article className="card on-milk">
                  <h3>Compare areas</h3>
                  <p className="small">
                    Ranked values for one period with quartiles, confidence intervals, provisional
                    and proxy flags.
                  </p>
                  <Link to="/compare">Open Compare →</Link>
                </article>
                <article className="card on-milk">
                  <h3>Trends and gaps</h3>
                  <p className="small">
                    Multi-area time series with gaps preserved, change statistics and a descriptive
                    slope (never an extrapolation).
                  </p>
                  <Link to="/trends">Open Trends →</Link>
                </article>
                <article className="card on-milk">
                  <h3>Relationships</h3>
                  <p className="small">
                    Exploratory association between two indicators across areas, behind a
                    comparability gate. Correlation is not causation.
                  </p>
                  <Link to="/relationships">Open Relationships →</Link>
                </article>
                <article className="card on-milk">
                  <h3>Forecast evaluation</h3>
                  <p className="small">
                    One-year-ahead backtests against a naive baseline; a drift forecast is published
                    only when it beats the baseline.
                  </p>
                  <Link to="/forecast">Open Forecast →</Link>
                </article>
                <article className="card on-milk">
                  <h3>International context</h3>
                  <p className="small">
                    World Bank national indicators for the UK and comparators, kept apart from UK
                    local-authority series.
                  </p>
                  <Link to="/international">Open International →</Link>
                </article>
              </div>
            </Section>

            <Section
              title="Forecast evaluation at a glance"
              actions={<CsvLink href={csvUrl('/exports/forecasts.csv')}>CSV</CsvLink>}
            >
              <div className="cluster">
                {DECISION_ORDER.map((decision) => {
                  const runs = forecastByDecision[decision] ?? 0;
                  return (
                    <span key={decision} className="kpi" style={{ flex: '1 1 160px' }}>
                      <span className="kpi-value">{formatNumber(runs)}</span>
                      <span className="kpi-label">
                        <Badge status={decision}>{statusLabel(decision)}</Badge> series
                      </span>
                    </span>
                  );
                })}
              </div>
              <p className="small muted">{overview.data.notice}</p>
            </Section>
          </>
        )}
      </div>
    </main>
  );
}
