import { useEffect, useState } from 'react';
import { Coins, Loader2, Plus } from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import type { ChatTokenSummary } from '../../types';

type Props = { tenantId: string };

export default function AdminChatTokenPanel({ tenantId }: Props) {
  const [data, setData] = useState<(ChatTokenSummary & { reallocations?: Array<Record<string, unknown>> }) | null>(null);
  const [loading, setLoading] = useState(true);
  const [creditAmount, setCreditAmount] = useState('5000');
  const [crediting, setCrediting] = useState(false);

  const load = () => {
    setLoading(true);
    adminApi
      .getTenantChatTokens(tenantId)
      .then(({ data: res }) => setData(res))
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [tenantId]);

  const credit = async () => {
    const n = parseInt(creditAmount, 10);
    if (!n || n <= 0) return;
    setCrediting(true);
    try {
      await adminApi.creditTenantChatAddon(tenantId, n);
      toast.success(`Credited ${n.toLocaleString()} addon tokens`);
      load();
    } catch {
      toast.error('Failed to credit tokens');
    } finally {
      setCrediting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex justify-center py-8">
        <Loader2 className="w-6 h-6 animate-spin text-amber-500" />
      </div>
    );
  }

  if (!data) return <p className="text-sm text-gray-500 p-4">Could not load chat token pool.</p>;

  return (
    <div className="p-6 border-b border-gray-100 dark:border-gray-700/80 space-y-4">
      <div className="flex items-center gap-2">
        <Coins className="w-5 h-5 text-amber-500" />
        <h4 className="text-sm font-semibold text-gray-900 dark:text-white">Chat token pool</h4>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
        <div className="rounded-xl border border-gray-200 dark:border-gray-700 px-3 py-2">
          <p className="text-[10px] uppercase text-gray-400">Total available</p>
          <p className="font-bold tabular-nums">{data.total_available.toLocaleString()}</p>
        </div>
        <div className="rounded-xl border border-gray-200 dark:border-gray-700 px-3 py-2">
          <p className="text-[10px] uppercase text-gray-400">Addon balance</p>
          <p className="font-bold tabular-nums text-amber-600">{data.addon_balance.toLocaleString()}</p>
        </div>
        <div className="rounded-xl border border-gray-200 dark:border-gray-700 px-3 py-2">
          <p className="text-[10px] uppercase text-gray-400">Allocated</p>
          <p className="font-bold tabular-nums">{data.total_allocated.toLocaleString()}</p>
        </div>
        <div className="rounded-xl border border-gray-200 dark:border-gray-700 px-3 py-2">
          <p className="text-[10px] uppercase text-gray-400">Used</p>
          <p className="font-bold tabular-nums">{data.total_used.toLocaleString()}</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-2 items-end">
        <div>
          <label className="text-xs text-gray-500 block mb-1">Credit addon tokens</label>
          <input
            type="number"
            value={creditAmount}
            onChange={(e) => setCreditAmount(e.target.value)}
            className="input-field w-32 text-sm"
            min={1}
          />
        </div>
        <button type="button" onClick={credit} disabled={crediting} className="btn-primary text-sm flex items-center gap-1">
          {crediting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
          Credit
        </button>
      </div>
      {data.projects.length > 0 && (
        <div className="space-y-1">
          <p className="text-xs font-semibold uppercase text-gray-500">Per project</p>
          {data.projects.map((p) => (
            <div key={p.project_id} className="flex justify-between text-xs rounded-lg bg-gray-50 dark:bg-gray-900/40 px-3 py-2">
              <span>{p.company_name}{p.is_stopped ? ' (stopped)' : ''}</span>
              <span className="tabular-nums">{p.tokens_remaining.toLocaleString()} / {p.tokens_allocated.toLocaleString()}</span>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
