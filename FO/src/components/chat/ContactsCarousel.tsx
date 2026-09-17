import { useEffect, useState } from 'react';
import { ChevronLeft, ChevronRight } from 'lucide-react';

export type CarouselChip = {
  id: string;
  label: string;
  value: string;
};

type Props = {
  title: string;
  emptyMessage: string;
  items: CarouselChip[];
  selectedValue: string | null;
  onSelect: (value: string | null) => void;
  activeClassName?: string;
};

export default function ContactsCarousel({
  title,
  emptyMessage,
  items,
  selectedValue,
  onSelect,
  activeClassName = 'border-primary-400 bg-primary-50 text-primary-700 dark:bg-primary-900/30 dark:text-primary-300',
}: Props) {
  const [page, setPage] = useState(0);
  const pageSize = 8;
  const pages = Math.max(1, Math.ceil(items.length / pageSize));
  const slice = items.slice(page * pageSize, page * pageSize + pageSize);

  useEffect(() => {
    setPage(0);
  }, [items.length, selectedValue]);

  if (items.length === 0) {
    return <p className="text-xs text-gray-500 px-1">{emptyMessage}</p>;
  }

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between gap-2 px-1">
        <p className="text-xs font-medium text-gray-500 uppercase tracking-wide">{title}</p>
        <div className="flex items-center gap-1">
          <button
            type="button"
            className="p-1 rounded hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40"
            disabled={page === 0}
            onClick={() => setPage((p) => Math.max(0, p - 1))}
            aria-label="Previous page"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <span className="text-xs text-gray-400 tabular-nums">
            {page + 1}/{pages}
          </span>
          <button
            type="button"
            className="p-1 rounded hover:bg-gray-100 dark:hover:bg-gray-800 disabled:opacity-40"
            disabled={page >= pages - 1}
            onClick={() => setPage((p) => Math.min(pages - 1, p + 1))}
            aria-label="Next page"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>
      </div>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => onSelect(null)}
          className={`text-xs px-3 py-1.5 rounded-full border transition-colors ${
            selectedValue === null
              ? activeClassName
              : 'border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-400 hover:border-gray-300'
          }`}
        >
          All
        </button>
        {slice.map((item) => (
          <button
            key={item.id}
            type="button"
            onClick={() => onSelect(item.value)}
            className={`text-xs px-3 py-1.5 rounded-full border transition-colors max-w-[11rem] truncate ${
              selectedValue === item.value
                ? activeClassName
                : 'border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-400 hover:border-gray-300'
            }`}
            title={item.label}
          >
            {item.label}
          </button>
        ))}
      </div>
    </div>
  );
}
