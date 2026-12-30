import type { ReactNode } from 'react';
import { describeError } from '../../api/client';

export function Loading({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="state" role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{label}…</span>
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="state">
      <h3>{title}</h3>
      {children ? <p className="small muted">{children}</p> : null}
    </div>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  const info = describeError(error);
  return (
    <div className="state" role="alert">
      <h3>{info.title}</h3>
      {info.detail ? <p className="small">{info.detail}</p> : null}
      <p className="xs muted">
        Error code <code>{info.code}</code>
        {info.requestId ? (
          <>
            {' '}
            · request id <code>{info.requestId}</code>
          </>
        ) : null}
        . Quote these when reporting a problem.
      </p>
      {onRetry ? (
        <button type="button" className="btn secondary btn-sm" onClick={onRetry}>
          Try again
        </button>
      ) : null}
    </div>
  );
}
