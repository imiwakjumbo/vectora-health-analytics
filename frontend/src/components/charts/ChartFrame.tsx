import { useId, type ReactNode } from 'react';

export interface ChartFrameProps {
  title: string;
  /** text alternative: what the chart shows and the main takeaway */
  summary: string;
  height: number;
  children: ReactNode;
  /** optional legend rendered below the chart */
  legend?: ReactNode;
  /** the data behind the chart, shown in a <details> "View data table" */
  table?: ReactNode;
  tableLabel?: string;
  caption?: string;
}

/**
 * Chart container: <figure role="img"> with an aria-label summary (WCAG 1.1.1), a visible
 * caption and a collapsible data table so the information is never conveyed by colour alone.
 */
export function ChartFrame({
  title,
  summary,
  height,
  children,
  legend,
  table,
  tableLabel,
  caption,
}: ChartFrameProps) {
  const id = useId();
  return (
    <figure className="chart" aria-labelledby={`${id}-title`}>
      <div className="card-title">
        <h3 id={`${id}-title`}>{title}</h3>
      </div>
      <div
        role="img"
        aria-label={summary}
        aria-describedby={table ? `${id}-desc` : undefined}
        style={{ height }}
      >
        {children}
      </div>
      {legend}
      {caption ? <figcaption>{caption}</figcaption> : null}
      {table ? (
        <>
          <details className="data-table">
            <summary>{tableLabel ?? 'View data table'}</summary>
            <div>{table}</div>
          </details>
          <p className="sr-only" id={`${id}-desc`}>
            {summary}
          </p>
        </>
      ) : null}
    </figure>
  );
}
