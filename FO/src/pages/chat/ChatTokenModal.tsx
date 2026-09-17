import { useEffect, useState } from 'react';
import { Loader2, X } from 'lucide-react';
import toast from 'react-hot-toast';
import { chatTokenApi } from '../../services/api';
import type { ChatProject, ChatTokenSummary, ChatTokenUsageReport, ChatTokenReallocation } from '../../types';

type Mode = 'allocate' | 'deallocate' | 'usage';

type Props = {
  mode: Mode;
  projects: ChatProject[];
  onClose: () => void;
  onSuccess: () => void;
};

export default function ChatTokenModal({ mode, projects, onClose, onSuccess }: Props) {
  const [summary, setSummary] = useState<ChatTokenSummary | null>(null);
  const [usage, setUsage] = useState<ChatTokenUsageReport | null>(null);
  const [reallocations, setReallocations] = useState<ChatTokenReallocation[]>([]);
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [projectId, setProjectId] = useState('');
  const [fromProjectId, setFromProjectId] = useState('');
  const [toProjectId, setToProjectId] = useState('');
  const [amount, setAmount] = useState('');

  useEffect(() => {
    setLoading(true);
    if (mode === 'usage') {
      Promise.all([chatTokenApi.usage({ days: 30 }), chatTokenApi.reallocations(30)])
        .then(([u, r]) => {
          setUsage(u.data);
          setReallocations(r.data.reallocations || []);
        })
        .finally(() => setLoading(false));
    } else {
      chatTokenApi
        .summary()
        .then(({ data }) => setSummary(data))
        .finally(() => setLoading(false));
    }
  }, [mode]);

  const title =
    mode === 'allocate'
      ? 'Allocate tokens'
      : mode === 'deallocate'
        ? 'Deallocate / Reallocate'
        : 'Token usage (30 days)';

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const n = parseInt(amount, 10);
    if (!n || n <= 0) {
      toast.error('Enter a valid amount');
      return;
    }

    setSubmitting(true);
    try {
      if (mode === 'allocate') {
        if (!projectId) {
          toast.error('Select a project');
          return;
        }
        await chatTokenApi.allocate(projectId, n);
        toast.success('Tokens allocated');
      } else {
        if (fromProjectId && toProjectId && fromProjectId !== toProjectId) {
          await chatTokenApi.reallocate(fromProjectId, toProjectId, n);
          toast.success('Tokens reallocated');
        } else {
          const source = fromProjectId || projectId;
          if (!source) {
            toast.error('Select a project');
            return;
          }
          await chatTokenApi.deallocate(source, n);
          toast.success('Tokens deallocated to pool');
        }
      }
      onSuccess();
      onClose();
    } catch (err: unknown) {
      const msg =
        err && typeof err === 'object' && 'response' in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : 'Operation failed';
      toast.error(typeof msg === 'string' ? msg : 'Operation failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
      <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl w-full max-w-lg border border-gray-200 dark:border-gray-700 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between p-4 border-b border-gray-200 dark:border-gray-700">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">{title}</h2>
          <button type="button" onClick={onClose} className="p-1 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800">
            <X className="w-5 h-5" />
          </button>
        </div>

        {loading ? (
          <div className="flex justify-center py-12">
            <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
          </div>
        ) : mode === 'usage' && usage ? (
          <div className="p-4 space-y-4">
            <div className="grid grid-cols-2 gap-2 text-sm">
              <div className="rounded-lg bg-gray-50 dark:bg-gray-800 p-3">
                <p className="text-gray-500 text-xs">Input tokens</p>
                <p className="font-bold tabular-nums">{usage.totals.input_tokens.toLocaleString()}</p>
              </div>
              <div className="rounded-lg bg-gray-50 dark:bg-gray-800 p-3">
                <p className="text-gray-500 text-xs">Output tokens</p>
                <p className="font-bold tabular-nums">{usage.totals.output_tokens.toLocaleString()}</p>
              </div>
              <div className="rounded-lg bg-gray-50 dark:bg-gray-800 p-3">
                <p className="text-gray-500 text-xs">Cache (5 each)</p>
                <p className="font-bold tabular-nums">{usage.totals.cache_tokens.toLocaleString()}</p>
              </div>
              <div className="rounded-lg bg-gray-50 dark:bg-gray-800 p-3">
                <p className="text-gray-500 text-xs">Total billed</p>
                <p className="font-bold tabular-nums">{usage.totals.total_tokens.toLocaleString()}</p>
              </div>
            </div>
            <div className="space-y-2">
              <p className="text-xs font-semibold uppercase text-gray-500">By project</p>
              {usage.projects.length === 0 ? (
                <p className="text-sm text-gray-400">No usage in this period.</p>
              ) : (
                usage.projects.map((p) => (
                  <div
                    key={p.project_id}
                    className="flex justify-between items-center text-sm rounded-lg border border-gray-100 dark:border-gray-800 px-3 py-2"
                  >
                    <span className="font-medium truncate">{p.company_name}</span>
                    <span className="tabular-nums text-gray-600 dark:text-gray-300 shrink-0 ml-2">
                      {p.total_tokens.toLocaleString()} tok · {p.message_count} msgs
                    </span>
                  </div>
                ))
              )}
            </div>
            {reallocations.length > 0 && (
              <div className="space-y-2 pt-2 border-t border-gray-100 dark:border-gray-800">
                <p className="text-xs font-semibold uppercase text-gray-500">Recent allocation history</p>
                {reallocations.slice(0, 15).map((r) => (
                  <div key={r.id} className="text-xs text-gray-500 flex justify-between gap-2">
                    <span className="capitalize">{r.action.replace('_', ' ')}</span>
                    <span className="tabular-nums shrink-0">{r.amount.toLocaleString()}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="p-4 space-y-4">
            {summary && (
              <p className="text-sm text-gray-500">
                Unallocated pool:{' '}
                <strong className="text-gray-900 dark:text-white">{summary.unallocated.toLocaleString()}</strong>{' '}
                tokens available to assign
              </p>
            )}

            {mode === 'allocate' && (
              <div>
                <label className="block text-sm font-medium mb-1">To project</label>
                <select
                  value={projectId}
                  onChange={(e) => setProjectId(e.target.value)}
                  className="input-field"
                  required
                >
                  <option value="">Select project…</option>
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.company_name} ({(p.tokens_remaining ?? 0).toLocaleString()} remaining)
                    </option>
                  ))}
                </select>
              </div>
            )}

            {mode === 'deallocate' && (
              <>
                <div>
                  <label className="block text-sm font-medium mb-1">From project</label>
                  <select
                    value={fromProjectId}
                    onChange={(e) => setFromProjectId(e.target.value)}
                    className="input-field"
                    required
                  >
                    <option value="">Select source…</option>
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.company_name} ({(p.tokens_remaining ?? 0).toLocaleString()} unused)
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium mb-1">To project (optional)</label>
                  <select
                    value={toProjectId}
                    onChange={(e) => setToProjectId(e.target.value)}
                    className="input-field"
                  >
                    <option value="">Return to unallocated pool only</option>
                    {projects.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.company_name}
                      </option>
                    ))}
                  </select>
                </div>
              </>
            )}

            {mode !== 'usage' && (
              <div>
                <label className="block text-sm font-medium mb-1">Amount</label>
                <input
                  type="number"
                  min={1}
                  value={amount}
                  onChange={(e) => setAmount(e.target.value)}
                  className="input-field"
                  placeholder="e.g. 1000"
                  required
                />
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={onClose} className="btn-secondary" disabled={submitting}>
                Cancel
              </button>
              <button type="submit" className="btn-primary flex items-center gap-2" disabled={submitting}>
                {submitting && <Loader2 className="w-4 h-4 animate-spin" />}
                Confirm
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
}
