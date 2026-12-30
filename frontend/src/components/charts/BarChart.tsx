import type { ReactNode } from 'react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { TooltipContentProps } from 'recharts';
import { formatAxis, formatValue } from '../../lib/format';
import { ChartFrame } from './ChartFrame';
import { AXIS, GRID, STATUS_COLOUR } from './palette';

export interface BarDatum {
  key: string;
  label: string;
  value: number;
  status: string;
  /** when true, drawn in the "not available" colour */
  muted?: boolean;
}

/** Horizontal bars for area ranking: a dotted reference line marks the England benchmark. */
export function RankBarChart({
  title,
  summary,
  data,
  unit,
  benchmark,
  benchmarkLabel,
  height,
  table,
}: {
  title: string;
  summary: string;
  data: BarDatum[];
  unit: string | null;
  benchmark?: number | null;
  benchmarkLabel?: string;
  height?: number;
  table: ReactNode;
}) {
  const h = height ?? Math.max(220, Math.min(900, data.length * 26 + 60));
  return (
    <ChartFrame
      title={title}
      summary={`${summary} Horizontal axis: ${unit ?? 'value'}${unit ? ` (${unit})` : ''}. Vertical axis: area.`}
      height={h}
      caption={
        benchmarkLabel && benchmark != null
          ? `${benchmarkLabel}: ${formatValue(benchmark, unit)}${unit ? ` ${unit}` : ''} (dotted line).`
          : undefined
      }
      table={table}
    >
      <ResponsiveContainer width="100%" height="100%">
        {/* Recharts' built-in accessibility layer is off (see TrendLineChart); axis props
            are never given aria-label because Recharts spreads them onto SVG <line> elements. */}
        <BarChart
          data={data}
          layout="vertical"
          accessibilityLayer={false}
          margin={{ top: 4, right: 48, bottom: 4, left: 8 }}
        >
          <CartesianGrid stroke={GRID} horizontal={false} />
          <XAxis type="number" tick={{ fontSize: 11, fill: AXIS }} tickFormatter={formatAxis} />
          <YAxis
            type="category"
            dataKey="label"
            width={150}
            tick={{ fontSize: 11, fill: AXIS }}
            axisLine={{ stroke: AXIS }}
            tickLine={false}
          />
          <Tooltip cursor={{ fill: 'rgba(11,42,74,0.06)' }} content={<BarTooltip unit={unit} />} />
          {benchmark != null ? (
            <ReferenceLine
              x={benchmark}
              stroke="#a4161a"
              strokeDasharray="2 3"
              label={{
                value: benchmarkLabel ?? 'benchmark',
                position: 'top',
                fill: '#a4161a',
                fontSize: 11,
              }}
            />
          ) : null}
          <Bar dataKey="value" radius={[0, 3, 3, 0]} isAnimationActive={false}>
            {data.map((d) => (
              <Cell
                key={d.key}
                fill={
                  d.muted
                    ? STATUS_COLOUR.not_published
                    : d.status === 'observed'
                      ? '#1f4e8c'
                      : (STATUS_COLOUR[d.status] ?? STATUS_COLOUR.missing)
                }
              />
            ))}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}

interface BarTipProps extends Partial<TooltipContentProps<number, string>> {
  unit: string | null;
}

function BarTooltip({ active, payload, unit }: BarTipProps) {
  const first = payload?.[0];
  const row = first?.payload as { label: string } | undefined;
  if (!active || !row) return null;
  return (
    <div className="recharts-default-tooltip">
      <strong>{row.label}</strong>
      <div>
        {formatValue(Number(first?.value), unit)}
        {unit ? ` ${unit}` : ''}
      </div>
    </div>
  );
}
