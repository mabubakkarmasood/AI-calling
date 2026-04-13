import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { CreditCard, Eye, Search, Filter, ShoppingCart } from 'lucide-react';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import toast from 'react-hot-toast';
import { useAdminPlanNames } from '../../hooks/useAdminPlanNames';

interface Subscription {
  id: string;
  name: string;
  subscription_plan: string;
  /** Stripe sub id or tenant id — same as list `order_id` from API */
  order_id?: string;
  plan_id?: string | null;
  plan_name?: string;
  price: number;
  stripe_customer_id: string | null;
  stripe_subscription_id: string | null;
  payment_method: string;
  is_active: boolean;
  calls_used: number;
  calls_limit: number;
  docs_used: number;
  docs_limit: number;
  tokens_used: number;
  created_at: string | null;
}
interface PlanMeta {
  slug: string;
  name: string;
  features: string[];
}

function MiniBar({ used, limit }: { used: number; limit: number }) {
  const pct = limit > 0 ? Math.min((used / limit) * 100, 100) : 0;
  const isHigh = pct >= 80;
  return (
    <div className="flex items-center gap-2">
      <div className="w-16 h-1.5 bg-gray-200 dark:bg-gray-700 rounded-full overflow-hidden">
        <div className={`h-full rounded-full ${isHigh ? 'bg-red-500' : 'bg-emerald-500'}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs text-gray-500 font-mono">{used}/{limit > 0 ? limit : '∞'}</span>
    </div>
  );
}

export type BillingListVariant = 'subscriptions' | 'orders';

interface AdminBillingSubscriptionsProps {
  /** `orders` = Sales view (navigates to /admin/orders/:id); `subscriptions` = Catalog view */
  variant?: BillingListVariant;
}

export default function AdminBillingSubscriptions({ variant = 'subscriptions' }: AdminBillingSubscriptionsProps) {
  const [subs, setSubs] = useState<Subscription[]>([]);
  const [plansMeta, setPlansMeta] = useState<PlanMeta[]>([]);
  const [search, setSearch] = useState('');
  const [planFilter, setPlanFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [paymentFilter, setPaymentFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const { getPlanName } = useAdminPlanNames();
  const navigate = useNavigate();

  useEffect(() => {
    Promise.all([adminApi.getBillingSubscriptions(), adminApi.getPlans()])
      .then(([subsRes, plansRes]) => {
        setSubs(subsRes.data || []);
        setPlansMeta(plansRes.data || []);
      })
      .catch(() => toast.error(variant === 'orders' ? 'Failed to load orders' : 'Failed to load subscriptions'))
      .finally(() => setLoading(false));
  }, []);

  const planMetaMap = new Map(plansMeta.map((p) => [p.slug, p]));

  const filtered = subs.filter((s) => {
    if (search
      && !s.name.toLowerCase().includes(search.toLowerCase())
      && !s.subscription_plan.toLowerCase().includes(search.toLowerCase())
      && !getPlanName(s.subscription_plan).toLowerCase().includes(search.toLowerCase())
    ) return false;
    if (planFilter && s.subscription_plan !== planFilter) return false;
    if (statusFilter === 'active' && !s.is_active) return false;
    if (statusFilter === 'inactive' && s.is_active) return false;
    if (paymentFilter && s.payment_method !== paymentFilter) return false;
    return true;
  });

  const plans = [...new Set(subs.map((s) => s.subscription_plan))].sort();
  const paymentMethods = [...new Set(subs.map((s) => s.payment_method))].sort();

  const isOrders = variant === 'orders';
  const detailBase = isOrders ? '/admin/orders' : '/admin/subscriptions';
  const TitleIcon = isOrders ? ShoppingCart : CreditCard;
  const title = isOrders ? 'Orders' : 'Subscriptions';

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <TitleIcon className="w-6 h-6" /> {title}
          </h1>
          {isOrders && (
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 max-w-3xl">
              Each row is a client subscription order. Open a row for package details, Stripe IDs, payment summary, usage, and history.
            </p>
          )}
        </div>
        <span className="text-sm text-gray-500 shrink-0">{filtered.length} of {subs.length}</span>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input type="text" placeholder={isOrders ? 'Search client or package...' : 'Search tenants...'} value={search} onChange={(e) => setSearch(e.target.value)}
            className="w-full pl-10 pr-4 py-2 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl text-sm focus:ring-2 focus:ring-amber-500/30 focus:border-amber-500 outline-none" />
        </div>

        <div className="flex items-center gap-1.5">
          <Filter className="w-4 h-4 text-gray-400" />
          <select value={planFilter} onChange={(e) => setPlanFilter(e.target.value)}
            className="px-3 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm outline-none">
            <option value="">All Packages</option>
            {plans.map((p) => <option key={p} value={p}>{getPlanName(p)}</option>)}
          </select>
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}
            className="px-3 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm outline-none">
            <option value="">All Status</option>
            <option value="active">Active</option>
            <option value="inactive">Inactive</option>
          </select>
          <select value={paymentFilter} onChange={(e) => setPaymentFilter(e.target.value)}
            className="px-3 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm outline-none">
            <option value="">All Payments</option>
            {paymentMethods.map((m) => <option key={m} value={m}>{m === 'none' ? 'Free / No payment' : m.charAt(0).toUpperCase() + m.slice(1)}</option>)}
          </select>
        </div>

        {(planFilter || statusFilter || paymentFilter || search) && (
          <button onClick={() => { setSearch(''); setPlanFilter(''); setStatusFilter(''); setPaymentFilter(''); }}
            className="text-xs text-amber-600 hover:text-amber-700 font-medium">Clear filters</button>
        )}
      </div>

      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm overflow-x-auto">
        {loading ? (
          <div className="flex items-center justify-center h-48"><div className="w-6 h-6 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
        ) : isOrders ? (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700">
                <th className="text-left py-3 px-4 font-medium text-gray-500">Order ID</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Package name</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Package ID</th>
                <th className="text-right py-3 px-4 font-medium text-gray-500">Price</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Date</th>
                <th className="text-center py-3 px-4 font-medium text-gray-500 w-24">View</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((s) => {
                const oid = s.order_id ?? s.stripe_subscription_id ?? s.id;
                const pkgName = s.plan_name ?? getPlanName(s.subscription_plan);
                return (
                  <tr
                    key={s.id}
                    className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition"
                  >
                    <td className="py-3 px-4 font-mono text-xs text-gray-700 dark:text-gray-300 max-w-[200px] truncate" title={oid}>
                      {oid}
                    </td>
                    <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">{pkgName}</td>
                    <td className="py-3 px-4 font-mono text-xs text-gray-600 dark:text-gray-400 max-w-[200px] truncate" title={s.plan_id || ''}>
                      {s.plan_id || '—'}
                    </td>
                    <td className="py-3 px-4 text-right font-mono">${Number(s.price).toFixed(2)}</td>
                    <td className="py-3 px-4 text-xs text-gray-500 whitespace-nowrap">
                      {s.created_at ? new Date(s.created_at).toLocaleString() : '—'}
                    </td>
                    <td className="py-3 px-4 text-center">
                      <button
                        type="button"
                        className="text-xs font-medium text-amber-600 hover:text-amber-700 dark:text-amber-400 px-3 py-1.5 rounded-lg border border-amber-200 dark:border-amber-800 hover:bg-amber-50 dark:hover:bg-amber-950/30 inline-flex items-center gap-1"
                        onClick={() => navigate(`${detailBase}/${s.id}`)}
                      >
                        <Eye className="w-3.5 h-3.5" /> View
                      </button>
                    </td>
                  </tr>
                );
              })}
              {filtered.length === 0 && (
                <tr><td colSpan={6} className="text-center py-8 text-gray-400">No orders found</td></tr>
              )}
            </tbody>
          </table>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700">
                <th className="text-left py-3 px-4 font-medium text-gray-500">Tenant</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Current package</th>
                <th className="text-right py-3 px-4 font-medium text-gray-500">MRR</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Payment</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Features</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Calls</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Docs</th>
                <th className="text-right py-3 px-4 font-medium text-gray-500">Tokens</th>
                <th className="text-center py-3 px-4 font-medium text-gray-500">Status</th>
                <th className="w-10"></th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((s) => (
                <tr key={s.id} className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition cursor-pointer" onClick={() => navigate(`${detailBase}/${s.id}`)}>
                  <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">{s.name}</td>
                  <td className="py-3 px-4"><StatusBadge status={getPlanName(s.subscription_plan)} /></td>
                  <td className="py-3 px-4 text-right font-mono">${s.price}</td>
                  <td className="py-3 px-4">
                    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium ${
                      s.payment_method === 'stripe' ? 'bg-indigo-100 dark:bg-indigo-900/30 text-indigo-700 dark:text-indigo-400' :
                      'bg-gray-100 dark:bg-gray-700 text-gray-500'}`}>
                      <CreditCard className="w-3 h-3" />
                      {s.payment_method === 'none' ? 'Free' : s.payment_method}
                    </span>
                  </td>
                  <td className="py-3 px-4">
                    {(() => {
                      const plan = planMetaMap.get(s.subscription_plan);
                      const features = plan?.features || [];
                      const keyModules = [
                        ['Outbound', features.includes('outbound_calling') || features.includes('lead_management')],
                        ['Inbound', features.includes('inbound_calling')],
                        ['WhatsApp', features.includes('whatsapp')],
                        ['CRM', features.some((k) => k.startsWith('crm_'))],
                      ];
                      return (
                        <div className="space-y-1">
                          <div className="text-xs text-gray-500">{features.length} enabled</div>
                          <div className="flex flex-wrap gap-1">
                            {keyModules.map(([label, enabled]) => (
                              <span key={String(label)} className={`text-[10px] px-1.5 py-0.5 rounded ${enabled ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300' : 'bg-gray-100 dark:bg-gray-700 text-gray-400'}`}>
                                {String(label)}
                              </span>
                            ))}
                          </div>
                        </div>
                      );
                    })()}
                  </td>
                  <td className="py-3 px-4"><MiniBar used={s.calls_used} limit={s.calls_limit} /></td>
                  <td className="py-3 px-4"><MiniBar used={s.docs_used} limit={s.docs_limit} /></td>
                  <td className="py-3 px-4 text-right font-mono text-xs text-gray-500">{s.tokens_used.toLocaleString()}</td>
                  <td className="py-3 px-4 text-center"><StatusBadge status={s.is_active ? 'active' : 'inactive'} /></td>
                  <td className="py-3 px-4 text-center">
                    <button className="p-1.5 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg transition" title="View detail"><Eye className="w-4 h-4 text-gray-400" /></button>
                  </td>
                </tr>
              ))}
              {filtered.length === 0 && (
                <tr><td colSpan={10} className="text-center py-8 text-gray-400">No subscriptions found</td></tr>
              )}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
