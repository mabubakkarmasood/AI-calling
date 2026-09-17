import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Loader2, X, DollarSign, ShoppingBag } from 'lucide-react';
import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from 'recharts';
import { adminApi } from '../../services/api';
import StatusBadge from './StatusBadge';
import { REVENUE_CHART_COLORS } from './revenueConstants';
import { revenueDistributionTooltipContent } from './revenueChartTooltip';
import toast from 'react-hot-toast';

export interface CustomerRevenueDetail {
  tenant_id: string;
  tenant_name: string;
  full_name: string;
  email: string | null;
  is_active: boolean;
  package: {
    plan: string;
    plan_name: string;
    plan_status: 'active' | 'deactivated' | 'deleted';
    period_price: number;
    billing_period_months: number;
    mrr: number;
  };
  package_distribution: Array<{ plan: string; plan_name: string; count: number; mrr: number }>;
  addon_revenue_total: number;
  addon_breakdown: Array<{
    addon_slug: string;
    addon_name: string;
    purchase_count: number;
    total_revenue: number;
  }>;
  addon_purchases: Array<{
    id: string;
    kind: string;
    addon_slug: string;
    addon_name: string;
    amount: number;
    occurred_at: string | null;
    credit_amount: number | null;
    pack_quantity: number | null;
  }>;
  addon_credits: Record<string, unknown>;
  package_history: Array<{
    id: string;
    order_label: string | null;
    stripe_invoice_id: string | null;
    plan: string;
    plan_name: string;
    plan_status: 'active' | 'deactivated' | 'deleted';
    period_price: number;
    billing_period_months: number;
    mrr: number;
    amount_paid: number;
    status: string;
    occurred_at: string | null;
    is_current: boolean;
  }>;
  total_revenue: number;
}

interface Props {
  tenantId: string;
  onClose: () => void;
}

type DetailTab = 'package' | 'addon';

export default function CustomerRevenueDetailModal({ tenantId, onClose }: Props) {
  const [detail, setDetail] = useState<CustomerRevenueDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<DetailTab>('package');

  useEffect(() => {
    setLoading(true);
    adminApi
      .getBillingRevenueCustomerDetail(tenantId)
      .then(({ data }) => setDetail(data))
      .catch(() => {
        toast.error('Failed to load customer revenue');
        onClose();
      })
      .finally(() => setLoading(false));
  }, [tenantId, onClose]);

  const packagePieData = useMemo(
    () =>
      (detail?.package_distribution || []).map((row, i) => ({
        name: row.plan_name,
        value: row.count,
        fill: REVENUE_CHART_COLORS[i % REVENUE_CHART_COLORS.length],
      })),
    [detail?.package_distribution],
  );

  const addonPieData = useMemo(
    () =>
      (detail?.addon_breakdown || [])
        .filter((row) => row.total_revenue > 0 || row.purchase_count > 0)
        .map((row, i) => ({
          name: row.addon_name,
          value: row.total_revenue,
          fill: REVENUE_CHART_COLORS[i % REVENUE_CHART_COLORS.length],
        })),
    [detail?.addon_breakdown],
  );

  const creditEntries = useMemo(() => {
    const credits = detail?.addon_credits;
    if (!credits || typeof credits !== 'object') return [];
    return Object.entries(credits).filter(([, v]) => v != null && v !== 0);
  }, [detail?.addon_credits]);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
      <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl w-full max-w-4xl border border-gray-200 dark:border-gray-700 max-h-[90vh] flex flex-col">
        <div className="flex items-start justify-between gap-4 px-5 py-4 border-b border-gray-100 dark:border-gray-800">
          <div>
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex flex-wrap items-center gap-2">
              <DollarSign className="w-5 h-5 text-primary-500" />
              {detail?.tenant_name || 'Customer revenue'}
              {detail && <StatusBadge status={detail.is_active ? 'active' : 'inactive'} />}
            </h2>
            {detail && (
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                {detail.full_name || '—'}
                {detail.email ? ` · ${detail.email}` : ''}
                {' · '}
                ${detail.total_revenue.toLocaleString()} combined (MRR + add-ons)
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-xl text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="px-5 pt-4">
          <div className="inline-flex rounded-xl bg-gray-100 dark:bg-gray-800 p-1 gap-1">
            {(['package', 'addon'] as DetailTab[]).map((key) => (
              <button
                key={key}
                type="button"
                onClick={() => setTab(key)}
                className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
                  tab === key
                    ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm'
                    : 'text-gray-500 hover:text-gray-700 dark:hover:text-gray-300'
                }`}
              >
                {key === 'package' ? 'By Package' : 'By Addon'}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-y-auto flex-1 p-5">
          {loading ? (
            <div className="flex justify-center py-16">
              <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
            </div>
          ) : !detail ? (
            <p className="text-sm text-gray-500 text-center py-12">Customer not found.</p>
          ) : tab === 'package' ? (
            <div className="space-y-6">
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div>
                  <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-1">Package</h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400 mb-4">Current subscription for this customer</p>
                  {packagePieData.length > 0 ? (
                    <ResponsiveContainer width="100%" height={260}>
                      <PieChart>
                        <Pie
                          data={packagePieData}
                          cx="50%"
                          cy="50%"
                          innerRadius={50}
                          outerRadius={90}
                          paddingAngle={3}
                          dataKey="value"
                        >
                          {packagePieData.map((entry, idx) => (
                            <Cell key={idx} fill={entry.fill} />
                          ))}
                        </Pie>
                        <Tooltip content={revenueDistributionTooltipContent('tenants')} />
                        <Legend verticalAlign="bottom" height={36} iconType="circle" iconSize={8} />
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <p className="text-sm text-gray-500 py-12 text-center">No package data.</p>
                  )}
                </div>
                <div>
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-xs uppercase tracking-wide text-gray-400 border-b border-gray-100 dark:border-gray-700">
                        <th className="py-2 pr-3 font-medium">Package</th>
                        <th className="py-2 pr-3 font-medium">Status</th>
                        <th className="py-2 font-medium text-right">MRR</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr className="border-b border-gray-50 dark:border-gray-800/80">
                        <td className="py-3 pr-3">
                          <div className="font-medium text-gray-900 dark:text-white">{detail.package.plan_name}</div>
                          <div className="text-xs text-gray-400 font-mono">{detail.package.plan}</div>
                        </td>
                        <td className="py-3 pr-3">
                          <StatusBadge status={detail.package.plan_status} />
                        </td>
                        <td className="py-3 text-right tabular-nums font-medium">
                          ${detail.package.mrr.toLocaleString()}/mo
                          {detail.package.billing_period_months > 1 && (
                            <div className="text-[10px] text-gray-400 font-normal">
                              ${detail.package.period_price.toLocaleString()} / {detail.package.billing_period_months} mo
                            </div>
                          )}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                  <Link
                    to={`/admin/tenants/${detail.tenant_id}`}
                    className="inline-block mt-4 text-sm text-primary-600 dark:text-primary-400 hover:underline"
                    onClick={onClose}
                  >
                    View tenant profile →
                  </Link>
                </div>
              </div>

              <div>
                <h4 className="text-sm font-semibold text-gray-900 dark:text-white mb-3">Package history</h4>
                <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                  Past subscription payments from usage log — frozen package at time of purchase
                </p>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-xs uppercase tracking-wide text-gray-400 border-b border-gray-100 dark:border-gray-700">
                        <th className="py-2 pr-3 font-medium">Date</th>
                        <th className="py-2 pr-3 font-medium">Package</th>
                        <th className="py-2 pr-3 font-medium">Order</th>
                        <th className="py-2 pr-3 font-medium">Status</th>
                        <th className="py-2 pr-3 font-medium text-right">MRR</th>
                        <th className="py-2 font-medium text-right">Paid</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(detail.package_history || []).map((row) => (
                        <tr key={row.id} className="border-b border-gray-50 dark:border-gray-800/80 last:border-0">
                          <td className="py-3 pr-3 text-gray-500 whitespace-nowrap">
                            {row.occurred_at ? new Date(row.occurred_at).toLocaleDateString() : '—'}
                          </td>
                          <td className="py-3 pr-3">
                            <div className="font-medium text-gray-900 dark:text-white flex flex-wrap items-center gap-2">
                              {row.plan_name}
                              {row.is_current && (
                                <span className="text-[10px] uppercase tracking-wide text-emerald-600 dark:text-emerald-400 font-semibold">
                                  Current
                                </span>
                              )}
                            </div>
                            <div className="text-xs text-gray-400 font-mono">{row.plan}</div>
                          </td>
                          <td className="py-3 pr-3">
                            <Link
                              to={`/admin/usage-log/order/${row.id}`}
                              className="text-primary-600 dark:text-primary-400 hover:underline text-xs font-mono"
                              onClick={onClose}
                            >
                              {row.order_label || row.stripe_invoice_id || row.id.slice(0, 8)}
                            </Link>
                          </td>
                          <td className="py-3 pr-3">
                            <StatusBadge status={row.status === 'active' ? 'active' : 'inactive'} />
                          </td>
                          <td className="py-3 pr-3 text-right tabular-nums">
                            ${row.mrr.toLocaleString()}/mo
                            {row.billing_period_months > 1 && (
                              <div className="text-[10px] text-gray-400 font-normal">
                                ${row.period_price.toLocaleString()} / {row.billing_period_months} mo
                              </div>
                            )}
                          </td>
                          <td className="py-3 text-right tabular-nums font-medium">
                            ${row.amount_paid.toLocaleString()}
                          </td>
                        </tr>
                      ))}
                      {(detail.package_history || []).length === 0 && (
                        <tr>
                          <td colSpan={6} className="py-8 text-center text-gray-500 dark:text-gray-400">
                            No package purchase history recorded yet.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>
          ) : (
            <div className="space-y-6">
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div>
                  <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-2">
                    <ShoppingBag className="w-4 h-4 text-amber-500" />
                    Addon spending
                  </h3>
                  <p className="text-xs text-gray-500 dark:text-gray-400 mb-4">
                    All-time add-on revenue: ${detail.addon_revenue_total.toLocaleString()}
                  </p>
                  {addonPieData.length > 0 ? (
                    <ResponsiveContainer width="100%" height={260}>
                      <PieChart>
                        <Pie
                          data={addonPieData}
                          cx="50%"
                          cy="50%"
                          innerRadius={50}
                          outerRadius={90}
                          paddingAngle={3}
                          dataKey="value"
                        >
                          {addonPieData.map((entry, idx) => (
                            <Cell key={idx} fill={entry.fill} />
                          ))}
                        </Pie>
                        <Tooltip content={revenueDistributionTooltipContent('currency')} />
                        <Legend verticalAlign="bottom" height={36} iconType="circle" iconSize={8} />
                      </PieChart>
                    </ResponsiveContainer>
                  ) : (
                    <p className="text-sm text-gray-500 py-12 text-center">No add-on purchases yet.</p>
                  )}
                </div>
                <div>
                  <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-3">Breakdown</h3>
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-xs uppercase tracking-wide text-gray-400 border-b border-gray-100 dark:border-gray-700">
                        <th className="py-2 pr-3 font-medium">Addon</th>
                        <th className="py-2 pr-3 font-medium">Purchases</th>
                        <th className="py-2 font-medium text-right">Total</th>
                      </tr>
                    </thead>
                    <tbody>
                      {detail.addon_breakdown.map((row) => (
                        <tr key={row.addon_slug} className="border-b border-gray-50 dark:border-gray-800/80 last:border-0">
                          <td className="py-3 pr-3">
                            <div className="font-medium text-gray-900 dark:text-white">{row.addon_name}</div>
                            <div className="text-xs text-gray-400 font-mono">{row.addon_slug}</div>
                          </td>
                          <td className="py-3 pr-3 tabular-nums">{row.purchase_count}</td>
                          <td className="py-3 text-right tabular-nums font-semibold">
                            ${row.total_revenue.toLocaleString()}
                          </td>
                        </tr>
                      ))}
                      {detail.addon_breakdown.length === 0 && (
                        <tr>
                          <td colSpan={3} className="py-8 text-center text-gray-500">
                            No add-ons purchased.
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {creditEntries.length > 0 && (
                <div className="rounded-xl border border-gray-100 dark:border-gray-700/80 p-4">
                  <h4 className="text-sm font-semibold text-gray-900 dark:text-white mb-2">Remaining credits</h4>
                  <div className="flex flex-wrap gap-3">
                    {creditEntries.map(([key, value]) => (
                      <div key={key} className="text-sm px-3 py-1.5 rounded-lg bg-gray-50 dark:bg-gray-800/80">
                        <span className="text-gray-500 dark:text-gray-400 font-mono text-xs">{key}: </span>
                        <span className="font-medium tabular-nums">{String(value)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {detail.addon_purchases.length > 0 && (
                <div>
                  <h4 className="text-sm font-semibold text-gray-900 dark:text-white mb-3">Purchase history</h4>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="text-left text-xs uppercase tracking-wide text-gray-400 border-b border-gray-100 dark:border-gray-700">
                          <th className="py-2 pr-3 font-medium">Date</th>
                          <th className="py-2 pr-3 font-medium">Addon</th>
                          <th className="py-2 pr-3 font-medium">Credits</th>
                          <th className="py-2 font-medium text-right">Amount</th>
                        </tr>
                      </thead>
                      <tbody>
                        {detail.addon_purchases.map((row) => (
                          <tr key={row.id} className="border-b border-gray-50 dark:border-gray-800/80 last:border-0">
                            <td className="py-3 pr-3 text-gray-500 whitespace-nowrap">
                              {row.occurred_at ? new Date(row.occurred_at).toLocaleDateString() : '—'}
                            </td>
                            <td className="py-3 pr-3">
                              <div className="font-medium text-gray-900 dark:text-white">{row.addon_name}</div>
                            </td>
                            <td className="py-3 pr-3 tabular-nums text-gray-600 dark:text-gray-300">
                              {row.credit_amount != null ? row.credit_amount.toLocaleString() : '—'}
                            </td>
                            <td className="py-3 text-right tabular-nums font-medium">${row.amount.toLocaleString()}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
