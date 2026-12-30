import type { ReactNode } from 'react';
import {
  CartesianGrid,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  ScatterChart as RScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from 'recharts';
import type { TooltipContentProps } from 'recharts';
import type { AssociationPair } from '../../api/types';
import { formatAxis, formatValue } from '../../lib/format';
import { ChartFrame } from './ChartFrame';
import { AXIS, GRID, NAVY } from './palette';

/** X-Y scatter of two indicators across areas. Each point is one area; an association is not causal. */
export function ScatterPlot({
  title,
  summary,
  pairs,
  xUnit,
  yUnit,
  height = 380,
  table,
}: {
  title: string;
  summary: string;
  pairs: AssociationPair[];
  xUnit: string | null;
  yUnit: string | null;
  height?: number;
  table: ReactNode;
}) {
  const data = pairs
    .filter((p) => p.x != null && p.y != null)
    .map((p) => ({ ...p, x: p.x as number, y: p.y as number }));
  return (
    <ChartFrame
      title={title}
      summary={summary}
      height={height}
      caption="One point per area. Axes are the observed values; no regression line is drawn because the relationship is exploratory."
      table={table}
    >
      <ResponsiveContainer width="100%" height="100%">
        {/* Recharts' built-in accessibility layer is off (see TrendLineChart); axis props
            are never given aria-label because Recharts spreads them onto SVG <line> elements. */}
        <RScatterChart
          accessibilityLayer={false}
          margin={{ top: 12, right: 28, bottom: 12, left: 8 }}
        >
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis
            type="number"
            dataKey="x"
            name="x"
            tick={{ fontSize: 11, fill: AXIS }}
            axisLine={{ stroke: AXIS }}
            tickLine={false}
            tickFormatter={formatAxis}
            label={{
              value: xUnit ?? '',
              position: 'insideBottomRight',
              offset: -6,
              fontSize: 11,
              fill: AXIS,
            }}
          />
          <YAxis
            type="number"
            dataKey="y"
            name="y"
            tick={{ fontSize: 11, fill: AXIS }}
            axisLine={{ stroke: AXIS }}
            tickLine={false}
            width={72}
            tickFormatter={formatAxis}
            label={{
              value: yUnit ?? '',
              angle: -90,
              position: 'insideLeft',
              offset: 10,
              fontSize: 11,
              fill: AXIS,
            }}
          />
          <ZAxis range={[40, 40]} />
          <Tooltip
            cursor={{ strokeDasharray: '3 3' }}
            content={<ScatterTooltip xUnit={xUnit} yUnit={yUnit} />}
          />
          <ReferenceLine x={0} stroke={AXIS} ifOverflow="extendDomain" />
          <ReferenceLine y={0} stroke={AXIS} ifOverflow="extendDomain" />
          <Scatter data={data} fill={NAVY} isAnimationActive={false} shape="circle" />
        </RScatterChart>
      </ResponsiveContainer>
    </ChartFrame>
  );
}

interface ScatterTipProps extends Partial<TooltipContentProps<number, string>> {
  xUnit: string | null;
  yUnit: string | null;
}

function ScatterTooltip({ active, payload, xUnit, yUnit }: ScatterTipProps) {
  const row = payload?.[0]?.payload as { geo_name: string; x: number; y: number } | undefined;
  if (!active || !row) return null;
  return (
    <div className="recharts-default-tooltip">
      <strong>{row.geo_name}</strong>
      <div>
        x: {formatValue(row.x, xUnit, 3)}
        {xUnit ? ` ${xUnit}` : ''}
      </div>
      <div>
        y: {formatValue(row.y, yUnit, 3)}
        {yUnit ? ` ${yUnit}` : ''}
      </div>
    </div>
  );
}
