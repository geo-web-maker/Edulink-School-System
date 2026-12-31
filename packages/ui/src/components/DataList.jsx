import { EmptyState, ErrorState, Loading } from "./States.jsx"

/**
 * A table on wide screens and a stack of cards on phones (see .data-list CSS).
 * columns: [{ key, label, render?(row) }]. rows: null while loading.
 */
export default function DataList({ label, columns, rows, rowKey = (row) => row.id, error, onRetry, emptyTitle = "Nothing here yet", emptyHint, actions, selectedKey }) {
  if (error) return <ErrorState message={error} onRetry={onRetry} />
  if (rows === null || rows === undefined) return <Loading />
  if (!rows.length) return <EmptyState title={emptyTitle}>{emptyHint}</EmptyState>
  return (
    <div className="data-list__wrap">
      <table className="data-table data-list" aria-label={label}>
        <thead>
          <tr>
            {columns.map((column) => <th key={column.key} scope="col">{column.label}</th>)}
            {actions && <th scope="col"><span className="sr-only">Actions</span></th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={rowKey(row)} className={selectedKey === rowKey(row) ? "row--selected" : undefined}>
              {columns.map((column) => <td key={column.key} data-label={column.label}>{column.render ? column.render(row) : row[column.key] ?? "—"}</td>)}
              {actions && <td className="data-list__actions">{actions(row)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
