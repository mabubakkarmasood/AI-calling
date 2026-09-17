import { useEffect, useMemo, useState } from 'react';
import { ChevronLeft, ChevronRight, Plus, Trash2 } from 'lucide-react';

const PAGE_SIZE = 10;

export interface GoldPairRow {
  customer_message: string;
  assistant_reply: string;
  tags: string[];
  quality: string;
}

interface Props {
  rows: GoldPairRow[];
  onChange: (rows: GoldPairRow[]) => void;
  emptyMessage?: string;
}

const EMPTY_PAIR: GoldPairRow = {
  customer_message: '',
  assistant_reply: '',
  tags: [],
  quality: 'gold',
};

export default function GoldPairsTable({
  rows,
  onChange,
  emptyMessage = 'No examples yet — click Update from dashboard or add a row.',
}: Props) {
  const [page, setPage] = useState(1);

  const total = rows.length;
  const totalPages = Math.max(1, Math.ceil(Math.max(total, 1) / PAGE_SIZE));

  useEffect(() => {
    if (page > totalPages) {
      setPage(totalPages);
    }
  }, [page, totalPages]);

  const pageRows = useMemo(() => {
    if (total === 0) return [];
    const start = (page - 1) * PAGE_SIZE;
    return rows.slice(start, start + PAGE_SIZE).map((row, i) => ({
      row,
      globalIndex: start + i,
    }));
  }, [rows, page, total]);

  const updateRow = (globalIndex: number, patch: Partial<GoldPairRow>) => {
    onChange(rows.map((r, i) => (i === globalIndex ? { ...r, ...patch } : r)));
  };

  const removeRow = (globalIndex: number) => {
    onChange(rows.filter((_, i) => i !== globalIndex));
  };

  const addRow = () => {
    onChange([...rows, { ...EMPTY_PAIR }]);
    setPage(Math.ceil((rows.length + 1) / PAGE_SIZE));
  };

  const start = total === 0 ? 0 : (page - 1) * PAGE_SIZE + 1;
  const end = Math.min(page * PAGE_SIZE, total);

  return (
    <div className="space-y-3">
      <p className="text-xs text-gray-400 text-right">
        {total === 0 ? '0 rows' : `${start}–${end} of ${total} rows · Page ${page} of ${totalPages}`}
      </p>

      <div className="overflow-x-auto rounded-lg border border-gray-300 dark:border-gray-600">
        <table className="w-full min-w-[900px] border-collapse text-sm">
          <thead>
            <tr className="bg-gray-100 dark:bg-gray-800/80">
              <th className="w-12 border border-gray-300 dark:border-gray-600 px-2 py-2 text-xs font-semibold text-gray-600 dark:text-gray-300 text-center">
                #
              </th>
              <th className="border border-gray-300 dark:border-gray-600 px-3 py-2 text-xs font-semibold text-gray-700 dark:text-gray-200 text-left min-w-[160px]">
                Customer message
              </th>
              <th className="border border-gray-300 dark:border-gray-600 px-3 py-2 text-xs font-semibold text-gray-700 dark:text-gray-200 text-left min-w-[280px]">
                Ideal assistant reply
              </th>
              <th className="border border-gray-300 dark:border-gray-600 px-3 py-2 text-xs font-semibold text-gray-700 dark:text-gray-200 text-left min-w-[140px]">
                Tags
              </th>
              <th className="w-10 border border-gray-300 dark:border-gray-600 px-1 py-2" aria-label="Actions" />
            </tr>
          </thead>
          <tbody>
            {pageRows.length === 0 ? (
              <tr>
                <td
                  colSpan={5}
                  className="border border-gray-300 dark:border-gray-600 px-4 py-8 text-center text-sm text-gray-500"
                >
                  {emptyMessage}
                </td>
              </tr>
            ) : (
              pageRows.map(({ row, globalIndex }) => (
                <tr
                  key={globalIndex}
                  className="bg-white dark:bg-gray-900 hover:bg-gray-50/80 dark:hover:bg-gray-800/40"
                >
                  <td className="border border-gray-300 dark:border-gray-600 px-2 py-0 text-center text-xs text-gray-400 tabular-nums align-top">
                    {globalIndex + 1}
                  </td>
                  <td className="border border-gray-300 dark:border-gray-600 p-0 align-top">
                    <input
                      value={row.customer_message}
                      onChange={(e) => updateRow(globalIndex, { customer_message: e.target.value })}
                      placeholder="show more"
                      className="w-full min-h-[2.75rem] px-3 py-2 text-sm bg-transparent border-0 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-primary-500/40"
                    />
                  </td>
                  <td className="border border-gray-300 dark:border-gray-600 p-0 align-top">
                    <textarea
                      value={row.assistant_reply}
                      onChange={(e) => updateRow(globalIndex, { assistant_reply: e.target.value })}
                      rows={2}
                      placeholder="Here are some options that match what you're looking for!"
                      className="w-full min-h-[2.75rem] px-3 py-2 text-sm bg-transparent border-0 resize-y focus:outline-none focus:ring-2 focus:ring-inset focus:ring-primary-500/40"
                    />
                  </td>
                  <td className="border border-gray-300 dark:border-gray-600 p-0 align-top">
                    <input
                      value={row.tags.join(', ')}
                      onChange={(e) =>
                        updateRow(globalIndex, {
                          tags: e.target.value
                            .split(',')
                            .map((t) => t.trim())
                            .filter(Boolean),
                        })
                      }
                      placeholder="shop, urdu, follow-up"
                      className="w-full min-h-[2.75rem] px-3 py-2 text-sm bg-transparent border-0 focus:outline-none focus:ring-2 focus:ring-inset focus:ring-primary-500/40"
                    />
                  </td>
                  <td className="border border-gray-300 dark:border-gray-600 p-0 text-center align-top">
                    <button
                      type="button"
                      onClick={() => removeRow(globalIndex)}
                      className="p-2 text-gray-400 hover:text-red-500"
                      aria-label={`Remove row ${globalIndex + 1}`}
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <button
          type="button"
          onClick={addRow}
          className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-gray-300 dark:border-gray-600 text-xs hover:bg-gray-50 dark:hover:bg-gray-800"
        >
          <Plus className="w-3.5 h-3.5" /> Add row
        </button>

        {totalPages > 1 && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page <= 1}
              className="px-3 py-1.5 text-xs border border-gray-300 dark:border-gray-600 rounded-lg disabled:opacity-50 flex items-center gap-1 bg-white dark:bg-gray-800 hover:bg-gray-50 dark:hover:bg-gray-700/50"
            >
              <ChevronLeft className="w-4 h-4" /> Previous
            </button>
            <span className="text-xs text-gray-500 tabular-nums">
              Page {page} / {totalPages}
            </span>
            <button
              type="button"
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              disabled={page >= totalPages}
              className="px-3 py-1.5 text-xs border border-gray-300 dark:border-gray-600 rounded-lg disabled:opacity-50 flex items-center gap-1 bg-white dark:bg-gray-800 hover:bg-gray-50 dark:hover:bg-gray-700/50"
            >
              Next <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
