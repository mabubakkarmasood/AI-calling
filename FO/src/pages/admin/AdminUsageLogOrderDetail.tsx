import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ClipboardList } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';
import type { BuilderLineSnap, CurrentUsageRow } from './adminPlanUsageHelpers';
import {
  mergeBuilderLinesForDisplay,
  ratesFromModuleCatalogSnapshot,
  buildUsageLogPurchaseSummaryStrip,
  type FeatureModuleCatalogSnapshot,
  type FeatureModuleRateSnap,
} from './adminPlanUsageHelpers';
import { UsageLogFeatureSpreadsheet } from './UsageLogFeatureSpreadsheet';
import { UsageLogAddonSection, type AddonUsagePanel } from './UsageLogAddonSection';

interface PlanPayload {
  slug: string;
  name: string;
  features: string[];
  max_calls_per_month?: number;
  max_documents?: number;
  feature_limits?: Record<string, { value: number; unit: string }>;
  builder_line_items?: BuilderLineSnap[];
}

interface OrderDetailResponse {
  tenant: { id: string; name: string; is_active: boolean; created_at?: string | null };
  client: { first_name: string; last_name: string; email?: string | null };
  order: {
    order_id: string;
    plan_id?: string | null;
    package_name?: string;
    usage_log_order_id?: string;
    stripe_invoice_id?: string | null;
    source?: string;
    occurred_at?: string | null;
    amount_usd?: number | null;
    package_status?: 'active' | 'suspended' | string;
    ended_at?: string | null;
    entitlement_id?: string | null;
  };
  pricing_at_purchase: {
    list_price_monthly?: number | null;
    effective_price_monthly?: number | null;
    billing_period_months?: number | null;
    currency?: string;
  };
  feature_rates_at_purchase: Record<string, FeatureModuleRateSnap>;
  feature_module_catalog_snapshot?: FeatureModuleCatalogSnapshot | null;
  feature_module_rates_frozen_meta?: {
    source?: string;
    usage_log_order_id?: string | null;
    frozen_at?: string | null;
    stripe_invoice_id?: string | null;
    has_full_catalog_snapshot?: boolean;
  } | null;
  plan: PlanPayload;
  purchased: {
    snapshot?: Record<string, unknown> | null;
    builder_line_items?: BuilderLineSnap[];
    feature_limits?: Record<string, { value: number; unit: string }>;
  };
  current_usage: CurrentUsageRow;
  package_pool_estimate?: {
    pool_cents: number;
    by_feature: Record<string, { used_cents: number | null; remaining_cents: number | null }>;
  } | null;
  monthly_slices?: MonthlySlice[];
  term_commitments?: TermCommitment[];
  limits_are_monthly?: boolean;
  addon_usage?: AddonUsagePanel | null;
}

interface MonthlySlice {
  month_index: number;
  month_label: string;
  period_month_of: number;
  started_at: string;
  ended_at: string | null;
  window_ends_at: string;
  allowances: Record<string, number>;
  used: Record<string, number>;
  expired: Record<string, number>;
  remaining?: Record<string, number>;
  status: 'open' | 'closed' | string;
}

interface TermCommitment {
  feature_key: string;
  monthly_allowance: number;
  billing_period_months: number;
  term_total_commitment: number;
  enforced_per_month: number;
}

export default function AdminUsageLogOrderDetail() {
  const { orderId } = useParams<{ orderId: string }>();
  const [data, setData] = useState<OrderDetailResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchDetail = useCallback((signal?: AbortSignal) => {
    if (!orderId) return;
    setLoadError(null);
    setLoading(true);
    adminApi
      .getUsageLogOrderDetail(orderId)
      .then((res) => {
        if (!signal?.aborted) setData(res.data as OrderDetailResponse);
      })
      .catch((err: { response?: { data?: { detail?: string } } }) => {
        if (signal?.aborted) return;
        const msg =
          typeof err?.response?.data?.detail === 'string' ? err.response.data.detail : 'Failed to load order detail';
        setLoadError(msg);
        toast.error(msg);
      })
      .finally(() => {
        if (!signal?.aborted) setLoading(false);
      });
  }, [orderId]);

  useEffect(() => {
    const ac = new AbortController();
    void fetchDetail(ac.signal);
    return () => ac.abort();
  }, [fetchDetail]);

  const purchasedLinesMerged = useMemo(() => {
    if (!data) return [];
    const purchasedLines = Array.isArray(data.purchased?.builder_line_items) ? data.purchased!.builder_line_items! : [];
    return mergeBuilderLinesForDisplay(purchasedLines, data.plan.builder_line_items || []);
  }, [data]);

  const featureLimits = useMemo(() => {
    if (!data) return {};
    const purchased = data.purchased;
    const plan = data.plan;
    const featureLimitsSnap =
      purchased?.feature_limits && typeof purchased.feature_limits === 'object' ? purchased.feature_limits : {};
    const planLimits = plan.feature_limits && typeof plan.feature_limits === 'object' ? plan.feature_limits : {};
    return { ...planLimits, ...featureLimitsSnap };
  }, [data]);

  const rateEntries = useMemo(() => {
    if (!data?.feature_rates_at_purchase) return [];
    return Object.entries(data.feature_rates_at_purchase).sort(([a], [b]) => a.localeCompare(b));
  }, [data]);

  const catalogFullEntries = useMemo(() => {
    const feats = data?.feature_module_catalog_snapshot?.features;
    if (!feats || typeof feats !== 'object') return [];
    return Object.entries(feats).sort(([a], [b]) => a.localeCompare(b));
  }, [data]);

  const ratesByFeatureForSpreadsheet = useMemo(() => {
    if (!data) return {} as Record<string, FeatureModuleRateSnap>;
    const fromFull = ratesFromModuleCatalogSnapshot(data.feature_module_catalog_snapshot);
    if (fromFull) return fromFull;
    return data.feature_rates_at_purchase || {};
  }, [data]);

  const purchaseSummary = useMemo(() => {
    if (!data) return null;
    const snap = data.purchased?.snapshot;
    return buildUsageLogPurchaseSummaryStrip(
      snap && typeof snap === 'object' ? (snap as Record<string, unknown>) : null,
      {
        list_price_monthly: data.pricing_at_purchase?.list_price_monthly,
        effective_price_monthly: data.pricing_at_purchase?.effective_price_monthly,
        billing_period_months: data.pricing_at_purchase?.billing_period_months,
        currency: data.pricing_at_purchase?.currency,
      },
      data.order.amount_usd ?? null,
      data.pricing_at_purchase?.currency || 'USD',
    );
  }, [data]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }

  if (!data || !orderId) {
    return (
      <div className="text-center py-12 space-y-2">
        <p className="text-gray-700 dark:text-gray-300 font-medium">{loadError || 'Not found'}</p>
        <Link to="/admin/usage-log" className="text-sm text-amber-600 hover:underline">
          Back to usage log
        </Link>
      </div>
    );
  }

  const { tenant, client, order, plan, current_usage, pricing_at_purchase } = data;
  const planCap = {
    max_calls_per_month: plan.max_calls_per_month ?? 0,
    max_documents: plan.max_documents ?? 0,
  };
  const clientLabel = [client.first_name, client.last_name].filter(Boolean).join(' ').trim() || tenant.name;
  const occurred = order.occurred_at ? new Date(order.occurred_at).toLocaleString() : '—';

  return (
    <div className="space-y-6 max-w-7xl">
      <div className="flex flex-wrap items-start gap-4 justify-between">
        <div>
          <Link
            to="/admin/usage-log"
            className="inline-flex items-center gap-1.5 text-sm text-amber-600 hover:text-amber-700 mb-2"
          >
            <ArrowLeft className="w-4 h-4" />
            Usage log
          </Link>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <ClipboardList className="w-7 h-7" />
            {clientLabel}
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Order <span className="font-mono text-xs">{order.order_id}</span>
            {order.stripe_invoice_id ? (
              <>
                {' · '}
                <span className="font-mono text-xs">{order.stripe_invoice_id}</span>
              </>
            ) : null}
          </p>
          <p className="text-xs text-gray-400 mt-1">
            Recorded {occurred}
            {order.source ? ` · source: ${order.source}` : ''}
          </p>
          {order.package_status === 'suspended' ? (
            <p className="mt-2 text-sm text-amber-800 dark:text-amber-200 bg-amber-50 dark:bg-amber-900/30 border border-amber-200 dark:border-amber-800 rounded-lg px-3 py-2 max-w-xl">
              This package is <strong>suspended</strong>. Usage shown is frozen for this purchase only and does not include activity from a newer package.
              {order.ended_at ? ` Ended ${new Date(order.ended_at).toLocaleString()}.` : null}
            </p>
          ) : order.package_status === 'active' ? (
            <p className="mt-2 text-sm text-emerald-800 dark:text-emerald-200 bg-emerald-50 dark:bg-emerald-900/30 border border-emerald-200 dark:border-emerald-800 rounded-lg px-3 py-2 max-w-xl">
              <strong>Active</strong> package — usage below reflects the current entitlement for this order.
            </p>
          ) : null}
        </div>
      </div>

      <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md p-6 space-y-4">
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider">Package at purchase (frozen)</h2>
        <p className="text-lg font-semibold text-gray-900 dark:text-white">{order.package_name || plan.name}</p>
        <p className="text-xs text-gray-500 dark:text-gray-400 font-mono">{plan.slug}</p>
        {order.plan_id ? <p className="text-[11px] text-gray-400 font-mono">Package id {order.plan_id}</p> : null}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 border-t border-gray-100 dark:border-gray-700/80">
          <div>
            <p className="text-[10px] font-semibold uppercase text-gray-400">Invoice amount</p>
            <p className="text-lg font-mono font-semibold text-gray-900 dark:text-white">
              {order.amount_usd != null && order.amount_usd !== undefined
                ? `${pricing_at_purchase.currency || 'USD'} ${Number(order.amount_usd).toFixed(2)}`
                : '—'}
            </p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-gray-400">List $/mo (snapshot)</p>
            <p className="text-lg font-mono font-semibold text-gray-900 dark:text-white">
              {pricing_at_purchase.list_price_monthly != null ? `$${Number(pricing_at_purchase.list_price_monthly).toFixed(2)}` : '—'}
            </p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-gray-400">Effective $/mo (snapshot)</p>
            <p className="text-lg font-mono font-semibold text-gray-900 dark:text-white">
              {pricing_at_purchase.effective_price_monthly != null
                ? `$${Number(pricing_at_purchase.effective_price_monthly).toFixed(2)}`
                : '—'}
            </p>
          </div>
        </div>
        {pricing_at_purchase.billing_period_months != null ? (
          <p className="text-xs text-gray-500">
            Billing period: every {pricing_at_purchase.billing_period_months} month(s)
            {data.limits_are_monthly ? ' · limits enforced per 30-day month (unused expires each month)' : null}
          </p>
        ) : null}
        {Array.isArray(data.term_commitments) && data.term_commitments.length > 0 ? (
          <div className="pt-2 border-t border-gray-100 dark:border-gray-700/80">
            <p className="text-[10px] font-semibold uppercase text-gray-400 mb-2">Term commitment (display)</p>
            <ul className="text-xs text-gray-600 dark:text-gray-300 space-y-1">
              {data.term_commitments.map((tc) => (
                <li key={tc.feature_key} className="font-mono">
                  {tc.feature_key}: {tc.monthly_allowance}/mo × {tc.billing_period_months} = {tc.term_total_commitment} over term
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </div>

      {Array.isArray(data.monthly_slices) && data.monthly_slices.length > 0 ? (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-5 py-4 bg-slate-50/80 dark:bg-gray-900/40">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Monthly usage buckets</h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              Per-month allowance, used, and expired (unused does not roll to the next month).
            </p>
          </div>
          <div className="divide-y divide-gray-100 dark:divide-gray-700/80">
            {data.monthly_slices.map((slice) => {
              const keys = new Set([
                ...Object.keys(slice.allowances || {}),
                ...Object.keys(slice.used || {}),
                ...Object.keys(slice.expired || {}),
                ...Object.keys(slice.remaining || {}),
              ]);
              return (
                <div key={slice.month_index} className="px-5 py-4">
                  <div className="flex flex-wrap items-center gap-2 mb-2">
                    <span className="text-sm font-semibold text-gray-900 dark:text-white">{slice.month_label}</span>
                    <span
                      className={`text-[10px] uppercase font-semibold px-2 py-0.5 rounded ${
                        slice.status === 'open'
                          ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200'
                          : 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300'
                      }`}
                    >
                      {slice.status}
                    </span>
                    {slice.window_ends_at ? (
                      <span className="text-[10px] text-gray-400">
                        window ends {new Date(slice.window_ends_at).toLocaleString()}
                      </span>
                    ) : null}
                  </div>
                  {keys.size === 0 ? (
                    <p className="text-xs text-gray-400">No metered features with limits.</p>
                  ) : (
                    <table className="w-full text-xs border-collapse">
                      <thead>
                        <tr className="text-left text-[10px] uppercase text-gray-400">
                          <th className="pr-3 py-1">Feature</th>
                          <th className="pr-3 py-1 text-right">Allowance</th>
                          <th className="pr-3 py-1 text-right">Used</th>
                          <th className="py-1 text-right">{slice.status === 'open' ? 'Remaining' : 'Expired'}</th>
                        </tr>
                      </thead>
                      <tbody>
                        {[...keys].sort().map((fk) => {
                          const allowance = slice.allowances?.[fk] ?? 0;
                          const used = slice.used?.[fk] ?? 0;
                          const tail =
                            slice.status === 'open'
                              ? slice.remaining?.[fk] ?? Math.max(0, allowance - used)
                              : slice.expired?.[fk] ?? 0;
                          return (
                            <tr key={fk} className="border-t border-gray-100 dark:border-gray-700/60">
                              <td className="py-1.5 font-mono text-[11px]">{fk}</td>
                              <td className="py-1.5 text-right tabular-nums">{allowance}</td>
                              <td className="py-1.5 text-right tabular-nums">{used}</td>
                              <td className="py-1.5 text-right tabular-nums text-amber-700 dark:text-amber-300">{tail}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      ) : null}

      {catalogFullEntries.length > 0 && (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden ring-1 ring-black/[0.03] dark:ring-white/[0.04]">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-5 py-4 bg-slate-50/80 dark:bg-gray-900/40">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Full module snapshot at purchase</h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">
              All saved <span className="font-mono text-[10px]">feature_module_properties</span> fields — not
              today&apos;s admin catalog.
            </p>
          </div>
          <div className="overflow-x-auto max-h-[28rem]">
            <table className="w-full min-w-[720px] border-collapse text-sm">
              <thead>
                <tr className="bg-slate-100 dark:bg-slate-900/90">
                  {['Key', 'Category', 'Label', 'Unit', 'Base $', 'Meter $', 'Data limit', 'Limit unit', 'Sort', 'Active'].map(
                    (h) => (
                      <th
                        key={h}
                        className="px-2 py-2 text-left text-[10px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600"
                      >
                        {h}
                      </th>
                    ),
                  )}
                </tr>
              </thead>
              <tbody>
                {catalogFullEntries.map(([key, raw], i) => {
                  const v = raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : {};
                  const lim = v.data_limit_default;
                  const limStr = lim != null && lim !== '' ? String(lim) : '—';
                  const active = v.is_active === true ? 'yes' : v.is_active === false ? 'no' : '—';
                  const stripe = i % 2 === 0 ? 'bg-white dark:bg-gray-800/30' : 'bg-slate-50/70 dark:bg-gray-800/50';
                  return (
                    <tr key={key} className={`${stripe} hover:bg-amber-50/30 dark:hover:bg-amber-950/15`}>
                      <td className="px-2 py-1.5 font-mono text-[11px] border border-gray-200/80 dark:border-gray-600 break-all">
                        {key}
                      </td>
                      <td className="px-2 py-1.5 text-[11px] border border-gray-200/80 dark:border-gray-600 break-words">
                        {String(v.category ?? '—')}
                      </td>
                      <td className="px-2 py-1.5 text-[11px] border border-gray-200/80 dark:border-gray-600 break-words">
                        {String(v.label ?? '—')}
                      </td>
                      <td className="px-2 py-1.5 text-[11px] border border-gray-200/80 dark:border-gray-600">
                        {String(v.price_unit ?? '—')}
                      </td>
                      <td className="px-2 py-1.5 text-right font-mono tabular-nums text-[11px] border border-gray-200/80 dark:border-gray-600">
                        {Number(v.base_price_usd ?? 0).toFixed(2)}
                      </td>
                      <td className="px-2 py-1.5 text-right font-mono tabular-nums text-[11px] border border-gray-200/80 dark:border-gray-600">
                        {Number(v.individual_price_usd ?? 0).toFixed(4)}
                      </td>
                      <td className="px-2 py-1.5 text-right font-mono text-[11px] border border-gray-200/80 dark:border-gray-600">
                        {limStr}
                      </td>
                      <td className="px-2 py-1.5 text-[11px] border border-gray-200/80 dark:border-gray-600">
                        {v.data_limit_unit != null && String(v.data_limit_unit).trim() !== ''
                          ? String(v.data_limit_unit)
                          : '—'}
                      </td>
                      <td className="px-2 py-1.5 text-right font-mono text-[11px] border border-gray-200/80 dark:border-gray-600">
                        {v.sort_order != null ? String(v.sort_order) : '—'}
                      </td>
                      <td className="px-2 py-1.5 text-[11px] border border-gray-200/80 dark:border-gray-600">{active}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {rateEntries.length > 0 && (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden ring-1 ring-black/[0.03] dark:ring-white/[0.04]">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-5 py-4 bg-slate-50/80 dark:bg-gray-900/40">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Feature module rates at purchase</h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">Frozen catalog copy — not today&apos;s admin rates.</p>
          </div>
          <div className="overflow-x-auto max-h-80">
            <table className="w-full min-w-[520px] border-collapse text-sm">
              <thead>
                <tr className="bg-slate-100 dark:bg-slate-900/90">
                  <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                    Key
                  </th>
                  <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                    Unit
                  </th>
                  <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                    Base $
                  </th>
                  <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600">
                    Meter $
                  </th>
                </tr>
              </thead>
              <tbody>
                {rateEntries.map(([key, v], i) => (
                  <tr
                    key={key}
                    className={
                      i % 2 === 0
                        ? 'bg-white dark:bg-gray-800/30 hover:bg-amber-50/30 dark:hover:bg-amber-950/15'
                        : 'bg-slate-50/70 dark:bg-gray-800/50 hover:bg-amber-50/30 dark:hover:bg-amber-950/15'
                    }
                  >
                    <td className="px-3 py-2 font-mono text-xs text-gray-700 dark:text-gray-200 border border-gray-200/80 dark:border-gray-600">
                      {key}
                    </td>
                    <td className="px-3 py-2 text-gray-700 dark:text-gray-200 border border-gray-200/80 dark:border-gray-600">
                      {v.price_unit || '—'}
                    </td>
                    <td className="px-3 py-2 text-right font-mono tabular-nums border border-gray-200/80 dark:border-gray-600">
                      {Number(v.base_price_usd ?? 0).toFixed(2)}
                    </td>
                    <td className="px-3 py-2 text-right font-mono tabular-nums border border-gray-200/80 dark:border-gray-600">
                      {Number(v.individual_price_usd ?? 0).toFixed(4)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <UsageLogAddonSection addonUsage={data.addon_usage} />

      {plan.features.length > 0 && (
        <UsageLogFeatureSpreadsheet
          features={plan.features}
          featureLimits={featureLimits}
          purchasedLinesMerged={purchasedLinesMerged}
          current_usage={current_usage}
          planCap={planCap}
          ratesByFeature={ratesByFeatureForSpreadsheet}
          billingMonth={current_usage.month}
          invoiceAmountUsd={order.amount_usd ?? undefined}
          invoiceCurrency={pricing_at_purchase.currency || 'USD'}
          purchaseSummary={purchaseSummary}
          packagePoolFromApi={data.package_pool_estimate ?? null}
        />
      )}
    </div>
  );
}
