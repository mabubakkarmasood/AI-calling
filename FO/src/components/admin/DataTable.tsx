import { type ReactNode } from 'react';
import { ChevronLeft, ChevronRight, ArrowUp, ArrowDown, ArrowUpDown } from 'lucide-react';

export interface Column<T> {
  key: string;
  header: string;
  render?: (row: T) => ReactNode;
  className?: string;
  /** If set, header is clickable to sort (server-driven; parent passes sortBy/sortDir/onSortColumn) */
  sortKey?: string;
}

interface DataTableProps<T> {
  columns: Column<T>[];
  data: T[];
  loading?: boolean;
  page?: number;
  totalPages?: number;
  onPageChange?: (page: number) => void;
  /** Where to render built-in pagination. Use `none` when using AdminPagination above the table. */
  paginationAt?: 'top' | 'bottom' | 'both' | 'none';
  emptyMessage?: string;
  onRowClick?: (row: T) => void;
  sortBy?: string | null;
  sortDir?: 'asc' | 'desc';
  onSortColumn?: (sortKey: string) => void;
}

function TablePagination({
  page,
  totalPages,
  onPageChange,
}: {
  page: number;
  totalPages: number;
  onPageChange: (page: number) => void;
}) {
  return (
    <div className="flex items-center justify-between px-4 py-3 border-b border-gray-100 dark:border-gray-700/60">
      <span className="text-sm text-gray-500">Page {page} of {totalPages}</span>
      <div className="flex gap-2">
        <button
          onClick={() => onPageChange(page - 1)}
          disabled={page <= 1}
          className="p-1.5 rounded-lg border border-gray-200 dark:border-gray-700 disabled:opacity-30 hover:bg-gray-100 dark:hover:bg-gray-800"
        >
          <ChevronLeft className="w-4 h-4" />
        </button>
        <button
          onClick={() => onPageChange(page + 1)}
          disabled={page >= totalPages}
          className="p-1.5 rounded-lg border border-gray-200 dark:border-gray-700 disabled:opacity-30 hover:bg-gray-100 dark:hover:bg-gray-800"
        >
          <ChevronRight className="w-4 h-4" />
        </button>
      </div>
    </div>
  );
}

export default function DataTable<T extends Record<string, any>>({
  columns, data, loading, page, totalPages, onPageChange, paginationAt = 'bottom', emptyMessage, onRowClick,
  sortBy, sortDir, onSortColumn,
}: DataTableProps<T>) {
  if (loading) {
    return (
      <div className="flex items-center justify-center h-48">
        <div className="w-6 h-6 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div>
      {page && totalPages && totalPages > 1 && onPageChange && (paginationAt === 'top' || paginationAt === 'both') && (
        <TablePagination page={page} totalPages={totalPages} onPageChange={onPageChange} />
      )}
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-200 dark:border-gray-700">
              {columns.map((col) => (
                <th key={col.key} className={`text-left py-3 px-4 font-medium text-gray-500 dark:text-gray-400 ${col.className || ''}`}>
                  {col.sortKey && onSortColumn ? (
                    <button
                      type="button"
                      className="inline-flex items-center gap-1.5 -ml-1 px-1 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800/80 hover:text-gray-700 dark:hover:text-gray-200 transition-colors text-left w-full"
                      onClick={(e) => {
                        e.stopPropagation();
                        onSortColumn(col.sortKey!);
                      }}
                    >
                      <span>{col.header}</span>
                      {sortBy === col.sortKey ? (
                        sortDir === 'asc' ? (
                          <ArrowUp className="w-3.5 h-3.5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden />
                        ) : (
                          <ArrowDown className="w-3.5 h-3.5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden />
                        )
                      ) : (
                        <ArrowUpDown className="w-3.5 h-3.5 shrink-0 opacity-35" aria-hidden />
                      )}
                    </button>
                  ) : (
                    col.header
                  )}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.length === 0 ? (
              <tr>
                <td colSpan={columns.length} className="text-center py-12 text-gray-400">
                  {emptyMessage || 'No data found'}
                </td>
              </tr>
            ) : (
              data.map((row, idx) => (
                <tr
                  key={idx}
                  onClick={() => onRowClick?.(row)}
                  className={`border-b border-gray-100 dark:border-gray-800 ${onRowClick ? 'cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-800/50' : ''}`}
                >
                  {columns.map((col) => (
                    <td key={col.key} className={`py-3 px-4 text-gray-700 dark:text-gray-300 ${col.className || ''}`}>
                      {col.render ? col.render(row) : String(row[col.key] ?? '')}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
      {page && totalPages && totalPages > 1 && onPageChange && (paginationAt === 'bottom' || paginationAt === 'both') && (
        <div className="flex items-center justify-between mt-4 px-4 pb-1">
          <span className="text-sm text-gray-500">Page {page} of {totalPages}</span>
          <div className="flex gap-2">
            <button
              onClick={() => onPageChange(page - 1)}
              disabled={page <= 1}
              className="p-1.5 rounded-lg border border-gray-200 dark:border-gray-700 disabled:opacity-30 hover:bg-gray-100 dark:hover:bg-gray-800"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <button
              onClick={() => onPageChange(page + 1)}
              disabled={page >= totalPages}
              className="p-1.5 rounded-lg border border-gray-200 dark:border-gray-700 disabled:opacity-30 hover:bg-gray-100 dark:hover:bg-gray-800"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
