import type { TrendPoint } from '../../api/types';
import { formatDecimal, statusLabel } from '../../lib/format';
import { Badge } from '../ui/Primitives';
import { DataTable, type Column } from '../ui/DataTable';

/** Data table behind the charts: the accessible alternative to every line chart. */
export function TrendTable({
  points,
  unit,
  caption = 'Time series values',
}: {
  points: TrendPoint[];
  unit: string | null;
  caption?: string;
}) {
  const columns: Column<TrendPoint>[] = [
    {
      key: 'period',
      header: 'Period',
      render: (p) => p.period_label,
      sortValue: (p) => p.period_start_year,
    },
    {
      key: 'value',
      header: `Value (${unit ?? ''})`,
      numeric: true,
      render: (p) => (p.status === 'observed' && p.value != null ? formatDecimal(p.value) : '–'),
      sortValue: (p) => p.value,
    },
    {
      key: 'ci',
      header: '95% CI',
      render: (p) =>
        p.lower_ci_95 != null && p.upper_ci_95 != null
          ? `${formatDecimal(p.lower_ci_95)} – ${formatDecimal(p.upper_ci_95)}`
          : '–',
    },
    {
      key: 'status',
      header: 'Status',
      render: (p) => <Badge status={p.status}>{statusLabel(p.status)}</Badge>,
      sortValue: (p) => p.status,
    },
    {
      key: 'flags',
      header: 'Flags',
      render: (p) =>
        `${p.is_provisional ? 'provisional ' : ''}${p.is_proxy ? 'proxy (combined areas)' : ''}`,
    },
    { key: 'note', header: 'Source note', render: (p) => p.value_note ?? '' },
  ];
  return (
    <DataTable caption={caption} columns={columns} rows={points} rowKey={(p) => p.period_label} />
  );
}
