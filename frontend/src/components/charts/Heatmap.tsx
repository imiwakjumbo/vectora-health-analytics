import type { CoverageMatrix } from '../../api/types';
import { STATUS_COLOUR } from './palette';
import { ScrollRegion } from '../ui/ScrollRegion';

const STATUS_TEXT: Record<string, string> = {
  observed: 'observed',
  suppressed: 'suppressed',
  missing: 'missing',
  not_published: 'not published',
};

function ariaFor(code: string | null): string {
  return code ? (STATUS_TEXT[code] ?? code.replaceAll('_', ' ')) : 'no row';
}

/** Area x period status heat map as a real <table>: each cell's text is its status (colour is redundant). */
export function StatusHeatmap({ matrix }: { matrix: CoverageMatrix }) {
  const cols = matrix.periods;
  const width = cols.length > 30 ? 28 : cols.length > 15 ? 34 : 44;
  return (
    <ScrollRegion label="Area by period data-status grid">
      <table className="heatmap" aria-label="Area by period data-status grid">
        <thead>
          <tr>
            <th scope="col">Area</th>
            {cols.map((p) => (
              <th key={p} scope="col">
                <span aria-hidden="true">{String(p).slice(2)}</span>
                <span className="sr-only">{p}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {matrix.rows.map((row) => (
            <tr key={row.geo_code}>
              <th scope="row">
                {row.geo_name} <span className="sr-only">({row.geo_code})</span>
              </th>
              {row.statuses.map((st, i) => (
                <td key={i}>
                  <span
                    className="cell"
                    style={{
                      background: st ? (STATUS_COLOUR[st] ?? '#ccc') : 'transparent',
                      width,
                      border:
                        st === 'suppressed'
                          ? '2px dashed #7a4d00'
                          : st === 'missing'
                            ? '2px solid #8a3f00'
                            : undefined,
                    }}
                    title={ariaFor(st)}
                  />
                  <span className="sr-only">{ariaFor(st)}</span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="heatmap-legend">
        {Object.entries(STATUS_TEXT).map(([code, label]) => (
          <span key={code} className="key">
            <span
              className="swatch"
              style={{ background: STATUS_COLOUR[code] }}
              aria-hidden="true"
            />{' '}
            {label}
          </span>
        ))}
      </div>
    </ScrollRegion>
  );
}
