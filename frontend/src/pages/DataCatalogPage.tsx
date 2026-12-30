import { useState } from 'react';
import type { AnalysisRun, FindingOut, SnapshotList, SourceOut } from '../api/types';
import type { components } from '../api/schema';

type IngestionRunOut = components['schemas']['IngestionRunOut'];
import { Badge, Section } from '../components/ui/Primitives';
import { DataTable } from '../components/ui/DataTable';
import { Field, Select } from '../components/ui/Select';
import { ErrorState, Loading } from '../components/ui/State';
import { ScrollRegion } from '../components/ui/ScrollRegion';
import { formatDateTime, formatNumber, shortSha, statusLabel } from '../lib/format';
import { keyOf, useParam } from '../lib/params';
import { useDocumentTitle } from '../lib/title';
import { useApi } from '../lib/useApi';

export function DataCatalogPage() {
  const [source, setSource] = useParam('source', '');
  const [severity, setSeverity] = useParam('severity', '');
  const [tab, setTab] = useState<'runs' | 'snapshots' | 'findings' | 'analyses'>('runs');
  useDocumentTitle('Data catalogue');
  const sources = useApi<SourceOut[]>('/sources', '/sources');
  const sourceId = sources.data?.some((s) => s.source_id === source)
    ? source
    : (sources.data?.[0]?.source_id ?? '');
  const snapshots = useApi<SnapshotList>(
    sourceId ? keyOf(`/sources/${encodeURIComponent(sourceId)}/snapshots`) : null,
    `/sources/${encodeURIComponent(sourceId)}/snapshots`,
  );
  const findings = useApi<FindingOut[]>(
    keyOf('/quality-findings', { severity: severity || undefined, limit: 200 }),
    '/quality-findings',
    { severity: severity || undefined, limit: 200 },
  );
  const analyses = useApi<AnalysisRun[]>('/analyses', '/analyses');

  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>Data catalogue and provenance</h1>
        <p>
          Registered sources with licences and terms, ingestion runs, immutable raw snapshots,
          quality findings and persisted analysis records.
        </p>
      </div>
      {sources.error ? (
        <ErrorState error={sources.error} onRetry={sources.retry} />
      ) : !sources.data ? (
        <Loading />
      ) : (
        <Section title="Sources">
          <ScrollRegion label="Registered sources, licences and last ingestion">
            <table className="table">
              <caption>Registered sources, licences and last ingestion</caption>
              <thead>
                <tr>
                  <th scope="col">Source</th>
                  <th scope="col">Publisher</th>
                  <th scope="col">Licence / terms</th>
                  <th scope="col">Adapter</th>
                  <th scope="col">Observations</th>
                  <th scope="col">Last run</th>
                </tr>
              </thead>
              <tbody>
                {sources.data.map((s) => (
                  <tr key={s.source_id}>
                    <th scope="row">
                      {s.name}
                      <span className="sub mono">{s.source_id}</span>
                    </th>
                    <td>{s.publisher}</td>
                    <td>
                      {s.license_code}
                      {s.license_url ? (
                        <>
                          {' '}
                          ·{' '}
                          <a href={s.license_url} rel="noreferrer noopener" target="_blank">
                            licence
                          </a>
                        </>
                      ) : null}
                      {s.terms_url ? (
                        <>
                          {' '}
                          ·{' '}
                          <a href={s.terms_url} rel="noreferrer noopener" target="_blank">
                            terms
                          </a>
                        </>
                      ) : null}
                    </td>
                    <td className="xs">
                      {s.adapter_version}
                      {s.notes ? <span className="sub">{s.notes}</span> : null}
                    </td>
                    <td className="num">{formatNumber(s.observation_count)}</td>
                    <td>
                      {s.last_run ? (
                        <>
                          <Badge status={s.last_run.status}>{statusLabel(s.last_run.status)}</Badge>
                          <span className="sub">
                            {formatDateTime(s.last_run.finished_at ?? s.last_run.started_at)} ·{' '}
                            {formatNumber(s.last_run.records_loaded)} loaded ·{' '}
                            {formatNumber(s.last_run.records_quarantined)} quarantined
                          </span>
                        </>
                      ) : (
                        'never run'
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollRegion>
        </Section>
      )}
      <Section
        title="Lineage"
        actions={
          <div className="cluster">
            <Field label="Source" htmlFor="data-source">
              <Select
                id="data-source"
                value={sourceId}
                options={(sources.data ?? []).map((s) => ({ value: s.source_id, label: s.name }))}
                onChange={setSource}
              />
            </Field>
            <div className="segmented" role="group" aria-label="Lineage view">
              {(['runs', 'snapshots', 'findings', 'analyses'] as const).map((t) => (
                <button key={t} type="button" aria-pressed={tab === t} onClick={() => setTab(t)}>
                  {t[0].toUpperCase() + t.slice(1)}
                </button>
              ))}
            </div>
          </div>
        }
      >
        {tab === 'runs' ? <IngestionRuns sourceId={sourceId} /> : null}
        {tab === 'snapshots' ? (
          snapshots.error ? (
            <ErrorState error={snapshots.error} onRetry={snapshots.retry} />
          ) : !snapshots.data ? (
            <Loading />
          ) : (
            <DataTable
              caption="Raw snapshots (immutable; content-addressed by sha256)"
              columns={[
                {
                  key: 'ref',
                  header: 'Dataset',
                  render: (s) => <span className="mono">{s.dataset_ref}</span>,
                },
                {
                  key: 'when',
                  header: 'Retrieved',
                  render: (s) => formatDateTime(s.retrieved_at),
                  sortValue: (s) => s.retrieved_at,
                },
                {
                  key: 'sha',
                  header: 'sha256',
                  render: (s) => (
                    <span className="mono" title={s.raw_sha256 ?? undefined}>
                      {shortSha(s.raw_sha256)}
                    </span>
                  ),
                },
                {
                  key: 'size',
                  header: 'Bytes',
                  numeric: true,
                  render: (s) => formatNumber(s.byte_size),
                  sortValue: (s) => s.byte_size,
                },
                {
                  key: 'status',
                  header: 'Retrieval',
                  render: (s) => (
                    <Badge status={s.retrieval_status === 'ok' ? 'succeeded' : s.retrieval_status}>
                      {s.retrieval_status}
                    </Badge>
                  ),
                },
                { key: 'http', header: 'HTTP', numeric: true, render: (s) => s.http_status ?? '–' },
              ]}
              rows={snapshots.data.items}
              rowKey={(s) => s.snapshot_id}
              maxHeight="520px"
            />
          )
        ) : null}
        {tab === 'findings' ? (
          <>
            <Field label="Severity" htmlFor="finding-severity">
              <Select
                id="finding-severity"
                value={severity}
                options={[
                  { value: '', label: 'All' },
                  { value: 'error', label: 'Errors' },
                  { value: 'warning', label: 'Warnings' },
                  { value: 'info', label: 'Info' },
                ]}
                onChange={setSeverity}
              />
            </Field>
            {findings.error ? (
              <ErrorState error={findings.error} onRetry={findings.retry} />
            ) : !findings.data ? (
              <Loading />
            ) : (
              <DataTable
                caption="Data quality findings"
                columns={[
                  {
                    key: 'code',
                    header: 'Check',
                    render: (f) => f.check_code,
                    sortValue: (f) => f.check_code,
                  },
                  {
                    key: 'sev',
                    header: 'Severity',
                    render: (f) => <Badge status={f.severity}>{f.severity}</Badge>,
                    sortValue: (f) => f.severity,
                  },
                  { key: 'ind', header: 'Indicator', render: (f) => f.indicator_id ?? '–' },
                  { key: 'geo', header: 'Geography', render: (f) => f.geo_code ?? '–' },
                  {
                    key: 'n',
                    header: 'Rows',
                    numeric: true,
                    render: (f) => formatNumber(f.affected_count),
                    sortValue: (f) => f.affected_count,
                  },
                  {
                    key: 'detail',
                    header: 'Detail',
                    render: (f) =>
                      f.detail ? <span className="mono xs">{JSON.stringify(f.detail)}</span> : '',
                  },
                  {
                    key: 'when',
                    header: 'Recorded',
                    render: (f) => formatDateTime(f.created_at),
                    sortValue: (f) => f.created_at,
                  },
                ]}
                rows={findings.data}
                rowKey={(f) =>
                  `${f.check_code}-${String(f.indicator_id)}-${String(f.geo_code)}-${String(f.created_at)}`
                }
                maxHeight="520px"
              />
            )}
          </>
        ) : null}
        {tab === 'analyses' ? (
          analyses.error ? (
            <ErrorState error={analyses.error} onRetry={analyses.retry} />
          ) : !analyses.data ? (
            <Loading />
          ) : analyses.data.length === 0 ? (
            <p className="muted">
              No persisted analysis records yet. Run the CLI command <code>vectora analyze</code> to
              record headline analyses.
            </p>
          ) : (
            <DataTable
              caption="Persisted analysis runs (provenance)"
              columns={[
                {
                  key: 'type',
                  header: 'Type',
                  render: (a) => a.analysis_type,
                  sortValue: (a) => a.analysis_type,
                },
                {
                  key: 'params',
                  header: 'Parameters',
                  render: (a) => (
                    <span className="mono xs">
                      {Object.entries(a.parameters)
                        .map(([k, v]) => `${k}=${String(v)}`)
                        .join(' ')}
                    </span>
                  ),
                },
                {
                  key: 'n',
                  header: 'n',
                  numeric: true,
                  render: (a) => formatNumber(a.n),
                  sortValue: (a) => a.n,
                },
                {
                  key: 'sha',
                  header: 'Result sha256',
                  render: (a) => <span className="mono">{shortSha(a.result_sha256)}</span>,
                },
                {
                  key: 'when',
                  header: 'Generated',
                  render: (a) => formatDateTime(a.generated_at),
                  sortValue: (a) => a.generated_at,
                },
              ]}
              rows={analyses.data}
              rowKey={(a) => a.run_id}
              maxHeight="520px"
            />
          )
        ) : null}
      </Section>
    </main>
  );
}

function IngestionRuns({ sourceId }: { sourceId: string }) {
  const runs = useApi<IngestionRunOut[]>(
    sourceId ? keyOf(`/sources/${encodeURIComponent(sourceId)}/runs`) : null,
    `/sources/${encodeURIComponent(sourceId)}/runs`,
  );
  if (runs.error) return <ErrorState error={runs.error} onRetry={runs.retry} />;
  if (!runs.data) return <Loading />;
  return runs.data.length === 0 ? (
    <p className="muted">No ingestion runs recorded for this source.</p>
  ) : (
    <DataTable
      caption="Ingestion runs, newest first"
      columns={[
        {
          key: 'when',
          header: 'Started',
          render: (r) => formatDateTime(r.started_at),
          sortValue: (r) => r.started_at,
        },
        {
          key: 'status',
          header: 'Status',
          render: (r) => <Badge status={r.status}>{statusLabel(r.status)}</Badge>,
          sortValue: (r) => r.status,
        },
        {
          key: 'records',
          header: 'Read / loaded / quarantined',
          numeric: true,
          render: (r) =>
            `${formatNumber(r.records_read)} / ${formatNumber(r.records_loaded)} / ${formatNumber(r.records_quarantined)}`,
        },
        {
          key: 'content',
          header: 'Content sha256',
          render: (r) => (
            <span className="mono" title={r.content_sha256 ?? undefined}>
              {shortSha(r.content_sha256)}
            </span>
          ),
        },
        {
          key: 'reasons',
          header: 'Quarantine reasons',
          render: (r) =>
            Object.entries(r.quarantine_reasons)
              .map(([k, v]) => `${k}: ${v}`)
              .join('; ') || '–',
        },
        {
          key: 'superseded',
          header: 'Superseded snapshots',
          numeric: true,
          render: (r) => r.superseded_snapshots.length,
        },
        {
          key: 'versions',
          header: 'Versions',
          render: (r) =>
            `adapter ${r.adapter_version} · transform ${r.transformation_version} · code ${r.code_version}`,
        },
        { key: 'by', header: 'Trigger', render: (r) => r.triggered_by ?? '' },
        { key: 'err', header: 'Error', render: (r) => r.error_message ?? '' },
      ]}
      rows={runs.data}
      rowKey={(r) => r.run_id}
    />
  );
}
