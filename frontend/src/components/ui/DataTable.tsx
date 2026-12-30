import { useId, useMemo, useState, type ReactNode } from 'react';
import { ScrollRegion } from './ScrollRegion';

export interface Column<T> {
  key: string;
  header: string;
  render: (row: T) => ReactNode;
  /** value used for sorting; when absent the column is not sortable */
  sortValue?: (row: T) => number | string | null | undefined;
  numeric?: boolean;
  width?: string;
}

export interface DataTableProps<T> {
  caption: string;
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T, index: number) => string;
  dense?: boolean;
  maxHeight?: string;
  /** visually hidden heading id for aria-describedby, if any */
  describedBy?: string;
}

/** Accessible data table: a real <table>, sortable headers with aria-sort, sticky header, caption. */
export function DataTable<T>({
  caption,
  columns,
  rows,
  rowKey,
  maxHeight,
  describedBy,
}: DataTableProps<T>) {
  const [sort, setSort] = useState<{ key: string; dir: 'ascending' | 'descending' } | null>(null);
  const captionId = useId();

  const sorted = useMemo(() => {
    if (!sort) return rows;
    const column = columns.find((c) => c.key === sort.key);
    if (!column || !column.sortValue) return rows;
    const sv = column.sortValue;
    const direction = sort.dir === 'ascending' ? 1 : -1;
    return [...rows].sort((a, b) => {
      const va = sv(a);
      const vb = sv(b);
      if (va == null && vb == null) return 0;
      if (va == null) return 1; // nulls last in either direction
      if (vb == null) return -1;
      if (typeof va === 'number' && typeof vb === 'number') return (va - vb) * direction;
      return String(va).localeCompare(String(vb), 'en', { numeric: true }) * direction;
    });
  }, [rows, sort, columns]);

  return (
    <ScrollRegion
      label={`${caption} (scrollable)`}
      style={maxHeight ? { maxHeight, overflowY: 'auto' } : undefined}
    >
      <table className="table" aria-describedby={describedBy}>
        <caption id={captionId} className="sr-only">
          {caption}
        </caption>
        <thead>
          <tr>
            {columns.map((c) => {
              const sortable = Boolean(c.sortValue);
              const active = sort?.key === c.key;
              return (
                <th
                  key={c.key}
                  scope="col"
                  className={c.numeric ? 'num' : undefined}
                  style={c.width ? { width: c.width } : undefined}
                  aria-sort={
                    active ? (sort.dir === 'ascending' ? 'ascending' : 'descending') : undefined
                  }
                >
                  {sortable ? (
                    <button
                      type="button"
                      className="th-sort"
                      onClick={() =>
                        setSort((s) => ({
                          key: c.key,
                          dir:
                            s?.key === c.key && s.dir === 'ascending' ? 'descending' : 'ascending',
                        }))
                      }
                    >
                      {c.header}
                      <span aria-hidden="true">
                        {active ? (sort.dir === 'ascending' ? '▲' : '▼') : '↕'}
                      </span>
                    </button>
                  ) : (
                    c.header
                  )}
                </th>
              );
            })}
          </tr>
        </thead>
        <tbody>
          {sorted.map((row, i) => (
            <tr key={rowKey(row, i)}>
              {columns.map((c) => (
                <td key={c.key} className={c.numeric ? 'num' : undefined}>
                  {c.render(row)}
                </td>
              ))}
            </tr>
          ))}
          {sorted.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="muted">
                No rows.
              </td>
            </tr>
          ) : null}
        </tbody>
      </table>
    </ScrollRegion>
  );
}
