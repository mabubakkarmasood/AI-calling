import { ChevronLeft, ChevronRight, Loader2 } from 'lucide-react';

interface AdminPaginationProps {
  page: number;
  totalPages: number;
  total: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  loading?: boolean;
  className?: string;
}

export default function AdminPagination({
  page,
  totalPages,
  total,
  pageSize,
  onPageChange,
  loading = false,
  className = '',
}: AdminPaginationProps) {
  if (total <= 0) return null;

  const start = (page - 1) * pageSize + 1;
  const end = Math.min(page * pageSize, total);

  return (
    <div className={`flex items-center justify-between flex-wrap gap-3 ${className}`}>
      <p className="text-sm text-gray-500 dark:text-gray-400">
        {start.toLocaleString()}–{end.toLocaleString()} of {total.toLocaleString()}
        {' · '}
        Page {page} of {totalPages}
      </p>
      <div className="flex items-center gap-2">
        <button
          type="button"
          onClick={() => onPageChange(Math.max(1, page - 1))}
          disabled={page <= 1 || loading}
          className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-lg disabled:opacity-50 flex items-center gap-1 bg-white dark:bg-gray-800 hover:bg-gray-50 dark:hover:bg-gray-700/50 transition-colors"
        >
          <ChevronLeft className="w-4 h-4" /> Previous
        </button>
        <button
          type="button"
          onClick={() => onPageChange(Math.min(totalPages, page + 1))}
          disabled={page >= totalPages || loading}
          className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-lg disabled:opacity-50 flex items-center gap-1 bg-white dark:bg-gray-800 hover:bg-gray-50 dark:hover:bg-gray-700/50 transition-colors"
        >
          Next <ChevronRight className="w-4 h-4" />
        </button>
        {loading && <Loader2 className="w-4 h-4 animate-spin text-gray-400" aria-hidden />}
      </div>
    </div>
  );
}
