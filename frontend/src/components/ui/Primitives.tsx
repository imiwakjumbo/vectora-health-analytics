import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';
import type { SnapshotRef } from '../../api/types';
import { shortSha } from '../../lib/format';

export function Page({
  title,
  lead,
  children,
  className,
}: {
  title: string;
  lead?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <main id="main" className={`page container ${className ?? ''}`} tabIndex={-1}>
      <div className="page-head">
        <h1>{title}</h1>
        {lead ? typeof lead === 'string' ? <p>{lead}</p> : lead : null}
      </div>
      {children}
    </main>
  );
}

export function Section({
  title,
  children,
  actions,
}: {
  title: string;
  children: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <section
      className="section"
      aria-labelledby={`h-${title.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`}
    >
      <div className="card-title">
        <h2 id={`h-${title.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}`}>{title}</h2>
        {actions}
      </div>
      {children}
    </section>
  );
}

export function Card({
  title,
  children,
  className,
  actions,
}: {
  title?: string;
  children: ReactNode;
  className?: string;
  actions?: ReactNode;
}) {
  const id = title
    ? `h-${title.replace(/[^a-z0-9]+/gi, '-').toLowerCase()}-${Math.abs(hash(title))}`
    : undefined;
  return (
    <section className={`card ${className ?? ''}`} aria-labelledby={id}>
      {title ? (
        <div className="card-title">
          <h2 id={id}>{title}</h2>
          {actions}
        </div>
      ) : null}
      {children}
    </section>
  );
}

function hash(s: string): number {
  let h = 0;
  for (let i = 0; i < s.length; i++) h = (h * 31 + s.charCodeAt(i)) | 0;
  return h;
}

export function Kpi({ value, label, hint }: { value: ReactNode; label: ReactNode; hint?: string }) {
  return (
    <div className="kpi">
      <span className="kpi-value">{value}</span>
      <span className="kpi-label">{label}</span>
      {hint ? <span className="kpi-hint">{hint}</span> : null}
    </div>
  );
}

type NoticeTone = 'info' | 'warn' | 'danger' | 'ok' | 'neutral';

export function Notice({
  tone = 'info',
  label,
  children,
}: {
  tone?: NoticeTone;
  label?: string;
  children: ReactNode;
}) {
  return (
    <div
      className={`notice ${tone}`}
      role={tone === 'danger' || tone === 'warn' ? 'alert' : 'note'}
    >
      {label ? <strong>{label}</strong> : null}
      {typeof children === 'string' ? <p>{children}</p> : children}
    </div>
  );
}

export function Badge({ status = 'info', children }: { status?: string; children?: ReactNode }) {
  return <span className={`badge ${status.toLowerCase()}`}>{children ?? status}</span>;
}

export function Warnings({ items }: { items: string[] | undefined | null }) {
  if (!items || items.length === 0) return null;
  return (
    <ul className="warnings" aria-label="Caveats">
      {items.map((w) => (
        <li key={w}>{w}</li>
      ))}
    </ul>
  );
}

export function Provenance({ snapshots }: { snapshots: SnapshotRef[] | undefined | null }) {
  if (!snapshots || snapshots.length === 0) return null;
  return (
    <div className="provenance">
      Source snapshots
      <ul>
        {snapshots.map((s) => (
          <li key={s.snapshot_id}>
            <Link to="/data" title={`snapshot ${s.snapshot_id}`}>
              {s.source_id} · {s.dataset_ref}
            </Link>{' '}
            · sha256 <span className="mono">{shortSha(s.raw_sha256)}</span> ·{' '}
            {new Date(s.retrieved_at).toLocaleDateString('en-GB', { timeZone: 'UTC' })}
          </li>
        ))}
      </ul>
    </div>
  );
}

export function Definitions({ items }: { items: [string, ReactNode][] }) {
  return (
    <dl className="dl">
      {items.map(([term, definition]) => (
        <div key={term} style={{ display: 'contents' }}>
          <dt>{term}</dt>
          <dd>{definition}</dd>
        </div>
      ))}
    </dl>
  );
}

export function CsvLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <a className="btn ghost btn-sm" href={href} download>
      ↓ {children}
    </a>
  );
}
