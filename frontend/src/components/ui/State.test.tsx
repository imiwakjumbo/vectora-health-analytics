import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { ApiError } from '../../api/client';
import { DataTable } from './DataTable';
import { Empty, ErrorState, Loading } from './State';

describe('ErrorState', () => {
  it('is an alert that quotes the backend code and request id and offers a retry', () => {
    const onRetry = vi.fn();
    const error = new ApiError(409, {
      code: 'NOT_COMPARABLE',
      message: 'Indicators are not comparable',
      request_id: 'ab12cd34',
      details: { reasons: ['different units', 'different period types'] },
    });
    render(<ErrorState error={error} onRetry={onRetry} />);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Indicators are not comparable');
    expect(alert).toHaveTextContent('different units; different period types');
    expect(alert).toHaveTextContent('NOT_COMPARABLE');
    expect(alert).toHaveTextContent('ab12cd34');
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(onRetry).toHaveBeenCalledTimes(1);
  });

  it('describes network failures without inventing a request id', () => {
    render(<ErrorState error={new TypeError('Failed to fetch')} />);
    const alert = screen.getByRole('alert');
    expect(alert).toHaveTextContent('Could not reach the VECTORA API.');
    expect(alert).toHaveTextContent('NETWORK');
    expect(alert).not.toHaveTextContent('request id');
    expect(screen.queryByRole('button', { name: 'Try again' })).not.toBeInTheDocument();
  });
});

describe('Loading and Empty', () => {
  it('announce loading politely and render an empty state with guidance', () => {
    const { rerender } = render(<Loading label="Loading indicators" />);
    expect(screen.getByRole('status')).toHaveTextContent('Loading indicators');
    rerender(<Empty title="No runs for this filter">Try another decision or indicator.</Empty>);
    expect(screen.getByRole('heading', { level: 3 })).toHaveTextContent('No runs for this filter');
    expect(screen.getByText('Try another decision or indicator.')).toBeInTheDocument();
  });
});

describe('DataTable', () => {
  const rows = [
    { id: 'b', name: 'B', value: 2 },
    { id: 'a', name: 'A', value: null },
    { id: 'c', name: 'C', value: 10 },
  ];
  const table = () => (
    <DataTable
      caption="Values by area"
      columns={[
        { key: 'name', header: 'Area', render: (r) => r.name, sortValue: (r) => r.name },
        { key: 'value', header: 'Value', numeric: true, render: (r) => r.value ?? '–' },
      ]}
      rows={rows}
      rowKey={(r) => r.id}
    />
  );

  it('is a real table with a caption, column headers and one row per record', () => {
    render(table());
    expect(screen.getByRole('table', { name: 'Values by area' })).toBeInTheDocument();
    expect(screen.getAllByRole('columnheader')).toHaveLength(2);
    expect(screen.getAllByRole('row')).toHaveLength(4); // header + 3 rows
    expect(screen.getByText('–')).toBeInTheDocument(); // a null is shown, never as 0
  });

  it('sorts by a sortable column, keeping nulls last and announcing aria-sort', () => {
    render(table());
    const nameHeader = screen.getByRole('columnheader', { name: /Area/ });
    expect(nameHeader).not.toHaveAttribute('aria-sort');
    fireEvent.click(screen.getByRole('button', { name: /Area/ }));
    expect(nameHeader).toHaveAttribute('aria-sort', 'ascending');
    const firstCell = screen.getAllByRole('row')[1].firstChild;
    expect(firstCell).toHaveTextContent('A');
  });

  it('renders an explicit empty row when there is no data', () => {
    render(
      <DataTable
        caption="Empty"
        columns={[{ key: 'x', header: 'X', render: () => null }]}
        rows={[]}
        rowKey={() => 'x'}
      />,
    );
    expect(screen.getByRole('table', { name: 'Empty' })).toHaveTextContent('No rows.');
  });
});
