import { useEffect, useState } from 'react';
import { useParams, Link, useLocation } from 'react-router-dom';
import {
  ArrowLeft, CreditCard, Phone, FileText, Zap, Users, TrendingUp,
  Calendar, DollarSign, PhoneIncoming, CheckCircle, Clock, Copy, Package,
  MapPin, User, Mail, BadgeCheck, ReceiptText, ExternalLink,
} from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts';
import { adminApi } from '../../services/api';
import StatCard from '../../components/admin/StatCard';
import StatusBadge from '../../components/admin/StatusBadge';
import ChartCard from '../../components/admin/ChartCard';
import toast from 'react-hot-toast';
import { FEATURES_CATALOG, FEATURE_LIMIT_UNITS } from './AdminPackages';

interface BuilderLineSnap {
  feature_key: string;
  label?: string;
  line_price?: number;
  sell_price?: number;
  price_unit?: string;
  data_limit?: number | null;
}

interface SubDetail {
  tenant: { id: string; name: string; domain: string | null; is_active: boolean; created_at: string | null };
  order?: { order_id: string; plan_id: string | null; package_name: string };
  purchased?: {
    snapshot: Record<string, unknown> | null;
    builder_line_items: BuilderLineSnap[];
    feature_limits: Record<string, { value: number; unit: string }>;
    billing_period_months?: number;
  };
  plan: {
    id?: string | null;
    slug: string;
    name: string;
    price_monthly: number;
    max_calls_per_month: number;
    max_documents: number;
    features: string[];
    feature_limits?: Record<string, { value: number; unit: string }>;
    builder_line_items?: BuilderLineSnap[];
  };
  payment: {
    method: string;
    stripe_customer_id: string | null;
    stripe_subscription_id: string | null;
    total_spent_estimate: number;
    months_subscribed: number;
    stripe_details?: {
      customer_email?: string | null;
      customer_name?: string | null;
      type?: string | null;
      card_brand?: string | null;
      card_last4?: string | null;
      card_exp_month?: number | null;
      card_exp_year?: number | null;
      card_funding?: string | null;
      card_country?: string | null;
      card_network?: string | null;
      card_checks?: { address_line1_check?: string | null; address_postal_code_check?: string | null; cvc_check?: string | null } | null;
      billing_name?: string | null;
      billing_email?: string | null;
      billing_phone?: string | null;
      billing_address?: {
        line1?: string | null;
        line2?: string | null;
        city?: string | null;
        state?: string | null;
        postal_code?: string | null;
        country?: string | null;
      } | null;
      last_invoice_amount?: number | null;
      last_invoice_currency?: string | null;
      last_invoice_status?: string | null;
      last_invoice_date?: number | null;
      last_invoice_url?: string | null;
    };
  };
  current_usage: { month: string; calls_used: number; calls_limit: number; calls_remaining: number; documents_used: number; documents_limit: number; documents_remaining: number; tokens_used: number };
  lifetime_stats: { total_calls: number; completed_calls: number; inbound_calls: number; user_count: number };
  usage_history: { month: string; calls: number; documents: number; tokens: number }[];
}

function catalogLabel(key: string): string {
  return FEATURES_CATALOG.find((f) => f.key === key)?.label || key;
}

function usedForLimitUnit(
  unit: string,
  cu: SubDetail['current_usage'],
): number | null {
  const u = unit.toLowerCase();
  if (u === 'calls' || u === 'call') return cu.calls_used;
  if (u === 'tokens' || u === 'token') return cu.tokens_used;
  if (u === 'imports' || u === 'documents' || u === 'document' || u === 'docs') return cu.documents_used;
  return null;
}

function mergeBuilderLinesForDisplay(purchased: BuilderLineSnap[], live: BuilderLineSnap[]): BuilderLineSnap[] {
  const liveBy = new Map<string, BuilderLineSnap>(
    live.filter((l) => l.feature_key).map((l) => [l.feature_key!, { ...l }]),
  );
  const keys = new Set<string>([
    ...(purchased.map((p) => p.feature_key).filter(Boolean) as string[]),
    ...liveBy.keys(),
  ]);
  const out: BuilderLineSnap[] = [];
  for (const fk of keys) {
    const L = { ...(liveBy.get(fk) || {}) } as BuilderLineSnap;
    const P = purchased.find((p) => p.feature_key === fk) || {};
    const m = { ...L, ...P } as BuilderLineSnap;
    if ((m.data_limit == null || m.data_limit === 0) && L.data_limit) {
      m.data_limit = L.data_limit;
    }
    out.push(m);
  }
  return out;
}

function limitUsedMetrics(
  featureKey: string,
  featureLimits: Record<string, { value: number; unit: string }>,
  purchasedLines: BuilderLineSnap[],
  cu: SubDetail['current_usage'],
  planCap?: { max_calls_per_month: number; max_documents: number },
): { limit: string; used: string; limitNum: number; usedNum: number | null } {
  const fl = featureLimits[featureKey];
  const line = purchasedLines.find((li) => li.feature_key === featureKey);
  const defaultUnit = FEATURE_LIMIT_UNITS[featureKey] || '';

  let limit = '—';
  let limitNum = 0;
  if (fl && fl.value > 0) {
    limit = `${fl.value.toLocaleString()} ${fl.unit}`;
    limitNum = fl.value;
  } else if (line?.data_limit != null && line.data_limit > 0) {
    limit = defaultUnit ? `${line.data_limit.toLocaleString()} ${defaultUnit}` : String(line.data_limit);
    limitNum = line.data_limit;
  }

  if (limitNum <= 0 && planCap && planCap.max_calls_per_month > 0) {
    if (featureKey === 'outbound_calling' || featureKey === 'inbound_calling') {
      limitNum = planCap.max_calls_per_month;
      limit = `${limitNum.toLocaleString()} calls`;
    }
  }

  const unitForUsage = (fl?.unit || defaultUnit || (limitNum > 0 && (featureKey === 'outbound_calling' || featureKey === 'inbound_calling') ? 'calls' : '') || '').trim();
  const n = usedForLimitUnit(unitForUsage, cu);
  const used =
    n != null
      ? `${n.toLocaleString()}${unitForUsage ? ` ${unitForUsage}` : ''}`
      : '—';

  return { limit, used, limitNum, usedNum: n };
}

function packageIdFromDetail(purchased: SubDetail['purchased'], planId: string | null | undefined): string {
  const snap = purchased?.snapshot;
  if (snap && typeof snap === 'object' && snap !== null && 'plan_id' in snap) {
    const pid = (snap as { plan_id?: unknown }).plan_id;
    if (pid != null && String(pid).trim() !== '') return String(pid);
  }
  return planId != null && String(planId).trim() !== '' ? String(planId) : '';
}

/** Usage bar: visible track + gradient fill (same idea as dashboard gauges). */
function FeatureLimitBar({ used, limit }: { used: number; limit: number }) {
  if (limit <= 0) return null;
  const over = used > limit;
  const pct = Math.min(100, (used / Math.max(limit, 1)) * 100);
  return (
    <div className="w-full mt-2 space-y-1">
      <div className="flex justify-between text-[10px] tabular-nums text-gray-500 dark:text-gray-400">
        <span>{pct.toFixed(0)}% of limit</span>
        <span className={over ? 'text-red-500 font-medium' : 'text-emerald-600 dark:text-emerald-400'}>
          {over ? 'Over limit' : 'Within limit'}
        </span>
      </div>
      <div className="h-2.5 w-full rounded-full bg-gray-200/90 dark:bg-gray-700/90 shadow-inner overflow-hidden ring-1 ring-inset ring-gray-300/40 dark:ring-gray-600/50">
        <div
          className={`h-full rounded-full transition-all duration-500 ease-out shadow-sm ${
            over
              ? 'bg-gradient-to-r from-red-500 to-orange-500'
              : 'bg-gradient-to-r from-emerald-400 via-emerald-500 to-teal-500'
          }`}
          style={{ width: `${Math.min(100, pct)}%` }}
        />
      </div>
    </div>
  );
}

function UsageBar({ used, limit, label, color }: { used: number; limit: number; label: string; color: string }) {
  const pct = limit > 0 ? Math.min((used / limit) * 100, 100) : 0;
  const isOver = pct >= 90;
  return (
    <div>
      <div className="flex justify-between text-sm mb-1">
        <span className="font-medium text-gray-700 dark:text-gray-300">{label}</span>
        <span className={`font-mono text-xs ${isOver ? 'text-red-500 font-bold' : 'text-gray-500'}`}>
          {used.toLocaleString()} / {limit > 0 ? limit.toLocaleString() : '∞'}
        </span>
      </div>
      <div className="w-full h-2.5 bg-gray-200 dark:bg-gray-700 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all ${isOver ? 'bg-red-500' : color}`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

export default function AdminSubscriptionDetail() {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const listPath = location.pathname.startsWith('/admin/orders') ? '/admin/orders' : '/admin/subscriptions';
  /** Orders detail is a lighter view: package + payment + feature limits only (no usage dashboard / charts). */
  const isOrdersRoute = location.pathname.startsWith('/admin/orders');
  const [data, setData] = useState<SubDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!id) return;
    adminApi.getSubscriptionDetail(id)
      .then(({ data }) => setData(data))
      .catch(() => toast.error('Failed to load subscription detail'))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <div className="flex items-center justify-center h-64"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;
  if (!data) return <div className="text-center py-12 text-gray-500">Not found</div>;

  const { tenant, plan, payment, current_usage, lifetime_stats, usage_history, purchased } = data;
  const purchasedLines = Array.isArray(purchased?.builder_line_items) ? purchased!.builder_line_items : [];
  const featureLimitsSnap = purchased?.feature_limits && typeof purchased.feature_limits === 'object' ? purchased.feature_limits : {};
  const planLimits = plan.feature_limits && typeof plan.feature_limits === 'object' ? plan.feature_limits : {};
  const featureLimits = { ...planLimits, ...featureLimitsSnap };
  const purchasedLinesMerged = mergeBuilderLinesForDisplay(purchasedLines, plan.builder_line_items || []);
  const packageIdStr = packageIdFromDetail(purchased, plan.id);
  const planCap = { max_calls_per_month: plan.max_calls_per_month, max_documents: plan.max_documents };

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <Link to={listPath} className="p-2 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-xl transition">
          <ArrowLeft className="w-5 h-5" />
        </Link>
        <div className="flex-1">
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{tenant.name}</h1>
          <p className="text-sm text-gray-500">{tenant.domain || 'No domain'} &middot; Created {tenant.created_at ? new Date(tenant.created_at).toLocaleDateString() : '-'}</p>
        </div>
        <StatusBadge status={tenant.is_active ? 'active' : 'inactive'} />
      </div>

      {purchasedLinesMerged.length > 0 && (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md shadow-slate-200/30 dark:shadow-none overflow-hidden">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Purchased package (snapshot)</h3>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Line items and limits at purchase time</p>
          </div>
          <div className="overflow-x-auto px-2 pb-2">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-[10px] font-semibold uppercase tracking-wide text-gray-400 dark:text-gray-500">
                  <th className="py-3 pl-4 pr-3">Property</th>
                  <th className="py-3 pr-3">Mode</th>
                  <th className="py-3 pr-3 text-right">Cost</th>
                  <th className="py-3 pr-3 text-right">Sell</th>
                  <th className="py-3 pr-4 text-right">Limit</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700/60">
                {purchasedLinesMerged.map((li) => (
                  <tr key={li.feature_key} className="hover:bg-gray-50/80 dark:hover:bg-gray-800/40 transition-colors">
                    <td className="py-3 pl-4 pr-3 font-medium text-gray-900 dark:text-gray-100">{li.label || catalogLabel(li.feature_key)}</td>
                    <td className="py-3 pr-3 font-mono text-xs text-gray-600 dark:text-gray-400">{li.price_unit || '—'}</td>
                    <td className="py-3 pr-3 text-right font-mono tabular-nums text-gray-700 dark:text-gray-300">${Number(li.line_price ?? 0).toFixed(2)}</td>
                    <td className="py-3 pr-3 text-right font-mono tabular-nums text-emerald-700 dark:text-emerald-400">${Number(li.sell_price ?? li.line_price ?? 0).toFixed(2)}</td>
                    <td className="py-3 pr-4 text-right font-mono tabular-nums">{(li.data_limit != null && li.data_limit > 0) ? li.data_limit : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Package & Payment Info */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-gradient-to-b from-white via-white to-slate-50/70 dark:from-gray-800 dark:via-gray-800 dark:to-gray-900/40 shadow-md shadow-slate-200/40 dark:shadow-none overflow-hidden">
          <div className="border-b border-gray-100 dark:border-gray-700/80 bg-gradient-to-r from-violet-500/[0.06] via-transparent to-emerald-500/[0.04] px-6 py-5">
            <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
              <div className="flex items-start gap-4 min-w-0">
                <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-500 to-indigo-600 text-white shadow-lg shadow-violet-500/25 ring-4 ring-white dark:ring-gray-800">
                  <Package className="w-7 h-7" strokeWidth={1.75} />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-semibold uppercase tracking-wider text-violet-600/90 dark:text-violet-300/90">Live package</p>
                  <h3 className="mt-0.5 text-2xl font-bold tracking-tight text-gray-900 dark:text-white capitalize">{plan.name}</h3>
                  <p className="mt-1 flex flex-wrap items-baseline gap-x-1">
                    <span className="text-3xl font-bold tabular-nums text-emerald-600 dark:text-emerald-400">${Number(plan.price_monthly).toFixed(2)}</span>
                    <span className="text-sm font-medium text-gray-400 dark:text-gray-500">/ billing period</span>
                  </p>
                </div>
              </div>
              {packageIdStr ? (
                <div className="flex flex-col gap-1.5 sm:items-end sm:text-right w-full sm:max-w-[min(100%,20rem)]">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-gray-400">Package ID</span>
                  <button
                    type="button"
                    title={packageIdStr}
                    onClick={() => {
                      navigator.clipboard.writeText(packageIdStr).then(() => toast.success('Package ID copied'));
                    }}
                    className="group flex w-full sm:w-auto items-center justify-between gap-2 rounded-xl border border-gray-200/90 bg-gray-50/90 px-3 py-2 text-left font-mono text-[11px] text-gray-800 shadow-sm transition hover:border-emerald-300 hover:bg-emerald-50/50 dark:border-gray-600 dark:bg-gray-900/50 dark:text-gray-100 dark:hover:border-emerald-600 dark:hover:bg-emerald-950/30"
                  >
                    <span className="truncate">
                      {packageIdStr.length > 28 ? `${packageIdStr.slice(0, 10)}…${packageIdStr.slice(-8)}` : packageIdStr}
                    </span>
                    <Copy className="h-3.5 w-3.5 shrink-0 text-gray-400 transition group-hover:text-emerald-600 dark:group-hover:text-emerald-400" />
                  </button>
                </div>
              ) : null}
            </div>
          </div>

          {plan.features.length > 0 && (
            <div className="p-6 pt-5">
              <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
                <div>
                  <h4 className="text-sm font-semibold text-gray-900 dark:text-white">Features &amp; usage</h4>
                  <p className="text-xs text-gray-500 dark:text-gray-400">Billing month {current_usage.month}</p>
                </div>
              </div>

              <div className="overflow-hidden rounded-xl border border-gray-200/70 dark:border-gray-700/80 bg-gray-50/50 dark:bg-gray-900/20 divide-y divide-gray-200/70 dark:divide-gray-700/80">
                {plan.features.map((f, i) => {
                  const { limit, used, limitNum, usedNum } = limitUsedMetrics(
                    f,
                    featureLimits,
                    purchasedLinesMerged,
                    current_usage,
                    planCap,
                  );
                  const showBar = limitNum > 0 && usedNum != null;
                  const limitEmpty = limit === '—';
                  const usedEmpty = used === '—';
                  return (
                    <div
                      key={`${f}-${i}`}
                      className="flex flex-col gap-4 bg-white/80 dark:bg-gray-800/40 px-4 py-4 sm:flex-row sm:items-start sm:justify-between sm:gap-6"
                    >
                      <div className="flex gap-3 min-w-0">
                        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-500/12 text-emerald-600 dark:text-emerald-400 ring-1 ring-emerald-500/15">
                          <CheckCircle className="h-4 w-4" strokeWidth={2.25} />
                        </div>
                        <p className="font-medium leading-snug text-gray-900 dark:text-gray-100 pt-0.5">{catalogLabel(f)}</p>
                      </div>

                      <div className="flex w-full flex-col gap-2 sm:w-auto sm:min-w-[260px] sm:max-w-[320px] sm:items-end">
                        <div className="grid w-full grid-cols-2 gap-3 sm:max-w-xs">
                          <div className="rounded-lg bg-slate-50/90 px-3 py-2 text-center dark:bg-gray-900/50 ring-1 ring-slate-200/60 dark:ring-gray-600/50">
                            <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400 dark:text-gray-500">Limit</p>
                            <p className="mt-0.5 font-mono text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                              {limitEmpty ? <span className="font-normal italic text-gray-400 dark:text-gray-500">Not set</span> : limit}
                            </p>
                          </div>
                          <div className="rounded-lg bg-slate-50/90 px-3 py-2 text-center dark:bg-gray-900/50 ring-1 ring-slate-200/60 dark:ring-gray-600/50">
                            <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400 dark:text-gray-500">Used</p>
                            <p className="mt-0.5 font-mono text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                              {usedEmpty ? <span className="font-normal text-gray-400 dark:text-gray-500">—</span> : used}
                            </p>
                          </div>
                        </div>
                        {showBar ? <FeatureLimitBar used={usedNum} limit={limitNum} /> : null}
                      </div>
                    </div>
                  );
                })}
              </div>

              <p className="mt-4 text-center text-[11px] leading-relaxed text-gray-400 dark:text-gray-500">
                “Used” is this month’s tenant total where the unit matches (calls, documents, tokens, imports).
              </p>
            </div>
          )}
        </div>

        {/* ─── Payment Information card ─────────────────────── */}
        {(() => {
          const sd = payment.stripe_details || {};
          const cardBrand = sd.card_brand ? sd.card_brand.charAt(0).toUpperCase() + sd.card_brand.slice(1) : null;
          const expiry = sd.card_exp_month && sd.card_exp_year
            ? `${String(sd.card_exp_month).padStart(2, '0')} / ${String(sd.card_exp_year).slice(-2)}`
            : null;
          const addr = sd.billing_address;
          const addrLine = [addr?.line1, addr?.line2].filter(Boolean).join(', ');
          const addrCityState = [addr?.city, addr?.state].filter(Boolean).join(', ');
          const addrFull = [addrLine, addrCityState, addr?.postal_code, addr?.country].filter(Boolean).join(' · ');
          const lastInvDate = sd.last_invoice_date
            ? new Date(sd.last_invoice_date * 1000).toLocaleDateString(undefined, { dateStyle: 'medium' })
            : null;
          const cvcOk = sd.card_checks?.cvc_check === 'pass';

          const PayRow = ({ icon, label, value, mono = false }: { icon: React.ReactNode; label: string; value: React.ReactNode; mono?: boolean }) => (
            <div className="flex items-start justify-between gap-3 px-5 py-3.5">
              <div className="flex items-center gap-2 text-gray-500 dark:text-gray-400 shrink-0">
                <span className="w-4 h-4">{icon}</span>
                <span className="text-xs font-medium">{label}</span>
              </div>
              <span className={`text-right text-sm text-gray-800 dark:text-gray-100 break-all ${mono ? 'font-mono text-xs' : ''}`}>
                {value ?? <span className="italic text-gray-400 text-xs">—</span>}
              </span>
            </div>
          );

          return (
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-md shadow-slate-200/40 dark:shadow-none overflow-hidden flex flex-col">
              {/* Header */}
              <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-gradient-to-r from-indigo-50/60 to-transparent dark:from-indigo-900/10">
                <div className="flex items-center gap-3">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 ring-1 ring-indigo-200/60 dark:ring-indigo-700/40">
                    <CreditCard className="h-5 w-5" />
                  </div>
                  <div>
                    <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Payment Information</h3>
                    <p className="text-xs text-gray-500 dark:text-gray-400">Card, billing address &amp; invoices</p>
                  </div>
                </div>
              </div>

              {/* Card visual (only when we have card data) */}
              {cardBrand && sd.card_last4 && (
                <div className="mx-5 mt-4 mb-1 rounded-2xl bg-gradient-to-br from-indigo-600 via-violet-600 to-purple-700 p-5 text-white shadow-lg shadow-indigo-300/30 dark:shadow-none relative overflow-hidden">
                  <div className="absolute -top-6 -right-6 h-28 w-28 rounded-full bg-white/10" />
                  <div className="absolute -bottom-8 -left-6 h-24 w-24 rounded-full bg-white/10" />
                  <div className="relative">
                    <div className="flex items-center justify-between mb-4">
                      <span className="text-[11px] uppercase tracking-widest text-white/70 font-semibold">
                        {sd.card_funding === 'debit' ? 'Debit Card' : sd.card_funding === 'prepaid' ? 'Prepaid' : 'Credit Card'}
                      </span>
                      <span className="font-bold text-base tracking-wide">{cardBrand}</span>
                    </div>
                    <p className="font-mono tracking-[0.25em] text-xl mb-4">
                      •••• •••• •••• {sd.card_last4}
                    </p>
                    <div className="flex items-end justify-between">
                      <div>
                        <p className="text-[10px] text-white/60 uppercase tracking-wider mb-0.5">Card Holder</p>
                        <p className="text-sm font-semibold">{sd.billing_name || sd.customer_name || '—'}</p>
                      </div>
                      <div className="text-right">
                        <p className="text-[10px] text-white/60 uppercase tracking-wider mb-0.5">Expires</p>
                        <p className="text-sm font-semibold">{expiry || '—'}</p>
                      </div>
                      {cvcOk && (
                        <div className="flex items-center gap-1 text-xs text-emerald-300">
                          <BadgeCheck className="w-4 h-4" />
                          <span>Verified</span>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* Details rows */}
              <div className="flex-1 divide-y divide-gray-100 dark:divide-gray-700/60 mt-2">
                {/* Cardholder / account name */}
                <PayRow
                  icon={<User className="w-4 h-4" />}
                  label="Name"
                  value={sd.billing_name || sd.customer_name || null}
                />
                {/* Email */}
                <PayRow
                  icon={<Mail className="w-4 h-4" />}
                  label="Email"
                  value={sd.billing_email || sd.customer_email || null}
                />
                {/* Phone */}
                <PayRow
                  icon={<Phone className="w-4 h-4" />}
                  label="Phone"
                  value={sd.billing_phone || null}
                />
                {/* Billing address */}
                <PayRow
                  icon={<MapPin className="w-4 h-4" />}
                  label="Billing address"
                  value={addrFull || null}
                />
                {/* Card details if available */}
                {cardBrand && (
                  <PayRow
                    icon={<CreditCard className="w-4 h-4" />}
                    label="Card"
                    value={
                      <span>
                        {cardBrand} ending <span className="font-mono font-bold">••{sd.card_last4}</span>
                        {sd.card_country && <span className="ml-1 text-gray-400 text-xs">({sd.card_country})</span>}
                      </span>
                    }
                  />
                )}
                {/* Last invoice */}
                {sd.last_invoice_amount != null && (
                  <PayRow
                    icon={<ReceiptText className="w-4 h-4" />}
                    label="Last invoice"
                    value={
                      <span className="flex items-center gap-2">
                        <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          sd.last_invoice_status === 'paid' ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
                          : 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                        }`}>{sd.last_invoice_status || 'unknown'}</span>
                        <span className="font-semibold">{sd.last_invoice_currency ?? 'USD'} {sd.last_invoice_amount?.toFixed(2)}</span>
                        {lastInvDate && <span className="text-xs text-gray-400">{lastInvDate}</span>}
                        {sd.last_invoice_url && (
                          <a href={sd.last_invoice_url} target="_blank" rel="noreferrer"
                            className="ml-1 inline-flex items-center gap-0.5 text-indigo-500 hover:text-indigo-700 text-xs">
                            <ExternalLink className="w-3 h-3" /> View
                          </a>
                        )}
                      </span>
                    }
                  />
                )}
                {/* Stripe customer ID */}
                <PayRow
                  icon={<CreditCard className="w-4 h-4" />}
                  label="Stripe customer"
                  mono
                  value={payment.stripe_customer_id || <span className="italic text-gray-400">Not linked</span>}
                />
                {/* Stripe subscription ID */}
                <PayRow
                  icon={<FileText className="w-4 h-4" />}
                  label="Subscription ID"
                  mono
                  value={payment.stripe_subscription_id || <span className="italic text-gray-400">Not linked</span>}
                />
              </div>

              {/* Footer KPIs */}
              <div className="mt-auto border-t border-gray-100 dark:border-gray-700/80 bg-gradient-to-br from-gray-50/90 to-indigo-50/20 dark:from-gray-900/50 dark:to-indigo-950/10 px-6 py-5">
                <div className="flex items-center justify-between gap-4">
                  <div>
                    <p className="text-xs font-medium text-gray-500 dark:text-gray-400">Total spent (est.)</p>
                    <p className="text-2xl font-bold tabular-nums text-gray-900 dark:text-white">${payment.total_spent_estimate.toLocaleString()}</p>
                  </div>
                  <div className="text-right">
                    <p className="text-xs font-medium text-gray-500 dark:text-gray-400">Months subscribed</p>
                    <p className="text-2xl font-bold tabular-nums text-indigo-600 dark:text-indigo-400">{payment.months_subscribed}</p>
                  </div>
                </div>
              </div>
            </div>
          );
        })()}
      </div>

      {!isOrdersRoute && (
        <>
          {/* Usage Gauges */}
          <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
            <h3 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-1">Current Month Usage</h3>
            <p className="text-xs text-gray-400 mb-4">{current_usage.month}</p>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
              <UsageBar used={current_usage.calls_used} limit={current_usage.calls_limit} label="Calls" color="bg-gradient-to-r from-blue-500 to-indigo-500" />
              <UsageBar used={current_usage.documents_used} limit={current_usage.documents_limit} label="Documents" color="bg-gradient-to-r from-emerald-500 to-teal-500" />
              <div>
                <div className="flex justify-between text-sm mb-1">
                  <span className="font-medium text-gray-700 dark:text-gray-300">AI Tokens</span>
                  <span className="font-mono text-xs text-gray-500">{current_usage.tokens_used.toLocaleString()}</span>
                </div>
                <div className="w-full h-2.5 bg-gray-200 dark:bg-gray-700 rounded-full overflow-hidden">
                  <div className="h-full rounded-full bg-gradient-to-r from-amber-500 to-orange-500" style={{ width: '100%' }} />
                </div>
                <p className="text-[10px] text-gray-400 mt-0.5">No hard limit on tokens</p>
              </div>
            </div>
            <div className="grid grid-cols-3 gap-4 mt-4 pt-4 border-t border-gray-200 dark:border-gray-700">
              <div className="text-center">
                <p className="text-2xl font-bold text-blue-600">{current_usage.calls_remaining.toLocaleString()}</p>
                <p className="text-xs text-gray-400">Calls Remaining</p>
              </div>
              <div className="text-center">
                <p className="text-2xl font-bold text-emerald-600">{current_usage.documents_remaining.toLocaleString()}</p>
                <p className="text-xs text-gray-400">Docs Remaining</p>
              </div>
              <div className="text-center">
                <p className="text-2xl font-bold text-amber-600">{current_usage.tokens_used.toLocaleString()}</p>
                <p className="text-xs text-gray-400">Tokens Used</p>
              </div>
            </div>
          </div>

          {/* Stats Row */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatCard label="Total Calls" value={lifetime_stats.total_calls} icon={Phone} color="from-blue-500 to-indigo-500" />
            <StatCard label="Completed" value={lifetime_stats.completed_calls} icon={CheckCircle} color="from-emerald-500 to-teal-500" />
            <StatCard label="Inbound" value={lifetime_stats.inbound_calls} icon={PhoneIncoming} color="from-violet-500 to-purple-500" />
            <StatCard label="Users" value={lifetime_stats.user_count} icon={Users} color="from-amber-500 to-orange-500" />
          </div>

          {/* Usage History Chart */}
          {usage_history.length > 0 && (
            <ChartCard title="Monthly Usage History" subtitle="Last 12 months">
              <ResponsiveContainer width="100%" height={280}>
                <BarChart data={[...usage_history].reverse()}>
                  <CartesianGrid strokeDasharray="3 3" className="opacity-30" />
                  <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                  <YAxis tick={{ fontSize: 11 }} />
                  <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} />
                  <Legend />
                  <Bar dataKey="calls" fill="#3b82f6" name="Calls" radius={[4, 4, 0, 0]} />
                  <Bar dataKey="documents" fill="#10b981" name="Documents" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </ChartCard>
          )}
        </>
      )}
    </div>
  );
}
