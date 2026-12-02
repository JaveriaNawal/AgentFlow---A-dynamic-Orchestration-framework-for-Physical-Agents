import type { ReactNode } from "react";

export type Column<T> = {
  header: string;
  /** What to show in this column for one row. */
  render: (row: T) => ReactNode;
  className?: string;
};

type Props<T> = {
  columns: Column<T>[];
  rows: T[];
  rowKey: (row: T) => string;
  onRowClick?: (row: T) => void;
  selectedKey?: string;
  empty?: string;
};

/** Table used by every registry screen: Agents, Tools, Models, MCP Servers and Logs. */
export default function Table<T>({ columns, rows, rowKey, onRowClick, selectedKey, empty = "Nothing here yet." }: Props<T>) {
  if (rows.length === 0) {
    return <p className="py-8 text-center text-sm text-muted">{empty}</p>;
  }

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-line text-xs uppercase tracking-wide text-muted">
            {columns.map((c) => (
              <th key={c.header} className={`px-3 py-2 font-medium ${c.className ?? ""}`}>
                {c.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => {
            const key = rowKey(row);
            return (
              <tr
                key={key}
                onClick={onRowClick ? () => onRowClick(row) : undefined}
                className={`border-b border-line last:border-0 ${onRowClick ? "cursor-pointer hover:bg-canvas" : ""} ${
                  key === selectedKey ? "bg-brand-soft" : ""
                }`}
              >
                {columns.map((c) => (
                  <td key={c.header} className={`px-3 py-3 ${c.className ?? ""}`}>
                    {c.render(row)}
                  </td>
                ))}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
