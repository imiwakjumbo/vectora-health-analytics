import type { ReactNode } from 'react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { TrendPoint } from '../../api/types';
import { formatAxis, formatValue } from '../../lib/format';
import { ChartFrame } from './ChartFrame';
import { AXIS, GRID, seriesColour, STATUS_COLOUR } from './palette';

export interface Series {
  key: string;
  label: string;
  points: TrendPoint[];
  /** when true the 95% interval band is drawn around the line */
  withBand?: boolean;
}

interface Row {
  year: number;
  [key: string]: number | string | null | undefined;
}

function toRows(series: Series[]): Row[] {
  const years = [...new Set(series.flatMap((s) => s.points.map((p) => p.period_start_year)))].sort(
    (a, b) => a - b,
  );
  return years.map((year) => {
    const row: Row = { year };
    for (const s of series) {
      const p = s.points.find((x) => x.period_start_year === year);
      row[s.key] = p?.status === 'observed' && p.value != null ? p.value : null;
      row[`${s.key}__lo`] = p?.lower_ci_95 ?? null;
      row[`${s.key}__hi`] = p?.upper_ci_95 ?? null;
      row[`${s.key}__status`] = p?.status ?? null;
      row[`${s.key}__note`] = p?.value_note ?? null;
    }
    return row;
  });
}

interface TipItem {
  dataKey: string | number;
  name: string | number;
  value: number | null;
  color: string;
  payload: Row;
}

function TooltipBox({
  active,
  payload,
  label,
  unit,
}: {
  active?: boolean;
  payload?: TipItem[];
  label?: string | number;
  unit: string | null;
}) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  return (
    <div className="recharts-default-tooltip" role="tooltip">
      <table className="table">
        <caption className="sr-only">Values for {label}</caption>
        <tbody>
          {payload.map((p) => (
            <tr key={p.dataKey}>
              <td>
                <span
                  className="swatch"
                  style={{
                    background: p.color,
                    display: 'inline-block',
                    width: 12,
                    height: 12,
                    borderRadius: 3,
                  }}
                />{' '}
                {p.name}
              </td>
              <td className="num">
                {row[`${p.dataKey}__status`] === 'observed'
                  ? `${formatValue(p.value, unit)}${unit ? ` ${unit}` : ''}`
                  : String(row[`${p.dataKey}__status`] ?? '').replaceAll('_', ' ')}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Time series with gaps preserved (connectNulls=false): a missing or suppressed period breaks the line. */
export function TrendLineChart({
  title,
  summary,
  series,
  unit,
  height = 340,
  table,
}: {
  title: string;
  summary: string;
  series: Series[];
  unit: string | null;
  height?: number;
  table: ReactNode;
}) {
  const rows = toRows(series);
  return (
    <ChartFrame
      title={title}
      summary={`${summary} Horizontal axis: period start year. Vertical axis: ${
        unit ?? 'value'
      }${unit ? ` (${unit})` : ''}.`}
      height={height}
      caption="A missing, suppressed or not-published period is shown as a break in the line; nothing is interpolated."
      legend={
        <ul className="chart-legend" aria-label="Series">
          {series.map((s, i) => (
            <li key={s.key} className="key">
              <span className="swatch line" style={{ background: seriesColour(i) }} />
              {s.label}
            </li>
          ))}
          <li className="key">
            <span className="swatch" style={{ background: STATUS_COLOUR.suppressed }} /> suppressed
            / missing (gap)
          </li>
        </ul>
      }
      table={table}
    >
      <ResponsiveContainer width="100%" height="100%">
        {/* Recharts' built-in accessibility layer is off: it gives the SVG surface
            role="application" and a tab stop inside this role="img" region. The chart's
            text alternative is the summary above plus the data table below. Axis props are
            never given aria-label: Recharts spreads them onto SVG <line> elements. */}
        <LineChart
          data={rows}
          accessibilityLayer={false}
          margin={{ top: 10, right: 24, bottom: 8, left: 8 }}
        >
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis
            dataKey="year"
            tick={{ fontSize: 11, fill: AXIS }}
            tickMargin={6}
            axisLine={{ stroke: AXIS }}
            tickLine={false}
            minTickGap={24}
          />
          <YAxis
            domain={['auto', 'auto']}
            tick={{ fontSize: 11, fill: AXIS }}
            axisLine={{ stroke: AXIS }}
            tickLine={false}
            width={72}
            tickFormatter={formatAxis}
          />
          <Tooltip
            content={<TooltipBox unit={unit} />}
            cursor={{ stroke: AXIS, strokeDasharray: '3 3' }}
          />
          {series.map((s, i) => (
            <Line
              key={s.key}
              type="linear"
              dataKey={s.key}
              name={s.label}
              stroke={seriesColour(i)}
              strokeWidth={s.withBand ? 2.5 : 2}
              strokeDasharray={i % 2 === 1 && series.length > 3 ? '6 3' : undefined}
              dot={{ r: 2.5, strokeWidth: 0, fill: seriesColour(i) }}
              activeDot={{ r: 5 }}
              connectNulls={false}
              isAnimationActive={false}
            />
          ))}
        </LineChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}
