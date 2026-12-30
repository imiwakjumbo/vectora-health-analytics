import { ORIGINAL_ASSETS } from '../brand/brand';
import { Notice, Section } from '../components/ui/Primitives';
import { ErrorState, Loading } from '../components/ui/State';
import { useDocumentTitle } from '../lib/title';
import { useApi } from '../lib/useApi';
import type { Readiness } from '../api/types';
import { formatDateTime, formatNumber } from '../lib/format';
import { useEffect, useState } from 'react';

interface Manifest {
  assets: {
    role: string;
    original_file: string;
    sha256: string;
    dimensions: number[];
    mode: string;
    aspect_ratio: number;
  }[];
}

const ROLE_LABEL: Record<string, string> = {
  square: 'Square logo (primary identity, icons, favicon)',
  banner: 'Banner (landing hero, README)',
  transparent: 'Transparent wordmark (header and footer)',
};
const USED_IN: Record<string, string> = {
  square: 'index.html favicons and web manifest, site header/footer marks (vectora-square-*)',
  banner: 'Overview page hero (components/brand/Hero.tsx) and GitHub README',
  transparent: 'Site header and footer (components/brand/Header.tsx, Footer.tsx)',
};

export function AboutPage() {
  useDocumentTitle('About');
  const [manifest, setManifest] = useState<Manifest | null>(null);
  const [manifestError, setManifestError] = useState<Error | null>(null);
  useEffect(() => {
    fetch('/brand/brand_asset_manifest.json')
      .then((r) => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then(setManifest)
      .catch((e: unknown) => setManifestError(e instanceof Error ? e : new Error(String(e))));
  }, []);
  const ready = useApi<Readiness>('/health/ready', '/health/ready');
  const [assets, setAssets] = useState<
    { path: string; ok: boolean; width?: number; height?: number }[]
  >([]);
  useEffect(() => {
    let active = true;
    Promise.all(
      ORIGINAL_ASSETS.map(
        (path) =>
          new Promise<{ path: string; ok: boolean; width?: number; height?: number }>((resolve) => {
            const img = new Image();
            img.onload = () =>
              resolve({ path, ok: true, width: img.naturalWidth, height: img.naturalHeight });
            img.onerror = () => resolve({ path, ok: false });
            img.src = path;
          }),
      ),
    )
      .then((r) => {
        if (active) setAssets(r);
      })
      .catch(() => undefined);
    return () => {
      active = false;
    };
  }, []);
  return (
    <main id="main" className="page container" tabIndex={-1}>
      <div className="page-head">
        <h1>About VECTORA</h1>
        <p>
          Engineering Intelligence from Health Data: a UK-first public-health analytics application
          built for reproducibility, provenance and honest statistics.
        </p>
      </div>
      <div className="grid-2 equal section">
        <Section title="What this is">
          <p>
            A full-stack analytics service: versioned ingestion from official statistics publishers
            into PostgreSQL, an analytical API behind typed, bounded endpoints, and this React front
            end. It is research and portfolio software, not an official publication and not a
            medical device.
          </p>
          <Notice tone="warn">
            Not clinical advice. Not individual risk. Correlation is not causation.
          </Notice>
          <p>
            Source code: MIT licence. Data remain under their source licences (OGL v3 for UK
            sources, CC BY 4.0 for the World Bank).
          </p>
        </Section>
        <Section title="Service status">
          {ready.error ? (
            <ErrorState error={ready.error} onRetry={ready.retry} />
          ) : !ready.data ? (
            <Loading />
          ) : (
            <dl className="dl">
              <dt>Status</dt>
              <dd>{ready.data.status}</dd>
              <dt>Version</dt>
              <dd>
                {ready.data.version} ({ready.data.environment})
              </dd>
              <dt>Database</dt>
              <dd>{ready.data.database.version ? 'reachable' : 'unavailable'}</dd>
              <dt>Observations</dt>
              <dd>{formatNumber(Number(ready.data.checks.observations))}</dd>
              <dt>Geographies</dt>
              <dd>{formatNumber(Number(ready.data.checks.geographies))}</dd>
              <dt>Latest ingestion</dt>
              <dd>{formatDateTime(String(ready.data.checks.latest_ingestion_run))}</dd>
            </dl>
          )}
        </Section>
      </div>
      <Section title="Visual identity">
        <p>
          The three approved brand assets, used unaltered (derivatives are aspect-preserving resizes
          only; nothing is stretched, cropped or recoloured).
        </p>
        {manifest ? (
          <div className="grid">
            {manifest.assets.map((a) => (
              <figure key={a.role} className="card">
                <img
                  src={a.original_file.replace('frontend/public', '')}
                  alt={`${a.role} brand asset`}
                  width={a.dimensions[0]}
                  height={a.dimensions[1]}
                  style={{ width: '100%', height: 'auto', objectFit: 'contain' }}
                />
                <figcaption>
                  <strong>{ROLE_LABEL[a.role] ?? a.role}</strong> · {a.dimensions[0]}×
                  {a.dimensions[1]} {a.mode} · sha256 <code>{a.sha256.slice(0, 16)}…</code>
                  <br />
                  <span className="small muted">Used in: {USED_IN[a.role]}</span>
                </figcaption>
              </figure>
            ))}
          </div>
        ) : manifestError ? (
          <Notice tone="warn">
            The brand asset manifest could not be loaded; the assets are still in use across the
            application.
          </Notice>
        ) : (
          <Loading />
        )}
        <h3>Asset check in this build</h3>
        {assets.length === 0 ? (
          <Loading />
        ) : (
          <ul className="warnings">
            {assets.map((a) => (
              <li key={a.path}>
                {a.ok ? 'Loaded' : 'MISSING'}: <code>{a.path}</code>
                {a.ok ? ` (${a.width}×${a.height})` : ''}
              </li>
            ))}
          </ul>
        )}
      </Section>
    </main>
  );
}
