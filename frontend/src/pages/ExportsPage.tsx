import { csvUrl } from '../api/client';
import { Notice, Section } from '../components/ui/Primitives';
import { Field, Select } from '../components/ui/Select';
import { ScrollRegion } from '../components/ui/ScrollRegion';
import { useLookups } from '../lib/lookups';
import { indicatorOptions } from '../lib/lookups';
import { useParam } from '../lib/params';
import { useDocumentTitle } from '../lib/title';
import { formatDateTime } from '../lib/format';
import { useApi } from '../lib/useApi';
import type { components } from '../api/schema';
import { useState } from 'react';
import { ApiError } from '../api/client';

type ExportManifestOut = components['schemas']['ExportManifestOut'];

const EXPORTS = [
  {
    key: 'observations',
    path: '/exports/observations.csv',
    label: 'Observations',
    needs: 'indicator',
    hint: 'Raw status-flagged rows for one indicator (optional area list, sex, age, window, years).',
  },
  {
    key: 'trend',
    path: '/exports/trend.csv',
    label: 'Trend series',
    needs: 'indicator+area',
    hint: 'One area time series with interval bounds and flags.',
  },
  {
    key: 'comparison',
    path: '/exports/comparison.csv',
    label: 'Area comparison',
    needs: 'indicator+period',
    hint: 'One period, all areas, with ranks and notes.',
  },
  {
    key: 'association',
    path: '/exports/association.csv',
    label: 'Association pairs',
    needs: 'indicator+period',
    hint: 'Paired x/y values behind an association.',
  },
  {
    key: 'coverage',
    path: '/exports/coverage.csv',
    label: 'Coverage statistics',
    needs: 'indicator',
    hint: 'Period coverage per indicator, nation and window.',
  },
  {
    key: 'forecasts',
    path: '/exports/forecasts.csv',
    label: 'Forecast evaluations',
    needs: '',
    hint: 'Every backtest record with decision and metrics.',
  },
];

export function ExportsPage() {
  const { indicators } = useLookups();
  const [indicatorId, setIndicatorId] = useParam('ind', '');
  const [area, setArea] = useParam('geo', '');
  const options = indicatorOptions(indicators);
  const ind = indicators?.some((i) => i.indicator_id === indicatorId)
    ? indicatorId
    : (options[0]?.value ?? '');
  const indicator = indicators?.find((i) => i.indicator_id === ind);
  const last = indicator?.coverage?.[0]?.last_period_start;
  useDocumentTitle('CSV exports');
  const manifestId = useParam('manifest', '')[0];
  const manifest = useApi<ExportManifestOut>(
    manifestId ? `/exports/manifests/${encodeURIComponent(manifestId)}` : null,
    `/exports/manifests/${encodeURIComponent(manifestId)}`,
  );
  const [manualId, setManualId] = useState('');
  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>CSV exports</h1>
        <p>
          Every download is generated from the same versioned data the pages show, and records a
          manifest (export id, row count, sha256 of the content) so a file can be verified later.
        </p>
      </div>
      <form
        className="card cluster"
        onSubmit={(e) => e.preventDefault()}
        aria-label="Choose what to export"
      >
        <Field label="Indicator" htmlFor="export-indicator">
          <Select id="export-indicator" value={ind} options={options} onChange={setIndicatorId} />
        </Field>
        <Field label="Area code" htmlFor="export-geo" hint="GSS code, e.g. E08000032 (Leeds)">
          <input
            id="export-geo"
            className="input mono"
            value={area}
            onChange={(e) => setArea(e.target.value)}
            placeholder="E08000032"
          />
        </Field>
      </form>
      <Section title="Available exports">
        <ScrollRegion label="CSV export endpoints with the current selection applied">
          <table className="table">
            <caption>CSV export endpoints with the current selection applied</caption>
            <thead>
              <tr>
                <th scope="col">Export</th>
                <th scope="col">Contains</th>
                <th scope="col">Link</th>
              </tr>
            </thead>
            <tbody>
              {EXPORTS.map((x) => {
                const params: Record<string, string> = {};
                if (x.needs.includes('indicator')) params.indicator_id = ind;
                if (x.needs.includes('area')) params.geo_code = area;
                if (x.needs.includes('period') && last) {
                  params.period_start = String(last);
                  params.period_range = String(indicator?.coverage?.[0]?.period_range_years ?? 1);
                }
                const href = csvUrl(x.path, params);
                const ready =
                  (!x.needs.includes('indicator') || Boolean(ind)) &&
                  (!x.needs.includes('area') ||
                    /^[EWSN]\d{7}$/.test(area) ||
                    /^[A-Z]{3}$/.test(area));
                return (
                  <tr key={x.key}>
                    <th scope="row">{x.label}</th>
                    <td className="small">{x.hint}</td>
                    <td>
                      {ready ? (
                        <a className="btn ghost btn-sm" href={href} download>
                          ↓ Download
                        </a>
                      ) : (
                        <span className="small muted">fill in the selection above</span>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollRegion>
        <p className="small muted">
          Response headers carry X-Export-Id and X-Content-SHA256; the manifest endpoint returns the
          same metadata. Downloads honour the same licences as the pages: OGL v3 (UK sources) and CC
          BY 4.0 (World Bank).
        </p>
      </Section>
      <Section title="Verify a manifest">
        <div className="cluster">
          <Field label="Export id" htmlFor="manifest-id">
            <input
              id="manifest-id"
              className="input mono"
              placeholder="UUID from the X-Export-Id header"
              value={manualId}
              onChange={(e) => setManualId(e.target.value)}
            />
          </Field>
          <button
            type="button"
            className="btn secondary"
            onClick={() => {
              const id = manualId.trim();
              window.history.replaceState(null, '', `/exports?manifest=${encodeURIComponent(id)}`);
              window.dispatchEvent(new Event('popstate'));
            }}
          >
            Look up
          </button>
        </div>
        {manifest.error ? (
          manifest.error instanceof ApiError && manifest.error.status === 404 ? (
            <Notice tone="warn">
              No manifest with this id. Manifests only exist for exports generated by this
              deployment.
            </Notice>
          ) : (
            <Notice tone="danger">Could not load the manifest.</Notice>
          )
        ) : null}
        {manifest.data ? (
          <dl className="dl">
            <dt>Export id</dt>
            <dd className="mono">{manifest.data.export_id}</dd>
            <dt>Type</dt>
            <dd>{manifest.data.export_type}</dd>
            <dt>Rows</dt>
            <dd>{manifest.data.row_count}</dd>
            <dt>Content sha256</dt>
            <dd className="mono">{manifest.data.content_sha256}</dd>
            <dt>Generated</dt>
            <dd>{formatDateTime(manifest.data.generated_at)}</dd>
            <dt>Parameters</dt>
            <dd className="mono xs">{JSON.stringify(manifest.data.parameters)}</dd>
          </dl>
        ) : null}
      </Section>
      <Notice tone="neutral">
        Exports are rate-limited like the rest of the API and contain no personal data: all source
        data are published aggregate statistics.
      </Notice>
    </main>
  );
}
