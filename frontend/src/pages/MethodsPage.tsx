import { csvUrl } from '../api/client';
import type { MethodsResponse } from '../api/types';
import { CsvLink, Notice, Section } from '../components/ui/Primitives';
import { ErrorState, Loading } from '../components/ui/State';
import { NATION_LABEL } from '../lib/format';
import { useDocumentTitle } from '../lib/title';
import { useApi } from '../lib/useApi';

export function MethodsPage() {
  useDocumentTitle('Methods and definitions');
  const methods = useApi<MethodsResponse>('/methods', '/methods');
  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>Methods and definitions</h1>
        <p>
          What every number means, how each statistic is computed, and the rules that decide what is
          published. Method versions are stamped on every result.
        </p>
      </div>
      {methods.error ? (
        <ErrorState error={methods.error} onRetry={methods.retry} />
      ) : !methods.data ? (
        <Loading />
      ) : (
        <Section
          title="Method versions"
          actions={
            <CsvLink href={csvUrl('/exports/coverage.csv', { indicator_id: '' })}>
              Coverage CSV
            </CsvLink>
          }
        >
          <dl className="dl">
            <dt>Software version</dt>
            <dd>{methods.data.software_version}</dd>
            {Object.entries(methods.data.method_versions).map(([k, v]) => (
              <div key={k} style={{ display: 'contents' }}>
                <dt>{k}</dt>
                <dd className="mono">{v}</dd>
              </div>
            ))}
            <dt>Quartiles</dt>
            <dd>{methods.data.quantile_convention}</dd>
          </dl>
          <p className="xs muted">{methods.data.non_clinical}</p>
        </Section>
      )}
      <div className="grid-2 equal section">
        <Section title="Descriptive statistics">
          <ul className="warnings">
            <li>
              Count, missing count and coverage fraction are reported alongside every summary.
            </li>
            <li>
              Mean, median, sample standard deviation (n ≥ 2), minimum, maximum, quartiles and IQR.
              No intervals are invented for a summary.
            </li>
            <li>
              Quartiles use linear interpolation between order statistics (Hyndman &amp; Fan type 7,
              the numpy default) and the convention is reported in the output.
            </li>
            <li>
              Suppressed, missing and not-published values are excluded from statistics and counted
              separately; they are never treated as zero.
            </li>
          </ul>
        </Section>
        <Section title="Trends">
          <ul className="warnings">
            <li>
              Gaps are preserved: a suppressed or missing period breaks the series and is never
              interpolated.
            </li>
            <li>
              Absolute and relative change compare the last and first observed values; relative
              change is reported only when the first value is non-zero.
            </li>
            <li>
              The slope is a descriptive least-squares fit on observed points only. It is not a
              forecast and assumes a linear trend.
            </li>
          </ul>
        </Section>
        <Section title="Associations">
          <ul className="warnings">
            <li>Pearson r and Spearman ρ on complete-case pairs with n and p-values.</li>
            <li>
              A fail-closed comparability gate refuses to compute when indicators mix national and
              international sources, belong to different nations or use different period windows.
            </li>
            <li>
              Area-level correlation is not causal: confounding, selection and reporting bias can
              explain any pattern. No clinical inference is implied.
            </li>
          </ul>
        </Section>
        <Section title="Forecasting (strictly gated)">
          <ul className="warnings">
            <li>
              Eligible series: a single indicator, area, sex and age with at least 12 annual
              observations, no gaps, one indicator version, single-year periods only (3-year windows
              overlap).
            </li>
            <li>
              Evaluation: expanding-window rolling-origin backtest, horizon one year; training
              windows end strictly before the test year and contain at least 6 observations.
            </li>
            <li>
              Baseline: naive (last observation carried forward). Candidate: drift (OLS trend fitted
              on the training window only).
            </li>
            <li>
              Promotion rule: the candidate must beat the baseline on MAE for the aggregate test
              window and win the majority of folds. Otherwise it is reported as rejected.
            </li>
            <li>
              No prediction intervals are produced: no validated calibration method is available.
            </li>
          </ul>
        </Section>
      </div>
      <div className="grid-2 equal section">
        <Section title="Value status">
          <dl className="dl">
            <dt>Observed</dt>
            <dd>
              A numeric value was published. Flags may mark it as provisional, a combined-area
              proxy, aggregated, estimated or carrying a caution note.
            </dd>
            <dt>Suppressed</dt>
            <dd>
              The source withheld the value (for example too few cases). Stored as null with the
              source note.
            </dd>
            <dt>Missing</dt>
            <dd>The source reports the cell as missing. Stored as null.</dd>
            <dt>Not published</dt>
            <dd>The source states the value is not presented. Stored as null.</dd>
          </dl>
          <Notice>
            Missing, suppressed and not-published values are distinct from zero. Nothing is imputed,
            averaged or filled anywhere in the pipeline.
          </Notice>
        </Section>
        <Section title="Geography and boundaries">
          <p>
            Areas are keyed by GSS code (England, Wales and Scotland upper-tier local authorities;
            ISO3 codes for the international panel). Names are labels only. Each register carries
            its boundary vintage.
          </p>
          <p>
            When a boundary change terminates a code (for example The Barnsley and Sheffield
            (Boundary Changes) Order 2024, effective 1 April 2025), the terminated code keeps its
            historical series with a valid-to date and successor code; it is hidden from current
            rankings unless explicitly included.
          </p>
          <p>
            Nations:{' '}
            {Object.entries(NATION_LABEL)
              .map(([code, name]) => `${name} (${code})`)
              .join('; ')}
            .
          </p>
        </Section>
      </div>
      <Section title="Data provenance">
        <ul className="warnings">
          <li>
            Every ingestion keeps the raw bytes as an immutable, content-addressed snapshot (sha256)
            and records the adapter, transformation and code versions.
          </li>
          <li>
            Identical raw content is never loaded twice; a changed capture supersedes the previous
            capture's rows while both remain as evidence.
          </li>
          <li>
            Rows that fail validation are quarantined with a reason (unknown geography, unknown
            indicator, duplicate key, value/status inconsistency) and never silently fixed.
          </li>
          <li>
            Every analysis and forecast record carries the method version, the snapshot ids it was
            computed from and a result hash.
          </li>
        </ul>
      </Section>
      <Section title="Licences and attribution">
        <ul className="warnings">
          <li>
            OHID Fingertips (Public Health Outcomes Framework), Office for National Statistics, NHS
            Scotland open data and StatsWales (Welsh Government): Open Government Licence v3.0,
            Crown copyright.
          </li>
          <li>
            The World Bank (World Development Indicators): CC BY 4.0, subject to indicator-specific
            terms.
          </li>
          <li>
            VECTORA code: MIT. VECTORA is an independent analytics application, not an official
            source publication.
          </li>
        </ul>
      </Section>
    </main>
  );
}
