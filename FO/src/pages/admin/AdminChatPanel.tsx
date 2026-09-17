import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { Coins, DollarSign, Loader2, MessageCircle, Table2, BarChart3 } from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import StatCard from '../../components/admin/StatCard';
import AdminDateRangePicker, { defaultDateRange } from '../../components/admin/AdminDateRangePicker';
import {
  DailyUsageChart,
  UsageSummaryChart,
  UsageSummaryTable,
  type DailyUsageRow,
  type UsageSummaryRow,
} from '../../components/admin/AdminChatUsageViews';

interface Overview {
  from_date: string;
  to_date: string;
  usage: {
    total_tokens: number;
    subscription_tokens: number;
    addon_tokens: number;
    cost_usd: number;
  };
  summary_table: UsageSummaryRow[];
  daily: DailyUsageRow[];
  addon_balance_total: number;
  addon_purchases_count: number;
  addon_purchases_revenue_usd: number;
  tenant_count: number;
  chat_project_count: number;
}

interface ClientRow {
  tenant_id: string;
  tenant_name: string;
  is_active: boolean;
  chat_project_count: number;
}

function fmt$(n: number) {
  return `$${n.toFixed(2)}`;
}

export default function AdminChatPanel() {
  const defaults = defaultDateRange();
  const [searchParams, setSearchParams] = useSearchParams();
  const [from, setFrom] = useState(searchParams.get('from') || defaults.from);
  const [to, setTo] = useState(searchParams.get('to') || defaults.to);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [clients, setClients] = useState<ClientRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [viewMode, setViewMode] = useState<'table' | 'graph'>('table');

  const load = useCallback(async () => {
    if (!from || !to) return;
    setLoading(true);
    try {
      const [ovRes, clRes] = await Promise.all([
        adminApi.getChatPanelOverview(from, to),
        adminApi.getChatPanelClients(from, to),
      ]);
      setOverview(ovRes.data);
      setClients(clRes.data.clients || []);
      setSearchParams({ from, to }, { replace: true });
    } catch {
      toast.error('Failed to load chat panel');
    } finally {
      setLoading(false);
    }
  }, [from, to, setSearchParams]);

  useEffect(() => {
    void load();
  }, []);

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <MessageCircle className="w-6 h-6" /> Chat Panel
          </h1>
          <p className="text-sm text-gray-400 mt-0.5">Select a date range to load platform chat usage and cost</p>
        </div>
        <AdminDateRangePicker
          from={from}
          to={to}
          onFromChange={setFrom}
          onToChange={setTo}
          onLoad={load}
          loading={loading}
        />
      </div>

      {loading ? (
        <div className="flex justify-center py-12">
          <Loader2 className="w-8 h-8 animate-spin text-amber-500" />
        </div>
      ) : overview && (
        <>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatCard
              label="Total tokens"
              value={overview.usage.total_tokens.toLocaleString()}
              icon={Coins}
              color="from-indigo-500 to-violet-500"
            />
            <StatCard
              label="Subscription tokens"
              value={overview.usage.subscription_tokens.toLocaleString()}
              icon={Coins}
              color="from-blue-500 to-cyan-500"
            />
            <StatCard
              label="Addon tokens"
              value={overview.usage.addon_tokens.toLocaleString()}
              icon={Coins}
              color="from-amber-500 to-orange-500"
            />
            <StatCard
              label="OpenAI cost"
              value={fmt$(overview.usage.cost_usd)}
              icon={DollarSign}
              color="from-emerald-500 to-teal-500"
            />
          </div>

          <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80 p-5 space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h3 className="font-semibold text-gray-900 dark:text-white">Usage breakdown</h3>
              <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-lg p-0.5">
                <button
                  type="button"
                  onClick={() => setViewMode('table')}
                  className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium ${
                    viewMode === 'table' ? 'bg-white dark:bg-gray-700 shadow-sm' : 'text-gray-500'
                  }`}
                >
                  <Table2 className="w-3.5 h-3.5" /> Table
                </button>
                <button
                  type="button"
                  onClick={() => setViewMode('graph')}
                  className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium ${
                    viewMode === 'graph' ? 'bg-white dark:bg-gray-700 shadow-sm' : 'text-gray-500'
                  }`}
                >
                  <BarChart3 className="w-3.5 h-3.5" /> Graph
                </button>
              </div>
            </div>
            {viewMode === 'table' ? (
              <UsageSummaryTable rows={overview.summary_table} />
            ) : (
              <UsageSummaryChart rows={overview.summary_table} />
            )}
            <div className="pt-2">
              <p className="text-xs uppercase text-gray-400 mb-2">Daily usage</p>
              <DailyUsageChart daily={overview.daily} />
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
            <div className="rounded-xl border border-gray-200 dark:border-gray-700 p-4">
              <p className="text-xs uppercase text-gray-400 mb-1">Addon balance (platform)</p>
              <p className="text-xl font-bold tabular-nums">{overview.addon_balance_total.toLocaleString()}</p>
            </div>
            <div className="rounded-xl border border-gray-200 dark:border-gray-700 p-4">
              <p className="text-xs uppercase text-gray-400 mb-1">Addon purchases in range</p>
              <p className="text-xl font-bold tabular-nums">
                {overview.addon_purchases_count} · {fmt$(overview.addon_purchases_revenue_usd)}
              </p>
            </div>
          </div>

          <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 overflow-hidden">
            <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-700 flex justify-between items-center">
              <h3 className="font-semibold text-gray-900 dark:text-white">Clients</h3>
              <span className="text-xs text-gray-400">{overview.tenant_count} clients · {overview.chat_project_count} projects</span>
            </div>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead className="bg-gray-50 dark:bg-gray-900/40 text-left text-xs uppercase text-gray-500">
                  <tr>
                    <th className="px-4 py-3">Client</th>
                    <th className="px-4 py-3">Projects</th>
                    <th className="px-4 py-3"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                  {clients.map((c) => (
                    <tr key={c.tenant_id} className="hover:bg-gray-50/80 dark:hover:bg-gray-900/30">
                      <td className="px-4 py-3">
                        <span className="font-medium text-gray-900 dark:text-white">{c.tenant_name}</span>
                        {!c.is_active && (
                          <span className="ml-2 text-[10px] uppercase text-red-500">inactive</span>
                        )}
                      </td>
                      <td className="px-4 py-3 tabular-nums">{c.chat_project_count}</td>
                      <td className="px-4 py-3 text-right">
                        <Link
                          to={`/admin/panel/chat/clients/${c.tenant_id}?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`}
                          className="text-amber-600 hover:text-amber-700 font-medium"
                        >
                          View
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
