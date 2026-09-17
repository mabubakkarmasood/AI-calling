import { useEffect, useState } from 'react';
import { Loader2, X, Table2 } from 'lucide-react';
import toast from 'react-hot-toast';
import { chatTokenApi } from '../../services/api';
import type { ChatProject, ChatProjectTokenLedger } from '../../types';

function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function fmtNum(n: number | null | undefined): string {
  if (n == null || Number.isNaN(n)) return '—';
  return Number(n).toLocaleString();
}

function actionLabel(action: string): string {
  const a = (action || '').toLowerCase();
  if (a === 'allocate') return 'Allocate';
  if (a === 'deallocate') return 'Deallocate';
  if (a === 'reallocate') return 'Reallocate';
  return action.replace(/_/g, ' ');
}

type Props = {
  project: ChatProject;
  onClose: () => void;
};

export default function ChatProjectTokenLedgerModal({ project, onClose }: Props) {
  const [ledger, setLedger] = useState<ChatProjectTokenLedger | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    chatTokenApi
      .projectLedger(project.id, 90)
      .then(({ data }) => setLedger(data))
      .catch(() => toast.error('Failed to load project token history'))
      .finally(() => setLoading(false));
  }, [project.id]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
      <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl w-full max-w-5xl border border-gray-200 dark:border-gray-700 max-h-[92vh] flex flex-col">
        <div className="flex items-center justify-between p-4 border-b border-gray-200 dark:border-gray-700 shrink-0">
          <div>
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2">
              <Table2 className="w-5 h-5 text-primary-500" />
              Token usage — {project.company_name}
            </h2>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
              Usage and allocation history for this chat project only (last {ledger?.period_days ?? 90} days)
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800"
            aria-label="Close"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {loading ? (
          <div className="flex justify-center py-16">
            <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
          </div>
        ) : ledger ? (
          <div className="overflow-y-auto p-4 space-y-6">
            {/* Usage section */}
            <section>
              <div className="flex flex-wrap items-end justify-between gap-2 mb-3">
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white">1) Usage</h3>
                <div className="flex flex-wrap gap-3 text-xs text-gray-500 dark:text-gray-400">
                  <span>
                    Input: <strong className="text-gray-800 dark:text-gray-200">{fmtNum(ledger.usage_totals.input_tokens)}</strong>
                  </span>
                  <span>
                    Output: <strong className="text-gray-800 dark:text-gray-200">{fmtNum(ledger.usage_totals.output_tokens)}</strong>
                  </span>
                  <span>
                    Cache: <strong className="text-gray-800 dark:text-gray-200">{fmtNum(ledger.usage_totals.cache_tokens)}</strong>
                  </span>
                  <span>
                    Total billed: <strong className="text-primary-600 dark:text-primary-400">{fmtNum(ledger.usage_totals.total_tokens)}</strong>
                  </span>
                </div>
              </div>
              <div className="overflow-x-auto rounded-xl border border-gray-200 dark:border-gray-700">
                <table className="w-full min-w-[640px] border-collapse text-sm">
                  <thead>
                    <tr className="bg-slate-100 dark:bg-gray-800">
                      <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Date
                      </th>
                      <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Input
                      </th>
                      <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Output
                      </th>
                      <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Cache
                      </th>
                      <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Total
                      </th>
                      <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Source
                      </th>
                      <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Channel
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {ledger.usage_entries.length === 0 ? (
                      <tr>
                        <td colSpan={7} className="px-3 py-8 text-center text-gray-400 border border-gray-200 dark:border-gray-600">
                          No token usage recorded for this project in this period.
                        </td>
                      </tr>
                    ) : (
                      ledger.usage_entries.map((row, i) => (
                        <tr
                          key={row.id}
                          className={
                            i % 2 === 0
                              ? 'bg-white dark:bg-gray-900/40'
                              : 'bg-slate-50/80 dark:bg-gray-800/30'
                          }
                        >
                          <td className="px-3 py-2 text-xs text-gray-700 dark:text-gray-300 border border-gray-200/80 dark:border-gray-600 whitespace-nowrap">
                            {fmtDate(row.created_at)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono tabular-nums text-xs border border-gray-200/80 dark:border-gray-600">
                            {fmtNum(row.input_tokens)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono tabular-nums text-xs border border-gray-200/80 dark:border-gray-600">
                            {fmtNum(row.output_tokens)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono tabular-nums text-xs border border-gray-200/80 dark:border-gray-600">
                            {fmtNum(row.cache_tokens)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono tabular-nums text-xs font-semibold text-primary-700 dark:text-primary-300 border border-gray-200/80 dark:border-gray-600">
                            {fmtNum(row.total_tokens)}
                          </td>
                          <td className="px-3 py-2 text-xs capitalize border border-gray-200/80 dark:border-gray-600">
                            {row.source || '—'}
                          </td>
                          <td className="px-3 py-2 text-xs border border-gray-200/80 dark:border-gray-600">
                            {row.channel || '—'}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </section>

            {/* Allocation history section */}
            <section>
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-3">
                2) Allocation &amp; deallocation history
              </h3>
              <div className="overflow-x-auto rounded-xl border border-gray-200 dark:border-gray-700">
                <table className="w-full min-w-[720px] border-collapse text-sm">
                  <thead>
                    <tr className="bg-slate-100 dark:bg-gray-800">
                      <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Date
                      </th>
                      <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Action
                      </th>
                      <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Amount
                      </th>
                      <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        From
                      </th>
                      <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        To
                      </th>
                      <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                        Note
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {ledger.reallocations.length === 0 ? (
                      <tr>
                        <td colSpan={6} className="px-3 py-8 text-center text-gray-400 border border-gray-200 dark:border-gray-600">
                          No allocation or deallocation events for this project yet.
                        </td>
                      </tr>
                    ) : (
                      ledger.reallocations.map((row, i) => (
                        <tr
                          key={row.id}
                          className={
                            i % 2 === 0
                              ? 'bg-white dark:bg-gray-900/40'
                              : 'bg-slate-50/80 dark:bg-gray-800/30'
                          }
                        >
                          <td className="px-3 py-2 text-xs text-gray-700 dark:text-gray-300 border border-gray-200/80 dark:border-gray-600 whitespace-nowrap">
                            {fmtDate(row.created_at)}
                          </td>
                          <td className="px-3 py-2 text-xs font-medium border border-gray-200/80 dark:border-gray-600">
                            {actionLabel(row.action)}
                          </td>
                          <td className="px-3 py-2 text-right font-mono tabular-nums text-xs font-semibold border border-gray-200/80 dark:border-gray-600">
                            {fmtNum(row.amount)}
                          </td>
                          <td className="px-3 py-2 text-xs border border-gray-200/80 dark:border-gray-600">
                            {row.from_label || 'Pool'}
                          </td>
                          <td className="px-3 py-2 text-xs border border-gray-200/80 dark:border-gray-600">
                            {row.to_label || 'Pool'}
                          </td>
                          <td className="px-3 py-2 text-xs text-gray-500 border border-gray-200/80 dark:border-gray-600">
                            {row.note || '—'}
                          </td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          </div>
        ) : (
          <div className="p-8 text-center text-gray-500">Could not load usage.</div>
        )}
      </div>
    </div>
  );
}
