import { useEffect, useMemo, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  DollarSign,
  TrendingDown,
  TrendingUp,
  Loader2,
  X,
  Users,
  ShoppingBag,
  CalendarDays,
} from 'lucide-react';
import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import { adminApi } from '../../services/api';
import StatCard from '../../components/admin/StatCard';
import ChartCard from '../../components/admin/ChartCard';
import StatusBadge from '../../components/admin/StatusBadge';
import CustomerRevenueDetailModal from '../../components/admin/CustomerRevenueDetailModal';
import { REVENUE_CHART_COLORS } from '../../components/admin/revenueConstants';
import { revenueDistributionTooltipContent } from '../../components/admin/revenueChartTooltip';
import toast from 'react-hot-toast';
import { useAdminPlanNames } from '../../hooks/useAdminPlanNames';

interface PlanDistributionRow {
  plan: string;
  plan_name: string;
  status: 'active' | 'deactivated' | 'deleted';
  count: number;
  active_count: number;
  revenue: number;
}

interface AddonRevenueRow {
  addon_slug: string;
  addon_name: string;
  feature_key: string;
  purchase_count: number;
  total_revenue: number;
  revenue_this_month: number;
}

interface RevenueData {
  mrr: number;
  arr: number;
  daily_revenue: number;
  daily_package_revenue: number;
  daily_addon_revenue: number;
  revenue_today_date: string;
  total_active_tenants: number;
  churned_tenants: number;
  churn_rate: number;
  plan_distribution: PlanDistributionRow[];
  addon_revenue: AddonRevenueRow[];
}

interface PackageTenantRow {
  tenant_id: string;
  tenant_name: string;
  user_id: string | null;
  full_name: string;
  first_name: string;
  last_name: string;
  email: string | null;
  is_active: boolean;
  period_price: number;
  billing_period_months: number;
  mrr: number;
}

interface CustomerSummaryRow {
  tenant_id: string;
  tenant_name: string;
  full_name: string;
  email: string | null;
  is_active: boolean;
  plan: string;
  plan_name: string;
  plan_status: 'active' | 'deactivated' | 'deleted';
  mrr: number;
  addon_revenue_total: number;
  total_revenue: number;
}

type RevenueTab = 'package' | 'addon' | 'customer';

function parseRevenueTab(value: string | null): RevenueTab {
  if (value === 'addon' || value === 'customer') return value;
  return 'package';
}

function planLabel(row: PlanDistributionRow, getPlanName: (slug: string) => string) {
  return row.plan_name || getPlanName(row.plan);
}

export default function AdminBillingRevenue() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [data, setData] = useState<RevenueData | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<RevenueTab>(() => parseRevenueTab(searchParams.get('tab')));
  const [selectedPlan, setSelectedPlan] = useState<PlanDistributionRow | null>(null);
  const [buyers, setBuyers] = useState<PackageTenantRow[]>([]);
  const [buyersLoading, setBuyersLoading] = useState(false);
  const [customers, setCustomers] = useState<CustomerSummaryRow[]>([]);
  const [customerTotal, setCustomerTotal] = useState(0);
  const [customersLoading, setCustomersLoading] = useState(false);
  const [selectedCustomerId, setSelectedCustomerId] = useState<string | null>(null);
  const { getPlanName } = useAdminPlanNames();

  const load = () => {
    setLoading(true);
    adminApi
      .getBillingRevenue()
      .then(({ data: payload }) => setData(payload))
      .catch(() => toast.error('Failed to load revenue'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    const next = parseRevenueTab(searchParams.get('tab'));
    setTab(next);
  }, [searchParams]);

  const selectTab = (next: RevenueTab) => {
    setTab(next);
    if (next === 'package') {
      searchParams.delete('tab');
      setSearchParams(searchParams, { replace: true });
    } else {
      setSearchParams({ tab: next }, { replace: true });
    }
  };

  useEffect(() => {
    if (tab !== 'customer') return;
    setCustomersLoading(true);
    adminApi
      .getBillingRevenueCustomers()
      .then(({ data: payload }) => {
        setCustomers(payload.customers || []);
        setCustomerTotal(payload.total ?? 0);
      })
      .catch(() => toast.error('Failed to load customer revenue'))
      .finally(() => setCustomersLoading(false));
  }, [tab]);

  const pieData = useMemo(
    () =>
      (data?.plan_distribution || [])
        .filter((p) => p.count > 0)
        .map((p, i) => ({
          name: planLabel(p, getPlanName),
          value: p.count,
          fill: REVENUE_CHART_COLORS[i % REVENUE_CHART_COLORS.length],
        })),
    [data?.plan_distribution, getPlanName],
  );

  const addonPieData = useMemo(
    () =>
      (data?.addon_revenue || [])
        .filter((row) => row.purchase_count > 0)
        .map((row, i) => ({
          name: row.addon_name,
          value: row.purchase_count,
          fill: REVENUE_CHART_COLORS[i % REVENUE_CHART_COLORS.length],
        })),
    [data?.addon_revenue],
  );

  const openPackage = async (row: PlanDistributionRow) => {
    setSelectedPlan(row);
    setBuyers([]);
    setBuyersLoading(true);
    try {
      const { data: payload } = await adminApi.getBillingRevenuePackageTenants(row.plan);
      setBuyers(payload.tenants || []);
    } catch {
      toast.error('Failed to load package buyers');
      setSelectedPlan(null);
    } finally {
      setBuyersLoading(false);
    }
  };

  const addonTotal = useMemo(
    () => (data?.addon_revenue || []).reduce((sum, row) => sum + row.total_revenue, 0),
    [data?.addon_revenue],
  );

  const addonMonthTotal = useMemo(
    () => (data?.addon_revenue || []).reduce((sum, row) => sum + row.revenue_this_month, 0),
    [data?.addon_revenue],
  );

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
        <DollarSign className="w-6 h-6" /> Revenue Overview
      </h1>

      <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-4">
        <StatCard label="MRR" value={`$${(data?.mrr ?? 0).toLocaleString()}`} icon={DollarSign} color="from-green-500 to-emerald-600" />
        <StatCard label="ARR" value={`$${(data?.arr ?? 0).toLocaleString()}`} icon={TrendingUp} color="from-blue-500 to-indigo-600" />
        <StatCard
          label="Daily Revenue"
          value={`$${(data?.daily_revenue ?? 0).toLocaleString()}`}
          icon={CalendarDays}
          color="from-violet-500 to-purple-600"
        />
        <StatCard label="Active Tenants" value={data?.total_active_tenants ?? 0} icon={Users} color="from-emerald-500 to-teal-500" />
        <StatCard
          label="Churn Rate"
          value={`${data?.churn_rate ?? 0}%`}
          icon={TrendingDown}
          color={data?.churn_rate && data.churn_rate > 5 ? 'from-red-500 to-rose-600' : 'from-gray-400 to-gray-500'}
        />
      </div>

      <p className="text-xs text-gray-500 dark:text-gray-400 -mt-2">
        Daily revenue (UTC {data?.revenue_today_date ?? 'today'}): packages ${(data?.daily_package_revenue ?? 0).toLocaleString()} + add-ons ${(data?.daily_addon_revenue ?? 0).toLocaleString()}. MRR uses each active tenant&apos;s monthly package rate.
      </p>

      <div className="inline-flex rounded-xl bg-gray-100 dark:bg-gray-800 p-1 gap-1 flex-wrap">
        {(
          [
            { key: 'package' as const, label: 'Revenue by Package' },
            { key: 'addon' as const, label: 'Revenue by Addon' },
            { key: 'customer' as const, label: 'Revenue by Customer' },
          ] as const
        ).map(({ key, label }) => (
          <button
            key={key}
            type="button"
            onClick={() => selectTab(key)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
              tab === key
                ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm'
                : 'text-gray-500 hover:text-gray-700 dark:hover:text-gray-300'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'package' && (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          <ChartCard title="Package Distribution" subtitle="Tenant count per package — click a row in the table for buyer details">
            {pieData.length > 0 ? (
              <ResponsiveContainer width="100%" height={360}>
                <PieChart>
                  <Pie
                    data={pieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={70}
                    outerRadius={120}
                    paddingAngle={2}
                    dataKey="value"
                  >
                    {pieData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.fill} />
                    ))}
                  </Pie>
                  <Tooltip content={revenueDistributionTooltipContent('tenants')} />
                  <Legend verticalAlign="bottom" height={48} iconType="circle" iconSize={8} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <p className="text-sm text-gray-500 dark:text-gray-400 py-16 text-center">No tenants yet.</p>
            )}
          </ChartCard>

          <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-1">Revenue by Package</h3>
            <p className="text-xs text-gray-500 dark:text-gray-400 mb-4">
              MRR from active tenants using each tenant&apos;s paid snapshot price.
            </p>
            <div className="space-y-2 max-h-[360px] overflow-y-auto pr-1">
              {(data?.plan_distribution || []).map((p, i) => (
                <button
                  key={p.plan}
                  type="button"
                  onClick={() => void openPackage(p)}
                  className="w-full flex items-center justify-between gap-3 rounded-xl border border-gray-100 dark:border-gray-700/80 px-4 py-3 text-left hover:bg-gray-50 dark:hover:bg-gray-900/40 transition-colors"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <div
                      className="w-3 h-3 rounded-full shrink-0"
                      style={{ backgroundColor: REVENUE_CHART_COLORS[i % REVENUE_CHART_COLORS.length] }}
                    />
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="text-sm font-medium text-gray-900 dark:text-white truncate">
                          {planLabel(p, getPlanName)}
                        </span>
                        <StatusBadge status={p.status} />
                      </div>
                      <span className="text-xs text-gray-400">
                        {p.active_count} active · {p.count} total tenants
                      </span>
                    </div>
                  </div>
                  <span className="font-mono text-sm font-semibold text-gray-900 dark:text-white shrink-0">
                    ${p.revenue.toLocaleString()}/mo
                  </span>
                </button>
              ))}
              {(data?.plan_distribution || []).length === 0 && (
                <p className="text-sm text-gray-500 dark:text-gray-400 py-6 text-center">No package revenue yet.</p>
              )}
            </div>
          </div>
        </div>
      )}

      {tab === 'addon' && (
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          <ChartCard title="Addon Distribution" subtitle="Purchase count per add-on">
            {addonPieData.length > 0 ? (
              <ResponsiveContainer width="100%" height={360}>
                <PieChart>
                  <Pie
                    data={addonPieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={70}
                    outerRadius={120}
                    paddingAngle={2}
                    dataKey="value"
                  >
                    {addonPieData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.fill} />
                    ))}
                  </Pie>
                  <Tooltip content={revenueDistributionTooltipContent('purchases')} />
                  <Legend verticalAlign="bottom" height={48} iconType="circle" iconSize={8} />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <p className="text-sm text-gray-500 dark:text-gray-400 py-16 text-center">
                No add-on purchases recorded yet.
              </p>
            )}
          </ChartCard>

          <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
            <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 mb-4">
              <div>
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                  <ShoppingBag className="w-4 h-4 text-amber-500" />
                  Addon Revenue
                </h3>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                  One-time add-on purchases (not included in subscription MRR)
                </p>
              </div>
              <div className="flex flex-wrap gap-4 text-sm">
                <div>
                  <span className="text-gray-500 dark:text-gray-400">This month: </span>
                  <span className="font-semibold tabular-nums">${addonMonthTotal.toLocaleString()}</span>
                </div>
                <div>
                  <span className="text-gray-500 dark:text-gray-400">All time: </span>
                  <span className="font-semibold tabular-nums">${addonTotal.toLocaleString()}</span>
                </div>
              </div>
            </div>
            <div className="overflow-x-auto max-h-[360px] overflow-y-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs uppercase tracking-wide text-gray-400 border-b border-gray-100 dark:border-gray-700">
                    <th className="py-2 pr-4 font-medium">Addon</th>
                    <th className="py-2 pr-4 font-medium">Purchases</th>
                    <th className="py-2 pr-4 font-medium">This month</th>
                    <th className="py-2 font-medium text-right">Total</th>
                  </tr>
                </thead>
                <tbody>
                  {(data?.addon_revenue || []).map((row) => (
                    <tr key={row.addon_slug} className="border-b border-gray-50 dark:border-gray-800/80 last:border-0">
                      <td className="py-3 pr-4">
                        <div className="font-medium text-gray-900 dark:text-white">{row.addon_name}</div>
                        <div className="text-xs text-gray-400 font-mono">{row.addon_slug}</div>
                      </td>
                      <td className="py-3 pr-4 tabular-nums">{row.purchase_count}</td>
                      <td className="py-3 pr-4 tabular-nums">${row.revenue_this_month.toLocaleString()}</td>
                      <td className="py-3 text-right tabular-nums font-semibold">${row.total_revenue.toLocaleString()}</td>
                    </tr>
                  ))}
                  {(data?.addon_revenue || []).length === 0 && (
                    <tr>
                      <td colSpan={4} className="py-8 text-center text-gray-500 dark:text-gray-400">
                        No add-on purchases recorded yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {tab === 'customer' && (
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
          <div className="mb-4">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
              <Users className="w-4 h-4 text-primary-500" />
              Revenue by Customer
            </h3>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
              {customerTotal} customers · MRR plus lifetime add-on revenue · click a row for details
            </p>
          </div>
          {customersLoading ? (
            <div className="flex justify-center py-16">
              <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-xs uppercase tracking-wide text-gray-400 border-b border-gray-100 dark:border-gray-700">
                    <th className="py-2 pr-3 font-medium">Customer</th>
                    <th className="py-2 pr-3 font-medium">Company</th>
                    <th className="py-2 pr-3 font-medium">Package</th>
                    <th className="py-2 pr-3 font-medium">Status</th>
                    <th className="py-2 pr-3 font-medium text-right">MRR</th>
                    <th className="py-2 pr-3 font-medium text-right">Addons</th>
                    <th className="py-2 font-medium text-right">Combined</th>
                  </tr>
                </thead>
                <tbody>
                  {customers.map((row) => (
                    <tr
                      key={row.tenant_id}
                      className="border-b border-gray-50 dark:border-gray-800/80 last:border-0 hover:bg-gray-50 dark:hover:bg-gray-900/40 cursor-pointer"
                      onClick={() => setSelectedCustomerId(row.tenant_id)}
                    >
                      <td className="py-3 pr-3">
                        <div className="font-medium text-gray-900 dark:text-white">{row.full_name || '—'}</div>
                        <div className="text-xs text-gray-400">{row.email || '—'}</div>
                      </td>
                      <td className="py-3 pr-3">
                        <Link
                          to={`/admin/tenants/${row.tenant_id}`}
                          className="text-primary-600 dark:text-primary-400 hover:underline"
                          onClick={(e) => e.stopPropagation()}
                        >
                          {row.tenant_name}
                        </Link>
                      </td>
                      <td className="py-3 pr-3">
                        <div className="font-medium text-gray-900 dark:text-white">
                          {row.plan_name || getPlanName(row.plan)}
                        </div>
                        <StatusBadge status={row.plan_status} />
                      </td>
                      <td className="py-3 pr-3">
                        <StatusBadge status={row.is_active ? 'active' : 'inactive'} />
                      </td>
                      <td className="py-3 pr-3 text-right tabular-nums">${row.mrr.toLocaleString()}/mo</td>
                      <td className="py-3 pr-3 text-right tabular-nums">${row.addon_revenue_total.toLocaleString()}</td>
                      <td className="py-3 text-right tabular-nums font-semibold">${row.total_revenue.toLocaleString()}</td>
                    </tr>
                  ))}
                  {customers.length === 0 && (
                    <tr>
                      <td colSpan={7} className="py-8 text-center text-gray-500 dark:text-gray-400">
                        No customer revenue yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {selectedPlan && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
          <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl w-full max-w-3xl border border-gray-200 dark:border-gray-700 max-h-[85vh] flex flex-col">
            <div className="flex items-start justify-between gap-4 px-5 py-4 border-b border-gray-100 dark:border-gray-800">
              <div>
                <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex flex-wrap items-center gap-2">
                  <Users className="w-5 h-5 text-primary-500" />
                  {planLabel(selectedPlan, getPlanName)}
                  <StatusBadge status={selectedPlan.status} />
                </h2>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                  {selectedPlan.active_count} active · {selectedPlan.count} total · ${selectedPlan.revenue.toLocaleString()}/mo MRR
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedPlan(null)}
                className="p-2 rounded-xl text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="overflow-y-auto flex-1 p-5">
              {buyersLoading ? (
                <div className="flex justify-center py-16">
                  <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
                </div>
              ) : buyers.length === 0 ? (
                <p className="text-sm text-gray-500 dark:text-gray-400 text-center py-12">No tenants on this package.</p>
              ) : (
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-xs uppercase tracking-wide text-gray-400 border-b border-gray-100 dark:border-gray-700">
                      <th className="py-2 pr-3 font-medium">Buyer</th>
                      <th className="py-2 pr-3 font-medium">Company</th>
                      <th className="py-2 pr-3 font-medium">Status</th>
                      <th className="py-2 font-medium text-right">MRR</th>
                    </tr>
                  </thead>
                  <tbody>
                    {buyers.map((buyer) => (
                      <tr key={buyer.tenant_id} className="border-b border-gray-50 dark:border-gray-800/80 last:border-0">
                        <td className="py-3 pr-3">
                          <div className="font-medium text-gray-900 dark:text-white">{buyer.full_name || '—'}</div>
                          <div className="text-xs text-gray-400">{buyer.email || '—'}</div>
                        </td>
                        <td className="py-3 pr-3">
                          <Link
                            to={`/admin/tenants/${buyer.tenant_id}`}
                            className="text-primary-600 dark:text-primary-400 hover:underline"
                            onClick={() => setSelectedPlan(null)}
                          >
                            {buyer.tenant_name}
                          </Link>
                        </td>
                        <td className="py-3 pr-3">
                          <StatusBadge status={buyer.is_active ? 'active' : 'inactive'} />
                        </td>
                        <td className="py-3 text-right tabular-nums font-medium">
                          ${buyer.mrr.toLocaleString()}/mo
                          {buyer.billing_period_months > 1 && (
                            <div className="text-[10px] text-gray-400 font-normal">
                              ${buyer.period_price.toLocaleString()} / {buyer.billing_period_months} mo
                            </div>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>
        </div>
      )}

      {selectedCustomerId && (
        <CustomerRevenueDetailModal
          tenantId={selectedCustomerId}
          onClose={() => setSelectedCustomerId(null)}
        />
      )}
    </div>
  );
}
