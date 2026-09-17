import { useCallback, useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import {
  ArrowLeft,
  Coins,
  LayoutGrid,
  Loader2,
  Plus,
  Table2,
  BarChart3,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import AdminDateRangePicker, { defaultDateRange } from '../../components/admin/AdminDateRangePicker';
import AdminChatProjectCard, { type AdminProjectCard } from '../../components/admin/AdminChatProjectCard';
import {
  DailyUsageChart,
  UsageSummaryChart,
  UsageSummaryTable,
  type DailyUsageRow,
  type UsageSummaryRow,
} from '../../components/admin/AdminChatUsageViews';

interface ClientDetail {
  tenant_id: string;
  tenant_name: string;
  contact_email: string | null;
  from_date: string;
  to_date: string;
  usage: {
    total_tokens: number;
    cost_usd: number;
  };
  summary_table: UsageSummaryRow[];
  daily: DailyUsageRow[];
  token_pool: {
    subscription_limit: number;
    subscription_remaining: number;
    addon_balance: number;
    addon_pool_locked: boolean;
    total_available: number;
    total_allocated: number;
    total_used: number;
  };
  projects: AdminProjectCard[];
  addon_purchases: Array<{
    id: string;
    addon_slug: string;
    token_amount: number;
    amount_cents: number | null;
    created_at: string | null;
  }>;
}

function fmt$(n: number) {
  return `$${n.toFixed(2)}`;
}

export default function AdminChatPanelClientDetail() {
  const { tenantId } = useParams<{ tenantId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const defaults = defaultDateRange();
  const [from, setFrom] = useState(searchParams.get('from') || defaults.from);
  const [to, setTo] = useState(searchParams.get('to') || defaults.to);
  const [data, setData] = useState<ClientDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [viewMode, setViewMode] = useState<'table' | 'graph'>('table');
  const [creditAmount, setCreditAmount] = useState('5000');
  const [crediting, setCrediting] = useState(false);

  const load = useCallback(async () => {
    if (!tenantId || !from || !to) return;
    setLoading(true);
    try {
      const { data: res } = await adminApi.getChatPanelClientDetail(tenantId, from, to);
      setData(res);
      setSearchParams({ from, to }, { replace: true });
    } catch {
      toast.error('Failed to load client');
    } finally {
      setLoading(false);
    }
  }, [tenantId, from, to, setSearchParams]);

  useEffect(() => {
    void load();
  }, [tenantId]);

  const credit = async () => {
    if (!tenantId) return;
    const n = parseInt(creditAmount, 10);
    if (!n || n <= 0) return;
    setCrediting(true);
    try {
      await adminApi.creditTenantChatAddon(tenantId, n);
      toast.success(`Credited ${n.toLocaleString()} addon tokens`);
      await load();
    } catch {
      toast.error('Failed to credit tokens');
    } finally {
      setCrediting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
        <div>
          <Link
            to={`/admin/panel/chat?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`}
            className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700 mb-2"
          >
            <ArrowLeft className="w-4 h-4" /> Back to Chat Panel
          </Link>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{data?.tenant_name || 'Client'}</h1>
          {data?.contact_email && <p className="text-sm text-gray-400">{data.contact_email}</p>}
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
        <div className="flex justify-center py-16">
          <Loader2 className="w-8 h-8 animate-spin text-amber-500" />
        </div>
      ) : data && (
        <>
          <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80 p-5 space-y-4">
            <div className="flex items-center justify-between flex-wrap gap-2">
              <h3 className="font-semibold text-gray-900 dark:text-white">Usage ({from} → {to})</h3>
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
              <UsageSummaryTable rows={data.summary_table} />
            ) : (
              <UsageSummaryChart rows={data.summary_table} />
            )}
            <DailyUsageChart daily={data.daily} />
          </div>

          <div className="rounded-2xl border border-gray-200 dark:border-gray-700 p-5 space-y-4 bg-white dark:bg-gray-800/80">
            <div className="flex items-center gap-2">
              <Coins className="w-5 h-5 text-amber-500" />
              <h3 className="font-semibold text-gray-900 dark:text-white">Token pool</h3>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
              <div className="rounded-xl border border-gray-200 dark:border-gray-700 px-3 py-2">
                <p className="text-[10px] uppercase text-gray-400">Available</p>
                <p className="font-bold tabular-nums">{data.token_pool.total_available.toLocaleString()}</p>
              </div>
              <div className="rounded-xl border border-gray-200 dark:border-gray-700 px-3 py-2">
                <p className="text-[10px] uppercase text-gray-400">Addon balance</p>
                <p className="font-bold tabular-nums text-amber-600">
                  {data.token_pool.addon_balance.toLocaleString()}
                  {data.token_pool.addon_pool_locked && (
                    <span className="text-[10px] text-red-500 ml-1">locked</span>
                  )}
                </p>
              </div>
              <div className="rounded-xl border border-gray-200 dark:border-gray-700 px-3 py-2">
                <p className="text-[10px] uppercase text-gray-400">Subscription</p>
                <p className="font-bold tabular-nums">
                  {data.token_pool.subscription_remaining.toLocaleString()} / {data.token_pool.subscription_limit.toLocaleString()}
                </p>
              </div>
              <div className="rounded-xl border border-gray-200 dark:border-gray-700 px-3 py-2">
                <p className="text-[10px] uppercase text-gray-400">Allocated / used</p>
                <p className="font-bold tabular-nums">
                  {data.token_pool.total_allocated.toLocaleString()} / {data.token_pool.total_used.toLocaleString()}
                </p>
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
          </div>

          <section className="space-y-4">
            <div className="flex items-center gap-2">
              <LayoutGrid className="w-5 h-5 text-gray-400" />
              <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Chat projects</h2>
              <span className="text-xs text-gray-400">{data.projects.length} projects</span>
            </div>
            {data.projects.length === 0 ? (
              <p className="text-sm text-gray-500 py-8 text-center border border-dashed rounded-xl">No chat projects.</p>
            ) : (
              <div className="grid gap-4 grid-cols-[repeat(auto-fill,minmax(min(100%,260px),1fr))]">
                {data.projects.map((p) => (
                  <AdminChatProjectCard
                    key={p.project_id}
                    project={p}
                    tenantId={data.tenant_id}
                    from={from}
                    to={to}
                  />
                ))}
              </div>
            )}
          </section>

          {data.addon_purchases.length > 0 && (
            <div className="rounded-2xl border border-gray-200 dark:border-gray-700 overflow-hidden bg-white dark:bg-gray-800/80">
              <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-700">
                <h3 className="font-semibold text-gray-900 dark:text-white">Addon purchases in range</h3>
              </div>
              <div className="divide-y divide-gray-100 dark:divide-gray-800">
                {data.addon_purchases.map((p) => (
                  <div key={p.id} className="px-5 py-3 flex justify-between text-sm">
                    <span>{p.addon_slug} · {p.token_amount.toLocaleString()} tokens</span>
                    <span className="text-gray-400 tabular-nums">
                      {p.amount_cents != null ? fmt$(p.amount_cents / 100) : '—'}
                      {p.created_at && ` · ${new Date(p.created_at).toLocaleDateString()}`}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
