import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowDown, ArrowUp, ArrowUpDown, CreditCard, Eye, Search, Filter, ShoppingCart } from 'lucide-react';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import AdminPagination from '../../components/admin/AdminPagination';
import toast from 'react-hot-toast';
import { useAdminPlanNames } from '../../hooks/useAdminPlanNames';

interface Subscription {
  id: string;
  /** subscription | addon */
  order_type?: 'subscription' | 'addon';
  addon_order_id?: string | null;
  addon_slug?: string | null;
  addon_name?: string | null;
  stripe_session_id?: string | null;
  credit_amount?: number | null;
  unit?: string | null;
  /** Account id — use for order detail navigation when `id` is a Stripe invoice id */
  tenant_id?: string;
  name: string;
  /** From primary admin user full_name (same tenant) */
  first_name?: string;
  last_name?: string;
  subscription_plan: string;
  /** Stripe sub id or tenant id — same as list `order_id` from API */
  order_id?: string;
  stripe_invoice_id?: string | null;
  invoice_number?: string | null;
  /** Stripe invoice lifecycle (e.g. paid, open, void) when loaded from /admin/billing/orders */
  invoice_status?: string | null;
  /** Normalized label (Paid, UnPaid, Pending, Cancelled, …) */
  payment_status?: string | null;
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
  /** When set, passed with `invoice` so Order info loads that purchase (see usage_log_orders). */
  usage_log_order_id?: string | null;
}

/** Orders list: prefer `payment_status`; fall back to `invoice_status` so the pill is never empty. */
function ordersPaymentStatusLabel(s: Subscription): string {
  const ps = (s.payment_status || '').trim();
  if (ps) return ps;
  const inv = (s.invoice_status || '').trim().toLowerCase();
  if (inv === 'paid') return 'Paid';
  if (inv === 'open') return 'UnPaid';
  if (inv === 'void' || inv === 'uncollectible') return 'Cancelled';
  if (inv === 'draft') return 'UnPaid';
  if (inv) return inv.charAt(0).toUpperCase() + inv.slice(1);
  return 'UnPaid';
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

const PAGE_SIZE = 50;

type BillingSortKey = 'first_name' | 'last_name' | 'order_id' | 'plan_name' | 'date';

function SortHeader({
  label,
  sortKey,
  currentSort,
  sortDir,
  onSort,
  align = 'left',
}: {
  label: string;
  sortKey: BillingSortKey;
  currentSort: BillingSortKey;
  sortDir: 'asc' | 'desc';
  onSort: (k: BillingSortKey) => void;
  align?: 'left' | 'right' | 'center';
}) {
  const active = currentSort === sortKey;
  const alignCls = align === 'right' ? 'text-right justify-end' : align === 'center' ? 'text-center justify-center' : 'text-left';
  return (
    <th className={`py-3 px-4 font-medium text-gray-500 dark:text-gray-400 ${alignCls}`}>
      <button
        type="button"
        className={`inline-flex items-center gap-1.5 max-w-full rounded-lg px-1 -ml-1 hover:bg-gray-100 dark:hover:bg-gray-800/80 hover:text-gray-700 dark:hover:text-gray-200 transition-colors ${alignCls}`}
        onClick={(e) => {
          e.stopPropagation();
          onSort(sortKey);
        }}
      >
        <span className="truncate">{label}</span>
        {active ? (
          sortDir === 'asc' ? (
            <ArrowUp className="w-3.5 h-3.5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden />
          ) : (
            <ArrowDown className="w-3.5 h-3.5 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden />
          )
        ) : (
          <ArrowUpDown className="w-3.5 h-3.5 shrink-0 opacity-35" aria-hidden />
        )}
      </button>
    </th>
  );
}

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
  /** Orders: newest row first (by account / list date). Subscriptions: alphabetical by last name. */
  const [sortBy, setSortBy] = useState<BillingSortKey>(() => (variant === 'orders' ? 'date' : 'last_name'));
  const [sortDir, setSortDir] = useState<'asc' | 'desc'>(() => (variant === 'orders' ? 'desc' : 'asc'));
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const { getPlanName } = useAdminPlanNames();
  const navigate = useNavigate();

  const handleBillingSort = (key: BillingSortKey) => {
    if (sortBy === key) setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    else {
      setSortBy(key);
      setSortDir(key === 'date' ? 'desc' : 'asc');
    }
  };

  useEffect(() => {
    setLoading(true);
    const billingReq = variant === 'orders' ? adminApi.getBillingOrders() : adminApi.getBillingSubscriptions();
    Promise.all([billingReq, adminApi.getPlans()])
      .then(([subsRes, plansRes]) => {
        setSubs(subsRes.data || []);
        setPlansMeta(plansRes.data || []);
      })
      .catch(() => toast.error(variant === 'orders' ? 'Failed to load orders' : 'Failed to load subscriptions'))
      .finally(() => setLoading(false));
  }, [variant]);

  useEffect(() => {
    setPage(1);
  }, [search, planFilter, statusFilter, paymentFilter, variant]);

  const planMetaMap = new Map(plansMeta.map((p) => [p.slug, p]));

  const filtered = subs.filter((s) => {
    if (search) {
      const t = search.toLowerCase();
      const oid = String(s.order_id ?? s.stripe_subscription_id ?? s.id).toLowerCase();
      const hit =
        s.name.toLowerCase().includes(t)
        || (s.first_name || '').toLowerCase().includes(t)
        || (s.last_name || '').toLowerCase().includes(t)
        || s.subscription_plan.toLowerCase().includes(t)
        || getPlanName(s.subscription_plan).toLowerCase().includes(t)
        || (s.plan_name || '').toLowerCase().includes(t)
        || oid.includes(t)
        || (s.stripe_invoice_id && String(s.stripe_invoice_id).toLowerCase().includes(t));
      if (!hit) return false;
    }
    if (planFilter && s.subscription_plan !== planFilter) return false;
    if (variant !== 'orders') {
      if (statusFilter === 'active' && !s.is_active) return false;
      if (statusFilter === 'inactive' && s.is_active) return false;
      if (paymentFilter && s.payment_method !== paymentFilter) return false;
    }
    return true;
  });

  const sortedFiltered = useMemo(() => {
    const arr = [...filtered];
    const m = sortDir === 'asc' ? 1 : -1;
    arr.sort((a, b) => {
      let cmp = 0;
      if (sortBy === 'first_name') {
        cmp = (a.first_name || '').localeCompare(b.first_name || '', undefined, { sensitivity: 'base' });
        if (cmp === 0) cmp = (a.last_name || '').localeCompare(b.last_name || '', undefined, { sensitivity: 'base' });
      } else if (sortBy === 'last_name') {
        cmp = (a.last_name || '').localeCompare(b.last_name || '', undefined, { sensitivity: 'base' });
        if (cmp === 0) cmp = (a.first_name || '').localeCompare(b.first_name || '', undefined, { sensitivity: 'base' });
      } else if (sortBy === 'order_id') {
        cmp = String(a.order_id ?? a.stripe_subscription_id ?? a.id).localeCompare(
          String(b.order_id ?? b.stripe_subscription_id ?? b.id),
        );
      } else if (sortBy === 'date') {
        const ta = a.created_at ? Date.parse(a.created_at) : 0;
        const tb = b.created_at ? Date.parse(b.created_at) : 0;
        cmp = ta - tb;
        if (cmp === 0) {
          cmp = String(a.order_id ?? a.stripe_subscription_id ?? a.id).localeCompare(
            String(b.order_id ?? b.stripe_subscription_id ?? b.id),
          );
        }
      } else {
        const pa = a.plan_name ?? getPlanName(a.subscription_plan);
        const pb = b.plan_name ?? getPlanName(b.subscription_plan);
        cmp = pa.localeCompare(pb, undefined, { sensitivity: 'base' });
      }
      return cmp * m;
    });
    return arr;
  }, [filtered, sortBy, sortDir, getPlanName]);

  const totalFiltered = sortedFiltered.length;
  const totalPages = Math.max(1, Math.ceil(totalFiltered / PAGE_SIZE));
  const pagedRows = sortedFiltered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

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
              Each row is one <strong className="font-medium text-gray-600 dark:text-gray-300">Stripe invoice</strong> for
              that customer — paid, pending collection, voided, or cancelled — so you can reconcile every checkout outcome.
              View opens the client&apos;s subscription detail.
            </p>
          )}
        </div>
        <span className="text-sm text-gray-500 shrink-0">{totalFiltered} of {subs.length}</span>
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
          {!isOrders && (
            <>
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
            </>
          )}
        </div>

        {(planFilter || (!isOrders && (statusFilter || paymentFilter)) || search) && (
          <button onClick={() => { setSearch(''); setPlanFilter(''); setStatusFilter(''); setPaymentFilter(''); }}
            className="text-xs text-amber-600 hover:text-amber-700 font-medium">Clear filters</button>
        )}
      </div>

      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm overflow-x-auto">
        {!loading && totalFiltered > 0 && (
          <div className="px-4 pt-4">
            <AdminPagination
              page={page}
              totalPages={totalPages}
              total={totalFiltered}
              pageSize={PAGE_SIZE}
              onPageChange={setPage}
              loading={loading}
            />
          </div>
        )}
        {loading ? (
          <div className="flex items-center justify-center h-48"><div className="w-6 h-6 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
        ) : isOrders ? (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700">
                <SortHeader label="First name" sortKey="first_name" currentSort={sortBy} sortDir={sortDir} onSort={handleBillingSort} />
                <SortHeader label="Last name" sortKey="last_name" currentSort={sortBy} sortDir={sortDir} onSort={handleBillingSort} />
                <SortHeader label="Order ID" sortKey="order_id" currentSort={sortBy} sortDir={sortDir} onSort={handleBillingSort} />
                <SortHeader label="Package / add-on" sortKey="plan_name" currentSort={sortBy} sortDir={sortDir} onSort={handleBillingSort} />
                <th className="text-left py-3 px-4 font-medium text-gray-500">Type</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Status</th>
                <th className="text-right py-3 px-4 font-medium text-gray-500">Price</th>
                <SortHeader label="Date" sortKey="date" currentSort={sortBy} sortDir={sortDir} onSort={handleBillingSort} />
                <th className="text-center py-3 px-4 font-medium text-gray-500 w-24">View</th>
              </tr>
            </thead>
            <tbody>
              {pagedRows.map((s) => {
                const isAddon = s.order_type === 'addon';
                const oid = s.order_id ?? s.stripe_subscription_id ?? s.id;
                const pkgName = isAddon
                  ? (s.addon_name || s.plan_name || 'Add-on')
                  : (s.plan_name ?? getPlanName(s.subscription_plan));
                const rowKey = isAddon ? `addon-${s.addon_order_id || s.id}` : (s.stripe_invoice_id || s.id);
                const detailTenantId = s.tenant_id ?? s.id;
                const qs = new URLSearchParams();
                if (isAddon) {
                  qs.set('addon_order', s.addon_order_id || s.id);
                } else {
                  if (isOrders && s.stripe_invoice_id) {
                    qs.set('invoice', s.stripe_invoice_id);
                  }
                  if (isOrders && s.usage_log_order_id) {
                    qs.set('order', s.usage_log_order_id);
                  }
                }
                const qstr = qs.toString();
                const detailPath = qstr ? `${detailBase}/${detailTenantId}?${qstr}` : `${detailBase}/${detailTenantId}`;
                return (
                  <tr
                    key={rowKey}
                    className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition"
                  >
                    <td className="py-3 px-4 text-gray-900 dark:text-white">{s.first_name || '—'}</td>
                    <td className="py-3 px-4 text-gray-900 dark:text-white">{s.last_name || '—'}</td>
                    <td className="py-3 px-4 font-mono text-xs text-gray-700 dark:text-gray-300 max-w-[200px] truncate" title={String(oid)}>
                      {oid}
                    </td>
                    <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">{pkgName}</td>
                    <td className="py-3 px-4">
                      {isAddon ? (
                        <span className="text-xs px-2 py-0.5 rounded-full bg-violet-100 dark:bg-violet-900/40 text-violet-700 dark:text-violet-300 font-medium">
                          Add-on
                        </span>
                      ) : (
                        <span className="text-xs px-2 py-0.5 rounded-full bg-sky-100 dark:bg-sky-900/40 text-sky-700 dark:text-sky-300 font-medium">
                          Subscription
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <StatusBadge status={ordersPaymentStatusLabel(s)} />
                    </td>
                    <td className="py-3 px-4 text-right font-mono">${Number(s.price).toFixed(2)}</td>
                    <td className="py-3 px-4 text-xs text-gray-500 whitespace-nowrap">
                      {s.created_at ? new Date(s.created_at).toLocaleString() : '—'}
                    </td>
                    <td className="py-3 px-4 text-center">
                      <button
                        type="button"
                        className="text-xs font-medium text-amber-600 hover:text-amber-700 dark:text-amber-400 px-3 py-1.5 rounded-lg border border-amber-200 dark:border-amber-800 hover:bg-amber-50 dark:hover:bg-amber-950/30 inline-flex items-center gap-1"
                        onClick={() => navigate(detailPath)}
                      >
                        <Eye className="w-3.5 h-3.5" /> View
                      </button>
                    </td>
                  </tr>
                );
              })}
              {sortedFiltered.length === 0 && (
                <tr><td colSpan={9} className="text-center py-8 text-gray-400">No orders found</td></tr>
              )}
            </tbody>
          </table>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700">
                <SortHeader label="First name" sortKey="first_name" currentSort={sortBy} sortDir={sortDir} onSort={handleBillingSort} />
                <SortHeader label="Last name" sortKey="last_name" currentSort={sortBy} sortDir={sortDir} onSort={handleBillingSort} />
                <SortHeader label="Current package" sortKey="plan_name" currentSort={sortBy} sortDir={sortDir} onSort={handleBillingSort} />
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
              {pagedRows.map((s) => (
                <tr key={s.id} className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition cursor-pointer" onClick={() => navigate(`${detailBase}/${s.id}`)}>
                  <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">{s.first_name || '—'}</td>
                  <td className="py-3 px-4 font-medium text-gray-900 dark:text-white">{s.last_name || '—'}</td>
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
              {sortedFiltered.length === 0 && (
                <tr><td colSpan={11} className="text-center py-8 text-gray-400">No subscriptions found</td></tr>
              )}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
