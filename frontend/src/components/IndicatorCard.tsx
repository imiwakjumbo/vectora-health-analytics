import type { IndicatorOut, IndicatorEnvelope } from '../api/types';
import { formatNumber, NATION_LABEL } from '../lib/format';
import { Warnings } from './ui/Primitives';
import { ScrollRegion } from './ui/ScrollRegion';

/** Definition panel: unit, type, period convention, scope, comparability note, licence. */
export function IndicatorCard({
  indicator,
  warnings,
}: {
  indicator: IndicatorOut | IndicatorEnvelope | null;
  warnings?: string[];
}) {
  if (!indicator) return null;
  const coverage = indicator && 'coverage' in indicator ? (indicator.coverage ?? []) : [];
  const definition = 'definition' in indicator ? indicator.definition : undefined;
  return (
    <div className="stack-5">
      <div className="card">
        <h2>{indicator.name}</h2>
        <dl className="dl">
          <dt>Unit</dt>
          <dd>{indicator.unit ?? '–'}</dd>
          <dt>Value type</dt>
          <dd>{indicator.value_type ?? indicator.estimate_type ?? '–'}</dd>
          <dt>Period convention</dt>
          <dd>{indicator.year_type ?? '–'}</dd>
          <dt>Nation scope</dt>
          <dd>{NATION_LABEL[indicator.nation_scope] ?? indicator.nation_scope}</dd>
          <dt>Definition</dt>
          <dd>{definition ?? 'Not supplied by the source.'}</dd>
          {indicator.comparability_note ? (
            <>
              <dt>Comparability</dt>
              <dd>{indicator.comparability_note}</dd>
            </>
          ) : null}
          {indicator.data_source_note ? (
            <>
              <dt>Data source</dt>
              <dd>{indicator.data_source_note}</dd>
            </>
          ) : null}
          {indicator.license_note ? (
            <>
              <dt>Licence</dt>
              <dd>{indicator.license_note}</dd>
            </>
          ) : null}
        </dl>
      </div>
      {coverage.length ? (
        <ScrollRegion label="Coverage by period type">
          <table className="table">
            <caption>Coverage by period type</caption>
            <thead>
              <tr>
                <th scope="col">Period range</th>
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
                  Missing
                </th>
                <th scope="col">Periods</th>
              </tr>
            </thead>
            <tbody>
              {coverage.map((c) => (
                <tr key={`${c.geo_type}-${c.period_range_years}`}>
                  <td>{c.period_range_years === 1 ? '1 year' : `${c.period_range_years} years`}</td>
                  <td className="num">
                    {c.areas_with_data} / {c.total_areas}
                  </td>
                  <td className="num">{formatNumber(c.n_observed)}</td>
                  <td className="num">{formatNumber(c.n_suppressed)}</td>
                  <td className="num">{formatNumber(c.n_missing + c.n_not_published)}</td>
                  <td>
                    {c.first_period_start}–{c.last_period_start}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollRegion>
      ) : null}
      <Warnings items={warnings} />
    </div>
  );
}

export function ProvenanceBlock({ snapshotRefs }: { snapshotRefs: string[] }) {
  return (
    <div className="provenance">
      Snapshots this result was computed from:
      <ul>
        {snapshotRefs.map((s) => (
          <li key={s}>
            <code>{s}</code>
          </li>
        ))}
      </ul>
    </div>
  );
}
