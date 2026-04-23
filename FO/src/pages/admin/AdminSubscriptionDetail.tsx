import { useEffect, useMemo, useState, type ReactNode } from 'react';
import { useParams, Link, useLocation } from 'react-router-dom';
import {
  ArrowLeft, CreditCard, Phone,
  PhoneIncoming, CheckCircle, Package,
  MapPin, User, Mail, BadgeCheck, ReceiptText, ExternalLink, Users,
  Calculator, Tag, ScrollText, Eye, X, Wallet, Building2,
} from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts';
import { adminApi } from '../../services/api';
import StatCard from '../../components/admin/StatCard';
import StatusBadge from '../../components/admin/StatusBadge';
import ChartCard from '../../components/admin/ChartCard';
import toast from 'react-hot-toast';
import type { BuilderLineSnap, CurrentUsageRow } from './adminPlanUsageHelpers';
import {
  catalogLabel,
  mergeBuilderLinesForDisplay,
  limitUsedMetrics,
  FeatureLimitBar,
} from './adminPlanUsageHelpers';
import {
  CATEGORY_ICONS,
  FEATURES_CATALOG,
  FEATURE_CATEGORY_ORDER,
  sortFeatureCategories,
} from './AdminPackages';
import { getCountryDisplayName } from '../../utils/countryOptions';

interface SubDetail {
  tenant: { id: string; name: string; domain: string | null; is_active: boolean; created_at: string | null };
  order?: { order_id: string; plan_id: string | null; package_name: string };
  client?: {
    first_name: string;
    last_name: string;
    email: string | null;
    contact_phone?: string | null;
    billing_address_line1?: string | null;
    billing_address_city?: string | null;
    billing_address_state?: string | null;
    billing_address_postal_code?: string | null;
    billing_address_country?: string | null;
  };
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
    invoice_history?: {
      id: string | null;
      number: string | null;
      amount_paid: number;
      currency: string;
      status: string | null;
      created: number | null;
      hosted_invoice_url: string | null;
      discount_total?: number | null;
    }[];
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
  current_usage: CurrentUsageRow;
  lifetime_stats: { total_calls: number; completed_calls: number; inbound_calls: number; user_count: number };
  usage_history: { month: string; calls: number; documents: number; tokens: number }[];
  totals?: {
    list_price_monthly: number;
    effective_price_monthly: number;
    billing_period_months: number;
    cycle_list_total: number;
    cycle_effective_total: number;
    cycle_discount_total: number;
    currency: string;
    /** Package promotion display name from snapshot (admin totals breakdown). */
    promotion_name?: string | null;
    /** Discount attributed to package promotion for this billing cycle (USD). */
    promotion_discount_cycle?: number | null;
    /** Coupon / entered code label (admin coupon code or checkout promo string). */
    coupon_label?: string | null;
    coupon_discount_cycle?: number | null;
    /** When snapshot metadata cannot explain full discount (legacy / drift). */
    other_discount_cycle?: number | null;
  };
  purchase_discounts?: {
    billing_mode_label: string | null;
    checkout_promo_code_entered?: string | null;
    checkout_coupon_code?: string | null;
    checkout_coupon_id?: string | null;
    /** Admin coupon human name (promo_codes.name) when id resolves. */
    checkout_coupon_display_name?: string | null;
    checkout_coupon_discount_type?: string | null;
    checkout_coupon_discount_value?: number | null;
    checkout_package_promotion_name?: string | null;
    checkout_package_promotion_id?: string | null;
    snapshot_captured_at?: string | null;
    /** When snapshot has no frozen promo name: active package promotions from DB (catalog). */
    catalog_promotion_names_hint?: string[];
    snapshot_list_price_monthly?: number | null;
    snapshot_effective_price_monthly?: number | null;
    snapshot_billing_period_months?: number | null;
    /** plan_name on snapshot at purchase */
    snapshot_plan_name?: string | null;
    discount_attribution_note?: string | null;
    /** When snapshot lacked promotion id but server inferred it from prices + coupon rule. */
    package_promotion_inferred?: { id: string | null; name: string | null } | null;
    frozen_package_promotion?: {
      id: string;
      name: string;
      discount_mode: string | null;
      discount_percent_monthly?: number | null;
      discount_percent_annually?: number | null;
      discount_amount_monthly?: number | null;
      discount_amount_annually?: number | null;
      promo_price_monthly?: number | null;
      promo_price_annually?: number | null;
      period_discounts?: Record<string, unknown> | null;
    } | null;
    catalog_promotions_detail?: Array<{
      id: string;
      name: string;
      discount_mode: string | null;
      discount_percent_monthly?: number | null;
      discount_percent_annually?: number | null;
      discount_amount_monthly?: number | null;
      discount_amount_annually?: number | null;
      promo_price_monthly?: number | null;
      promo_price_annually?: number | null;
      period_discounts?: Record<string, unknown> | null;
      is_catalog_reference?: boolean;
    }>;
  };
  order_logs?: {
    payment_activity_logs?: {
      id: string;
      log_kind: string;
      stripe_event_id: string | null;
      stripe_event_type: string | null;
      summary: string | null;
      /** Plain-language heading for non-technical readers */
      audience_title?: string | null;
      audience_description?: string | null;
      request_body: unknown;
      response_body: unknown;
      http_path: string | null;
      http_status: number | null;
      error_message: string | null;
      created_at: string | null;
    }[];
    /** Stripe gateway log — same column shape as SQL view `order_logs`. */
    gateway_order_logs?: {
      log_id: string;
      order_id: string;
      customer_id: string;
      category: string;
      scope: string;
      method: string;
      url: string;
      headers: string;
      request_data: string;
      response_data: string;
      date_added: string | null;
      date_modified: string | null;
    }[];
    gateway_table_legend?: {
      column_names_match: string;
      columns: { name: string; description: string }[];
      stripe_checkout_phases?: { title: string; stripe: string; logged_as: string }[];
    };
    stripe_payment_events: SubDetail['payment']['invoice_history'];
    audit_log: {
      id: string;
      admin_email: string | null;
      action: string;
      target_type: string | null;
      target_id: string | null;
      details: unknown;
      created_at: string | null;
    }[];
    errors: {
      calls: { category: string; title: string; message: string; created_at: string | null }[];
      documents: { category: string; title: string; message: string; created_at: string | null }[];
      integrations: { category: string; title: string; message: string; created_at: string | null }[];
    };
    note?: string;
  };
  /** Stripe subscription period + active coupon (when linked). */
  stripe_subscription?: {
    status: string | null;
    current_period_start: number | null;
    current_period_end: number | null;
    cancel_at_period_end: boolean;
    discount_coupon: {
      id?: string | null;
      name?: string | null;
      percent_off?: number | null;
      amount_off?: number | null;
      currency?: string;
    } | null;
  } | null;
}

type MainTab = 'order' | 'package' | 'client' | 'payment' | 'discount' | 'totals' | 'logs';

type PackagePromotionRuleRow = {
  discount_mode: string | null;
  discount_percent_monthly?: number | null;
  discount_percent_annually?: number | null;
  discount_amount_monthly?: number | null;
  discount_amount_annually?: number | null;
  promo_price_monthly?: number | null;
  promo_price_annually?: number | null;
  period_discounts?: Record<string, unknown> | null;
};

function sortedPeriodDiscountKeys(pd: Record<string, unknown>): string[] {
  return Object.keys(pd).sort((a, b) => {
    const na = Number(a);
    const nb = Number(b);
    const fa = Number.isFinite(na);
    const fb = Number.isFinite(nb);
    if (fa && fb) return na - nb;
    if (fa) return -1;
    if (fb) return 1;
    return a.localeCompare(b);
  });
}

function describePeriodDiscountValue(raw: unknown): string {
  if (raw !== null && typeof raw === 'object' && !Array.isArray(raw)) {
    const o = raw as { mode?: string; value?: number };
    const mode = (o.mode || '').toLowerCase();
    const v = o.value;
    if (mode === 'percent' && typeof v === 'number') return `${v}% off list price`;
    if (mode === 'amount' && typeof v === 'number') return `$${v.toFixed(2)} off (fixed amount)`;
  }
  if (typeof raw === 'string') return raw;
  return JSON.stringify(raw);
}

/** One-line summary for tooltips / compact joins (e.g. Discounts tab). */
function formatPeriodDiscountsInline(pd: Record<string, unknown> | null | undefined): string | null {
  if (!pd || typeof pd !== 'object' || Object.keys(pd).length === 0) return null;
  const bits = sortedPeriodDiscountKeys(pd).map((k) => {
    const months = Number(k);
    const label = Number.isFinite(months) ? `${months} mo` : k;
    return `${label}: ${describePeriodDiscountValue(pd[k])}`;
  });
  return bits.join(' · ');
}

function appendStandardPackagePromotionParts(parts: string[], row: PackagePromotionRuleRow): void {
  const mode = (row.discount_mode || '').toLowerCase();
  if (mode === 'percent') parts.push('Discount type: % off list');
  if (mode === 'amount') parts.push('Discount type: fixed $ off list');
  if (!mode && (row.discount_percent_monthly != null || row.discount_percent_annually != null)) {
    parts.push('Discount type: % off (legacy)');
  }
  if (row.discount_percent_monthly != null) parts.push(`${row.discount_percent_monthly}% off monthly list`);
  if (row.discount_percent_annually != null) parts.push(`${row.discount_percent_annually}% off annual list`);
  if (row.discount_amount_monthly != null) parts.push(`$${row.discount_amount_monthly.toFixed(2)} off monthly list`);
  if (row.discount_amount_annually != null) parts.push(`$${row.discount_amount_annually.toFixed(2)} off annual list`);
  if (row.promo_price_monthly != null) parts.push(`Sale ~$${row.promo_price_monthly.toFixed(2)}/mo`);
  if (row.promo_price_annually != null) parts.push(`Sale ~$${row.promo_price_annually.toFixed(2)}/yr`);
}

function formatPackagePromotionRules(row: PackagePromotionRuleRow): string {
  const parts: string[] = [];
  appendStandardPackagePromotionParts(parts, row);
  const inlinePd = formatPeriodDiscountsInline(row.period_discounts ?? undefined);
  if (inlinePd) parts.push(`Per billing length: ${inlinePd}`);
  return parts.length ? parts.join(' · ') : 'Open Admin → Promotions for full rules.';
}

function PeriodDiscountsBreakdown({
  pd,
  highlightBpm,
}: {
  pd: Record<string, unknown> | null | undefined;
  highlightBpm?: number;
}) {
  if (!pd || typeof pd !== 'object' || Object.keys(pd).length === 0) return null;
  const keys = sortedPeriodDiscountKeys(pd);
  return (
    <ul className="mt-2 space-y-1.5 border-t border-gray-200/80 dark:border-gray-600/60 pt-2">
      {keys.map((k) => {
        const months = Number(k);
        const isMatch = typeof highlightBpm === 'number' && Number.isFinite(months) && months === highlightBpm;
        const periodLabel = Number.isFinite(months)
          ? `${months} month${months === 1 ? '' : 's'} per invoice`
          : `Period “${k}”`;
        return (
          <li
            key={k}
            className={`rounded-md px-2 py-1.5 text-[11px] leading-snug ${
              isMatch
                ? 'bg-violet-100/90 dark:bg-violet-900/50 ring-1 ring-violet-400/80 dark:ring-violet-500/50'
                : 'bg-gray-50/80 dark:bg-gray-800/40'
            }`}
          >
            {isMatch ? (
              <span className="block text-[10px] font-semibold uppercase tracking-wide text-violet-800 dark:text-violet-200 mb-0.5">
                Matches this subscription
              </span>
            ) : null}
            <span className="font-medium text-gray-900 dark:text-gray-100">{periodLabel}</span>
            <span className="text-gray-600 dark:text-gray-400"> — </span>
            <span className="text-gray-800 dark:text-gray-200">{describePeriodDiscountValue(pd[k])}</span>
          </li>
        );
      })}
    </ul>
  );
}

function PackagePromotionCatalogBlock({
  row,
  highlightBillingMonths,
}: {
  row: PackagePromotionRuleRow;
  highlightBillingMonths?: number;
}) {
  const parts: string[] = [];
  appendStandardPackagePromotionParts(parts, row);
  const baseText = parts.join(' · ');
  const hasPd = row.period_discounts && typeof row.period_discounts === 'object' && Object.keys(row.period_discounts).length > 0;
  if (!baseText && !hasPd) {
    return (
      <p className="mt-1 text-[11px] text-gray-600 dark:text-gray-400 leading-relaxed">
        Open Admin → Promotions for full rules.
      </p>
    );
  }
  return (
    <>
      {baseText ? (
        <p className="mt-1 text-[11px] text-gray-600 dark:text-gray-400 leading-relaxed">{baseText}</p>
      ) : null}
      <PeriodDiscountsBreakdown pd={row.period_discounts} highlightBpm={highlightBillingMonths} />
    </>
  );
}

function categoryForFeatureKey(key: string): string {
  return FEATURES_CATALOG.find((f) => f.key === key)?.category ?? 'Other';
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

function formatBillingMode(method: string | undefined): string {
  const m = (method || '').toLowerCase().trim();
  if (m === 'stripe') return 'Stripe';
  if (m === 'none' || !m) return '—';
  return m.charAt(0).toUpperCase() + m.slice(1);
}

/** Admin coupon rule text (percent or fixed) from promo_codes. */
function formatAdminCouponCatalogRule(type?: string | null, value?: number | null): string | null {
  if (value == null || !Number.isFinite(Number(value))) return null;
  const t = (type || 'percent').toLowerCase();
  if (t === 'percent' || t === 'percentage' || t === 'pct') {
    return `${value}% off order total (after package promotion)`;
  }
  return `$${Number(value).toFixed(2)} off (fixed — admin coupon)`;
}

type PurchaseDiscountsNonNull = NonNullable<SubDetail['purchase_discounts']>;

/** Subtitle under coupon line on Totals tab (matches invoice-style copy). */
function couponTotalsSubtitle(
  pd: PurchaseDiscountsNonNull | undefined,
  subtotalAfterPackagePromo: number,
): string | null {
  if (!pd) return null;
  const t = (pd.checkout_coupon_discount_type || 'percent').toLowerCase();
  const v = pd.checkout_coupon_discount_value;
  if (v == null || !Number.isFinite(Number(v))) return null;
  if (t === 'percent' || t === 'percentage' || t === 'pct') {
    return `${v}% off the billed total after package promotions (subtotal $${subtotalAfterPackagePromo.toFixed(2)})`;
  }
  return `$${Number(v).toFixed(2)} off order total (admin coupon)`;
}

/** Minimal order discounts: package promotion name + id from purchase snapshot; coupon only when verified admin coupon id exists. */
function SimpleOrderDiscountsSummary({
  pd,
  totals,
}: {
  pd: PurchaseDiscountsNonNull;
  totals?: SubDetail['totals'];
}) {
  const frozen = pd.frozen_package_promotion;
  const snapPromoId = (pd.checkout_package_promotion_id || '').trim();
  const frozenId = (frozen?.id || '').trim();
  /** Prefer id from purchase snapshot; else frozen row id (same promotion when API linked it). */
  const promoId = snapPromoId || frozenId;
  /** When snapshot id matches frozen row, prefer live row name; else snapshot name, server totals label, then row name. */
  const idsAlign = Boolean(snapPromoId && frozenId && snapPromoId === frozenId);
  const nameFromRow = (frozen?.name || '').trim();
  const nameAtPurchase = (pd.checkout_package_promotion_name || '').trim();
  const nameFromTotals = (totals?.promotion_name || '').trim();
  const promoName = (
    idsAlign && nameFromRow
      ? nameFromRow
      : (nameAtPurchase || nameFromTotals || nameFromRow || '')
  ).trim();
  const promoFromTotals =
    totals && typeof totals.promotion_discount_cycle === 'number' && totals.promotion_discount_cycle > 0.005;
  const hasPackagePromo = Boolean(promoName || promoId || promoFromTotals);
  const verifiedCoupon = Boolean((pd.checkout_coupon_id || '').trim());
  const couponOff =
    totals && typeof totals.coupon_discount_cycle === 'number' && totals.coupon_discount_cycle > 0.005
      ? totals.coupon_discount_cycle
      : null;
  const rule = formatAdminCouponCatalogRule(
    pd.checkout_coupon_discount_type,
    pd.checkout_coupon_discount_value ?? null,
  );

  return (
    <div className="p-6 border-b border-gray-100 dark:border-gray-800">
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        <div className="rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/40 p-4">
          <h3 className="text-xs font-bold uppercase tracking-wide text-gray-500 dark:text-gray-400 mb-2">Package promotion</h3>
          {!hasPackagePromo ? (
            <p className="text-base text-gray-600 dark:text-gray-400">— None on this order</p>
          ) : (
            <dl className="space-y-3 text-sm text-gray-900 dark:text-white">
              <div>
                <dt className="text-[10px] font-semibold uppercase text-gray-500 dark:text-gray-400">Name</dt>
                <dd className="mt-0.5 font-medium leading-snug">{promoName || '—'}</dd>
              </div>
              <div>
                <dt className="text-[10px] font-semibold uppercase text-gray-500 dark:text-gray-400">Promotion id</dt>
                <dd className="mt-0.5 font-mono text-xs break-all text-gray-800 dark:text-gray-200">{promoId || '—'}</dd>
              </div>
            </dl>
          )}
        </div>
        <div className="rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/40 p-4">
          <h3 className="text-xs font-bold uppercase tracking-wide text-gray-500 dark:text-gray-400 mb-2">Coupon</h3>
          {!verifiedCoupon ? (
            <p className="text-base text-gray-600 dark:text-gray-400">— Not used</p>
          ) : (
            <dl className="space-y-3 text-sm text-gray-900 dark:text-white">
              <div>
                <dt className="text-[10px] font-semibold uppercase text-gray-500 dark:text-gray-400">Name</dt>
                <dd className="mt-0.5">{(pd.checkout_coupon_display_name || '').trim() || '—'}</dd>
              </div>
              <div>
                <dt className="text-[10px] font-semibold uppercase text-gray-500 dark:text-gray-400">Code</dt>
                <dd className="mt-0.5 font-mono">{(pd.checkout_coupon_code || '').trim() || '—'}</dd>
              </div>
              <div>
                <dt className="text-[10px] font-semibold uppercase text-gray-500 dark:text-gray-400">Value</dt>
                <dd className="mt-0.5">{rule || '—'}</dd>
              </div>
              <div>
                <dt className="text-[10px] font-semibold uppercase text-gray-500 dark:text-gray-400">Off this invoice</dt>
                <dd className="mt-0.5 font-mono font-semibold text-rose-700 dark:text-rose-300">
                  {couponOff != null ? `−$${couponOff.toFixed(2)}` : '—'}
                </dd>
              </div>
            </dl>
          )}
        </div>
      </div>
      <p className="mt-4 text-xs text-gray-500 dark:text-gray-400">
        Dollar breakdown for the billing period is on the <strong className="font-medium text-gray-600 dark:text-gray-300">Totals</strong> tab.
      </p>
      {(pd.discount_attribution_note || '').trim() ? (
        <p className="mt-4 rounded-lg border border-amber-200/80 dark:border-amber-800/50 bg-amber-50/60 dark:bg-amber-950/25 px-3 py-2 text-xs text-amber-950 dark:text-amber-100/90 leading-relaxed">
          {pd.discount_attribution_note}
        </p>
      ) : null}
    </div>
  );
}

function PaymentDetailSection({ payment }: { payment: SubDetail['payment'] }) {
  const [cardModalOpen, setCardModalOpen] = useState(false);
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
  const hasLastInvoice =
    sd.last_invoice_amount != null
    || Boolean(sd.last_invoice_url)
    || (typeof sd.last_invoice_date === 'number' && sd.last_invoice_date > 0)
    || Boolean(sd.last_invoice_status);

  const PayRow = ({ icon, label, value, mono = false }: { icon: React.ReactNode; label: string; value: React.ReactNode; mono?: boolean }) => (
    <div className="flex items-start gap-2 sm:gap-2.5 px-5 py-1.5">
      <div className="flex items-center gap-1.5 text-gray-500 dark:text-gray-400 shrink-0 w-[7rem] sm:w-[7.25rem]">
        <span className="w-4 h-4 shrink-0">{icon}</span>
        <span className="text-[11px] font-medium leading-tight">{label}</span>
      </div>
      <div className={`min-w-0 flex-1 text-sm text-gray-800 dark:text-gray-100 break-words leading-snug ${mono ? 'font-mono text-xs' : ''}`}>
        {value ?? <span className="italic text-gray-400 text-xs">—</span>}
      </div>
    </div>
  );

  const cardMini = cardBrand && sd.card_last4 ? (
    <div className="mx-auto w-36 h-36 sm:w-40 sm:h-40 shrink-0 rounded-2xl bg-gradient-to-br from-indigo-600 via-violet-600 to-purple-700 p-3 text-white shadow-md shadow-indigo-300/25 dark:shadow-none relative overflow-hidden aspect-square">
      <div className="absolute -top-4 -right-4 h-16 w-16 rounded-full bg-white/10" />
      <div className="absolute -bottom-3 -left-3 h-14 w-14 rounded-full bg-white/10" />
      <div className="relative h-full flex flex-col">
        <div className="flex items-start justify-between gap-1">
          <span className="text-[8px] uppercase tracking-wide text-white/65 font-semibold leading-tight">
            {sd.card_funding === 'debit' ? 'Debit' : sd.card_funding === 'prepaid' ? 'Prepaid' : 'Card'}
          </span>
          <span className="font-bold text-[11px] tracking-wide">{cardBrand}</span>
        </div>
        <p className="font-mono tracking-wider text-sm mt-auto mb-1 leading-none">
          •••• {sd.card_last4}
        </p>
        <div className="flex items-end justify-between gap-1 mt-auto pt-1 border-t border-white/15">
          <div className="min-w-0">
            <p className="text-[8px] text-white/55 uppercase tracking-wide">Holder</p>
            <p className="text-[10px] font-semibold truncate leading-tight">{sd.billing_name || sd.customer_name || '—'}</p>
          </div>
          <div className="shrink-0 text-right">
            <p className="text-[8px] text-white/55 uppercase tracking-wide">Exp</p>
            <p className="text-[10px] font-semibold tabular-nums">{expiry || '—'}</p>
          </div>
        </div>
        {cvcOk && (
          <div className="absolute top-2 right-2 flex items-center gap-0.5 text-[8px] text-emerald-300">
            <BadgeCheck className="w-3 h-3" />
          </div>
        )}
      </div>
    </div>
  ) : (
    <div className="rounded-xl border border-dashed border-gray-200 dark:border-gray-600 bg-gray-50/80 dark:bg-gray-900/40 px-4 py-8 text-center text-sm text-gray-500 dark:text-gray-400">
      No card on file in Stripe details.
    </div>
  );

  return (
    <div>
      <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-md shadow-slate-200/40 dark:shadow-none overflow-hidden flex flex-col">
        <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-3.5 bg-gradient-to-r from-indigo-50/60 to-transparent dark:from-indigo-900/10">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-600 dark:text-indigo-400 ring-1 ring-indigo-200/60 dark:ring-indigo-700/40">
                <CreditCard className="h-5 w-5" />
              </div>
              <div className="min-w-0">
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Payment details</h3>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Billing contact, payment provider, and last invoice
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setCardModalOpen(true)}
              className="inline-flex shrink-0 items-center justify-center rounded-xl border border-amber-200/80 bg-amber-50/80 p-2.5 text-amber-800 shadow-sm hover:bg-amber-100/90 dark:border-amber-800/50 dark:bg-amber-950/40 dark:text-amber-200 dark:hover:bg-amber-950/60"
              title="Card, last invoice link &amp; Stripe IDs"
              aria-label="View card, last invoice, and Stripe reference IDs"
            >
              <Eye className="h-5 w-5" />
            </button>
          </div>
        </div>

        <div className="flex-1 divide-y divide-gray-100 dark:divide-gray-700/60">
          <PayRow icon={<User className="w-4 h-4" />} label="Name" value={sd.billing_name || sd.customer_name || null} />
          <PayRow icon={<Mail className="w-4 h-4" />} label="Email" value={sd.billing_email || sd.customer_email || null} />
          <PayRow icon={<Phone className="w-4 h-4" />} label="Phone" value={sd.billing_phone || null} />
          <PayRow icon={<MapPin className="w-4 h-4" />} label="Billing address" value={addrFull || null} />
          <PayRow
            icon={<Wallet className="w-4 h-4" />}
            label="Payment method"
            value={<span className="font-medium">{formatBillingMode(payment.method)}</span>}
          />
          <PayRow
            icon={<ReceiptText className="w-4 h-4" />}
            label="Last invoice"
            value={
              hasLastInvoice ? (
                <span className="flex flex-wrap items-center gap-2">
                  {sd.last_invoice_status && (
                    <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                      sd.last_invoice_status === 'paid' ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
                      : 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                    }`}>{sd.last_invoice_status}</span>
                  )}
                  {sd.last_invoice_amount != null && (
                    <span className="font-semibold">{sd.last_invoice_currency ?? 'USD'} {sd.last_invoice_amount.toFixed(2)}</span>
                  )}
                  {lastInvDate && <span className="text-xs text-gray-400">{lastInvDate}</span>}
                  {sd.last_invoice_url ? (
                    <a href={sd.last_invoice_url} target="_blank" rel="noreferrer"
                      className="inline-flex items-center gap-0.5 text-indigo-500 hover:text-indigo-700 text-xs font-medium">
                      <ExternalLink className="w-3 h-3" /> View invoice
                    </a>
                  ) : (
                    <span className="text-xs text-gray-400">No hosted invoice link</span>
                  )}
                </span>
              ) : (
                <span className="text-gray-400 text-sm">No last invoice from Stripe yet</span>
              )
            }
          />
        </div>
      </div>

      {cardModalOpen && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/50"
          role="dialog"
          aria-modal
          aria-labelledby="pay-card-modal-title"
          onClick={() => setCardModalOpen(false)}
        >
          <div
            className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 shadow-xl max-w-md w-full max-h-[90vh] overflow-y-auto p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 mb-4">
              <h2 id="pay-card-modal-title" className="text-lg font-bold text-gray-900 dark:text-white">Card, invoice &amp; IDs</h2>
              <button
                type="button"
                onClick={() => setCardModalOpen(false)}
                className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-500 shrink-0"
                aria-label="Close"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-5">
              <div>{cardMini}</div>

              <div className="rounded-xl border border-emerald-200/60 dark:border-emerald-800/40 bg-emerald-50/30 dark:bg-emerald-950/20 p-4">
                <p className="text-[10px] font-semibold uppercase tracking-wide text-emerald-800 dark:text-emerald-300 mb-2">Last invoice (Stripe)</p>
                {hasLastInvoice ? (
                  <div className="flex flex-col gap-2 text-sm text-gray-900 dark:text-gray-100">
                    <div className="flex flex-wrap items-center gap-2">
                      {sd.last_invoice_status && (
                        <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                          sd.last_invoice_status === 'paid' ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300'
                          : 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300'
                        }`}>{sd.last_invoice_status}</span>
                      )}
                      {sd.last_invoice_amount != null && (
                        <span className="font-semibold">{sd.last_invoice_currency ?? 'USD'} {sd.last_invoice_amount.toFixed(2)}</span>
                      )}
                      {lastInvDate && <span className="text-xs text-gray-500 dark:text-gray-400">{lastInvDate}</span>}
                    </div>
                    {sd.last_invoice_url ? (
                      <a
                        href={sd.last_invoice_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex w-fit items-center gap-1 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-700"
                      >
                        <ExternalLink className="w-3.5 h-3.5" /> Open hosted invoice
                      </a>
                    ) : (
                      <p className="text-xs text-gray-500 dark:text-gray-400">No hosted invoice URL from Stripe.</p>
                    )}
                  </div>
                ) : (
                  <p className="text-sm text-gray-500 dark:text-gray-400">No last invoice from Stripe yet.</p>
                )}
                <p className="mt-3 text-[11px] text-gray-500 dark:text-gray-400 leading-snug">
                  Same details appear on the Payment details card under <strong className="font-medium text-gray-700 dark:text-gray-300">Last invoice</strong> when this panel is closed.
                </p>
              </div>

              <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 bg-gray-50/50 dark:bg-gray-900/30 p-4 space-y-3">
                <div>
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">Stripe customer ID</p>
                  <p className="mt-1 font-mono text-xs text-gray-900 dark:text-white break-all">{payment.stripe_customer_id || '—'}</p>
                </div>
                <div>
                  <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">Subscription ID</p>
                  <p className="mt-1 font-mono text-xs text-gray-900 dark:text-white break-all">{payment.stripe_subscription_id || '—'}</p>
                </div>
              </div>
            </div>

            <div className="mt-6 flex justify-end">
              <button type="button" onClick={() => setCardModalOpen(false)} className="btn-secondary text-sm">
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function AdminSubscriptionDetail() {
  const { id } = useParams<{ id: string }>();
  const location = useLocation();
  const listPath = location.pathname.startsWith('/admin/orders') ? '/admin/orders' : '/admin/subscriptions';
  const isOrdersRoute = location.pathname.startsWith('/admin/orders');
  const [data, setData] = useState<SubDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [mainTab, setMainTab] = useState<MainTab>('order');
  const [orderCategory, setOrderCategory] = useState<string>('');
  const [packageViewOpen, setPackageViewOpen] = useState(false);

  useEffect(() => {
    if (!id) return;
    setLoadError(null);
    setLoading(true);
    adminApi.getSubscriptionDetail(id)
      .then(({ data: d }) => setData(d))
      .catch((err: { response?: { data?: { detail?: string } } }) => {
        const msg = typeof err?.response?.data?.detail === 'string' ? err.response.data.detail : 'Failed to load subscription detail';
        setLoadError(msg);
        toast.error('Failed to load subscription detail');
      })
      .finally(() => setLoading(false));
  }, [id]);

  const purchasedLinesMerged = useMemo(() => {
    if (!data) return [];
    const purchasedLines = Array.isArray(data.purchased?.builder_line_items) ? data.purchased!.builder_line_items : [];
    return mergeBuilderLinesForDisplay(purchasedLines, data.plan.builder_line_items || []);
  }, [data]);

  const featureLimits = useMemo(() => {
    if (!data) return {};
    const purchased = data.purchased;
    const plan = data.plan;
    const featureLimitsSnap = purchased?.feature_limits && typeof purchased.feature_limits === 'object' ? purchased.feature_limits : {};
    const planLimits = plan.feature_limits && typeof plan.feature_limits === 'object' ? plan.feature_limits : {};
    return { ...planLimits, ...featureLimitsSnap };
  }, [data]);

  const orderRows = useMemo(() => {
    if (!data) return [];
    if (purchasedLinesMerged.length > 0) return purchasedLinesMerged;
    return (data.plan.features || []).map((fk) => ({ feature_key: fk } as BuilderLineSnap));
  }, [data, purchasedLinesMerged]);

  const groupedByCategory = useMemo(() => {
    const map = new Map<string, BuilderLineSnap[]>();
    for (const li of orderRows) {
      const cat = categoryForFeatureKey(li.feature_key);
      if (!map.has(cat)) map.set(cat, []);
      map.get(cat)!.push(li);
    }
    return map;
  }, [orderRows]);

  const sortedCategories = useMemo(() => sortFeatureCategories([...groupedByCategory.keys()]), [groupedByCategory]);

  useEffect(() => {
    if (sortedCategories.length === 0) return;
    setOrderCategory((prev) => (prev && sortedCategories.includes(prev) ? prev : sortedCategories[0]));
  }, [sortedCategories]);

  /** Payment/API activity + tenant-side errors in one time-ordered list for Log/history. */
  const mergedOrderActivityFeed = useMemo(() => {
    const ol = data?.order_logs;
    type PayRow = NonNullable<NonNullable<SubDetail['order_logs']>['payment_activity_logs']>[number];
    type ErrRow = { title: string; message: string; created_at: string | null };
    type Merged =
      | { kind: 'payment'; sortAt: number; key: string; row: PayRow }
      | { kind: 'tenant_error'; sortAt: number; key: string; category: 'calls' | 'documents' | 'integrations'; item: ErrRow };
    const out: Merged[] = [];
    if (!ol) return out;
    for (const row of ol.payment_activity_logs || []) {
      const sortAt = row.created_at ? new Date(row.created_at).getTime() : 0;
      out.push({ kind: 'payment', sortAt, key: `pay-${row.id}`, row });
    }
    const errs = ol.errors;
    if (errs) {
      (['calls', 'documents', 'integrations'] as const).forEach((cat) => {
        const arr = errs[cat] || [];
        arr.forEach((item, i) => {
          const sortAt = item.created_at ? new Date(item.created_at).getTime() : 0;
          out.push({
            kind: 'tenant_error',
            sortAt,
            key: `err-${cat}-${i}-${item.created_at || i}`,
            category: cat,
            item,
          });
        });
      });
    }
    out.sort((a, b) => b.sortAt - a.sortAt);
    return out;
  }, [data]);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }
  if (!data) {
    return (
      <div className="text-center py-12 space-y-2">
        <p className="text-gray-700 dark:text-gray-300 font-medium">{loadError || 'Not found'}</p>
        <Link to={listPath} className="text-sm text-amber-600 hover:underline">Back to list</Link>
      </div>
    );
  }

  const {
    tenant,
    plan,
    payment,
    current_usage,
    lifetime_stats,
    usage_history,
    purchased,
    order: orderMeta,
    client,
    totals,
    purchase_discounts,
    order_logs,
    stripe_subscription,
  } = data;
  const planCap = { max_calls_per_month: plan.max_calls_per_month, max_documents: plan.max_documents };
  const snap = purchased?.snapshot && typeof purchased.snapshot === 'object' ? purchased.snapshot as Record<string, unknown> : null;
  const snapName = (snap?.plan_name as string) || orderMeta?.package_name || plan.name;
  const snapPeriod = typeof snap?.billing_period_months === 'number' ? snap.billing_period_months : purchased?.billing_period_months;
  const billingMonths =
    typeof snapPeriod === 'number' && snapPeriod >= 1
      ? snapPeriod
      : typeof totals?.billing_period_months === 'number' && totals.billing_period_months >= 1
        ? totals.billing_period_months
        : 1;
  const billingPeriodLabel =
    billingMonths === 1 ? 'Every month (1 mo per invoice)' : `Every ${billingMonths} months (${billingMonths} mo per invoice)`;

  const periodEndTs = stripe_subscription?.current_period_end;
  const periodEndLabel =
    typeof periodEndTs === 'number' && periodEndTs > 0
      ? new Date(periodEndTs * 1000).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
      : '—';

  const stripeCouponLines: string[] = [];
  const dc = stripe_subscription?.discount_coupon;
  if (dc && (dc.name || dc.id || dc.percent_off != null || dc.amount_off != null)) {
    const bits: string[] = [];
    if (typeof dc.percent_off === 'number') bits.push(`${dc.percent_off}% off`);
    if (typeof dc.amount_off === 'number' && dc.amount_off > 0) {
      bits.push(`$${(dc.amount_off / 100).toFixed(2)} off`);
    }
    const label = [bits.join(' · ') || 'Discount', dc.name || dc.id].filter(Boolean).join(' — ');
    if (label) stripeCouponLines.push(`Current Stripe subscription discount (may differ from purchase): ${label}`);
  }

  const purchasePromoLines: string[] = [];
  if (purchase_discounts?.checkout_package_promotion_name) {
    purchasePromoLines.push(
      `At purchase — package promotion: ${purchase_discounts.checkout_package_promotion_name}${
        purchase_discounts.checkout_package_promotion_id ? ` (id ${purchase_discounts.checkout_package_promotion_id})` : ''
      }`,
    );
  }
  if (purchase_discounts?.checkout_promo_code_entered) {
    purchasePromoLines.push(`At purchase — code entered at checkout: ${purchase_discounts.checkout_promo_code_entered}`);
  }
  if (purchase_discounts?.checkout_coupon_code) {
    purchasePromoLines.push(
      `At purchase — admin coupon: ${purchase_discounts.checkout_coupon_code}${
        purchase_discounts.checkout_coupon_id ? ` (${purchase_discounts.checkout_coupon_id})` : ''
      }`,
    );
  }

  const invoiceDiscountLines = (payment.invoice_history || [])
    .filter((inv) => typeof inv.discount_total === 'number' && inv.discount_total > 0)
    .slice(0, 8)
    .map((inv) => {
      const when =
        typeof inv.created === 'number' && inv.created > 0
          ? new Date(inv.created * 1000).toLocaleDateString()
          : '—';
      const num = inv.number || inv.id || 'invoice';
      return `Invoice discount — ${num} (${when}): $${inv.discount_total!.toFixed(2)}`;
    });

  const allPromoLines = [...purchasePromoLines, ...stripeCouponLines, ...invoiceDiscountLines];

  const tabBtn = (tab: MainTab, label: string) => (
    <button
      key={tab}
      type="button"
      onClick={() => setMainTab(tab)}
      className={`px-4 py-2.5 text-sm font-medium rounded-t-xl border-b-2 transition whitespace-nowrap ${
        mainTab === tab
          ? 'border-amber-500 text-amber-700 dark:text-amber-400 bg-amber-50/80 dark:bg-amber-950/20'
          : 'border-transparent text-gray-500 hover:text-gray-800 dark:hover:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-800/50'
      }`}
    >
      {label}
    </button>
  );

  const linesInCategory = orderCategory ? groupedByCategory.get(orderCategory) || [] : [];

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <Link to={listPath} className="p-2 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-xl transition">
          <ArrowLeft className="w-5 h-5" />
        </Link>
        <div className="flex-1">
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{tenant.name}</h1>
          <p className="text-sm text-gray-500">
            {tenant.domain || 'No domain'} &middot; Created {tenant.created_at ? new Date(tenant.created_at).toLocaleDateString() : '-'}
            {orderMeta?.order_id && (
              <>
                {' '}
                &middot; <span className="font-mono text-xs">Order {orderMeta.order_id}</span>
              </>
            )}
          </p>
        </div>
        <StatusBadge status={tenant.is_active ? 'active' : 'inactive'} />
      </div>

      <div className="flex flex-wrap gap-1 border-b border-gray-200 dark:border-gray-700">
        {tabBtn('order', 'Order info')}
        {tabBtn('package', 'Package info')}
        {tabBtn('client', 'Client info')}
        {tabBtn('payment', 'Payments')}
        {tabBtn('discount', 'Discounts')}
        {tabBtn('totals', 'Totals')}
        {tabBtn('logs', 'Log/history')}
      </div>

      {mainTab === 'discount' && (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30 flex items-center gap-2">
            <Tag className="w-4 h-4 text-rose-600" />
            <div>
              <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Discounts</h2>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                Package promotion: promotion id from purchase; name is the admin promotion for that id (or the name frozen at checkout). Coupon only if applied at checkout.
              </p>
            </div>
          </div>
          {!purchase_discounts ? (
            <div className="p-6">
              <p className="text-sm text-gray-500">No discount metadata from the server.</p>
            </div>
          ) : (
            <SimpleOrderDiscountsSummary pd={purchase_discounts} totals={totals} />
          )}
        </div>
      )}

      {mainTab === 'totals' && (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30 flex items-center gap-2">
            <Calculator className="w-4 h-4 text-amber-600" />
            <div>
              <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Totals</h2>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Per billing cycle from the subscription snapshot</p>
            </div>
          </div>
          <div className="p-6">
            {!totals ? (
              <p className="text-sm text-gray-500">No totals payload from the server.</p>
            ) : (
              <div className="max-w-lg">
                {(() => {
                  const bpm = totals.billing_period_months;
                  const listM = totals.list_price_monthly;
                  const promoDisc = typeof totals.promotion_discount_cycle === 'number' ? totals.promotion_discount_cycle : 0;
                  const couponDisc = typeof totals.coupon_discount_cycle === 'number' ? totals.coupon_discount_cycle : 0;
                  const cycleList = totals.cycle_list_total;
                  const subtotalAfterPromo = cycleList - (promoDisc > 0 ? promoDisc : 0);
                  const promoTitle = ((totals.promotion_name || '').trim() || 'Package promotion');
                  const couponCodeLabel =
                    (totals.coupon_label || '').trim()
                    || (purchase_discounts?.checkout_coupon_code || '').trim()
                    || 'Coupon';
                  const couponSubtitle = couponTotalsSubtitle(purchase_discounts ?? undefined, subtotalAfterPromo);
                  return (
                    <>
                      <p className="text-[10px] font-bold uppercase tracking-widest text-gray-500 dark:text-gray-400 mb-3">
                        Order totals
                      </p>
                      <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 divide-y divide-gray-100 dark:divide-gray-700/80 overflow-hidden bg-white/50 dark:bg-gray-900/20">
                        <div className="flex items-start justify-between gap-4 px-4 py-3 text-sm">
                          <div className="min-w-0">
                            <span className="text-gray-700 dark:text-gray-200 font-medium">Subtotal</span>
                            <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                              List rate · {bpm} mo × ${listM.toFixed(2)}/mo
                            </p>
                          </div>
                          <span className="font-mono tabular-nums font-medium text-gray-900 dark:text-white shrink-0">
                            ${cycleList.toFixed(2)} {totals.currency}
                          </span>
                        </div>
                        {promoDisc > 0 ? (
                          <div className="flex items-start justify-between gap-4 px-4 py-3 text-sm">
                            <div className="min-w-0">
                              <span className="text-gray-700 dark:text-gray-200 font-medium">Package promotion</span>
                              <p className="text-xs text-emerald-700/90 dark:text-emerald-300/90 mt-0.5 truncate" title={promoTitle}>
                                {promoTitle}
                              </p>
                              {bpm > 0 ? (
                                <p className="text-xs text-emerald-700 dark:text-emerald-300 mt-0.5 tabular-nums">
                                  −${(promoDisc / bpm).toFixed(2)}/mo
                                  {listM > 0.009
                                    ? ` (~${Math.min(99, Math.round((promoDisc / bpm / listM) * 100))}% off list)`
                                    : ''}
                                </p>
                              ) : null}
                            </div>
                            <span className="font-mono tabular-nums font-semibold text-emerald-700 dark:text-emerald-400 shrink-0">
                              −${promoDisc.toFixed(2)}
                            </span>
                          </div>
                        ) : null}
                        {couponDisc > 0
                        && ((totals.coupon_label || '').trim() || (purchase_discounts?.checkout_coupon_id || '').trim()) ? (
                          <div className="flex items-start justify-between gap-4 px-4 py-3 text-sm">
                            <div className="min-w-0">
                              <span className="text-gray-700 dark:text-gray-200 font-medium">
                                Coupon ({couponCodeLabel})
                              </span>
                              {couponSubtitle ? (
                                <p className="text-xs text-red-700/90 dark:text-red-300/90 mt-0.5 leading-snug">
                                  {couponSubtitle}
                                </p>
                              ) : null}
                            </div>
                            <span className="font-mono tabular-nums font-semibold text-red-700 dark:text-red-400 shrink-0">
                              −${couponDisc.toFixed(2)}
                            </span>
                          </div>
                          ) : null}
                        {typeof totals.other_discount_cycle === 'number' && totals.other_discount_cycle > 0 ? (
                          <div className="flex items-start justify-between gap-4 px-4 py-3 text-sm">
                            <div className="min-w-0">
                              <span className="text-gray-600 dark:text-gray-300">Discount</span>
                              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Not split (legacy snapshot or rounding)</p>
                            </div>
                            <span className="font-mono tabular-nums text-rose-700 dark:text-rose-300 shrink-0">
                              −${totals.other_discount_cycle.toFixed(2)}
                            </span>
                          </div>
                        ) : null}
                        <div className="flex items-center justify-between gap-4 px-4 py-3.5 text-sm bg-blue-50/40 dark:bg-blue-950/25 border-t border-blue-100/80 dark:border-blue-900/40">
                          <span className="font-semibold text-gray-900 dark:text-white">Total</span>
                          <span className="font-mono tabular-nums font-bold text-lg text-blue-800 dark:text-blue-200">
                            ${totals.cycle_effective_total.toFixed(2)} {totals.currency}
                          </span>
                        </div>
                      </div>
                      <p className="mt-3 text-xs text-gray-500 dark:text-gray-400 leading-relaxed">
                        Final amount is confirmed on Stripe. Renews at ${totals.effective_price_monthly.toFixed(2)}/mo every{' '}
                        {bpm} month{bpm === 1 ? '' : 's'} until cancelled.
                      </p>
                    </>
                  );
                })()}
                {(() => {
                  const p = totals.promotion_discount_cycle ?? 0;
                  const c = totals.coupon_discount_cycle ?? 0;
                  const o = totals.other_discount_cycle ?? 0;
                  if (totals.cycle_discount_total <= 0) return null;
                  if (Math.abs(p + c + o - totals.cycle_discount_total) <= 0.05) return null;
                  return (
                    <p className="mt-2 text-[11px] text-gray-500 dark:text-gray-400">
                      Line discounts sum to ${(p + c + o).toFixed(2)}; full cycle discount is ${totals.cycle_discount_total.toFixed(2)} (rounding or legacy snapshot).
                    </p>
                  );
                })()}
                {purchase_discounts?.catalog_promotions_detail && purchase_discounts.catalog_promotions_detail.length > 0
                  && !(
                    typeof totals.promotion_discount_cycle === 'number'
                    && (totals.promotion_discount_cycle ?? 0) > 0
                  ) && (
                  <div className="mt-4 rounded-xl border border-violet-200/70 dark:border-violet-800/40 bg-violet-50/40 dark:bg-violet-950/25 px-4 py-3 space-y-2">
                    <p className="text-[11px] font-semibold text-violet-900 dark:text-violet-200">
                      Package promotion — catalog pricing (reference)
                    </p>
                    <p className="text-[10px] text-violet-800/90 dark:text-violet-300/90 leading-snug">
                      These are the active package promotions in Admin and their list/sale rules. The itemized rows above use the{' '}
                      <strong className="font-medium">subscription snapshot</strong> only. If only &quot;Coupon code&quot; appears there, checkout applied the admin coupon;
                      the promo below shows what the named promotion would offer on the catalog (not an extra deduction here).
                    </p>
                    <ul className="space-y-2 mt-2">
                      {purchase_discounts.catalog_promotions_detail.map((row) => (
                        <li
                          key={row.id}
                          className="rounded-lg border border-white/60 dark:border-violet-900/40 bg-white/70 dark:bg-gray-900/40 px-3 py-2 text-xs text-gray-800 dark:text-gray-200"
                        >
                          <span className="font-semibold text-gray-900 dark:text-white">{row.name}</span>
                          <PackagePromotionCatalogBlock row={row} highlightBillingMonths={totals.billing_period_months} />
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {mainTab === 'logs' && (
        <div className="space-y-6">
          <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
            <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30 flex items-center gap-2">
              <ScrollText className="w-4 h-4 text-violet-600" />
              <div>
                <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Order activity timeline</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                  What happened on the path to purchase: checkout steps, promo checks, Stripe notifications, and billing actions — written in plain language. Use the Stripe gateway log table below if support needs raw request/response data.
                </p>
              </div>
            </div>
            <div className="p-4 max-h-[36rem] overflow-y-auto space-y-3">
              {mergedOrderActivityFeed.length === 0 ? (
                <div className="text-sm text-gray-500 py-6 text-center space-y-2 px-2">
                  <p>Nothing in this feed yet.</p>
                  <p className="text-xs text-gray-400 leading-relaxed">
                    <strong className="font-medium text-gray-500">Timeline rows</strong> appear after{' '}
                    <code className="text-[11px] bg-gray-100 dark:bg-gray-800 px-1 rounded">alembic upgrade head</code> (adds plain-language columns) and when customers use checkout, validate a code, or Stripe sends webhooks.
                  </p>
                  <p className="text-xs text-gray-400 leading-relaxed">
                    <strong className="font-medium text-gray-500">Tenant errors</strong> (calls, documents, integrations) appear here automatically when failures exist — there are none for this tenant right now.
                  </p>
                </div>
              ) : (
                mergedOrderActivityFeed.map((entry) => {
                  if (entry.kind === 'tenant_error') {
                    const catLabel =
                      entry.category === 'calls' ? 'Call failure' : entry.category === 'documents' ? 'Document failure' : 'Integration failure';
                    return (
                      <div
                        key={entry.key}
                        className="rounded-xl border border-red-200/80 dark:border-red-900/40 bg-red-50/35 dark:bg-red-950/20 p-3 text-sm"
                      >
                        <span className="inline-block rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide bg-red-100 text-red-800 dark:bg-red-900/50 dark:text-red-200">
                          {catLabel}
                        </span>
                        <p className="mt-1 font-semibold text-red-900 dark:text-red-200">{entry.item.title}</p>
                        <p className="text-red-800/90 dark:text-red-300/90 mt-0.5 text-xs break-words">{entry.item.message}</p>
                        <p className="text-[11px] text-gray-500 mt-1.5">
                          {entry.item.created_at ? new Date(entry.item.created_at).toLocaleString() : '—'}
                        </p>
                      </div>
                    );
                  }
                  const row = entry.row;
                  const kind = row.log_kind;
                  const apiErr = kind === 'billing_api' && row.http_status != null && row.http_status >= 400;
                  const badge = apiErr
                    ? 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200'
                    : kind === 'checkout_journey'
                      ? 'bg-violet-100 text-violet-900 dark:bg-violet-900/40 dark:text-violet-200'
                      : kind === 'payment_success'
                        ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200'
                        : kind === 'payment_declined'
                          ? 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200'
                          : kind === 'payment_leave'
                            ? 'bg-amber-100 text-amber-900 dark:bg-amber-900/30 dark:text-amber-200'
                            : kind === 'billing_api'
                              ? 'bg-indigo-100 text-indigo-800 dark:bg-indigo-900/40 dark:text-indigo-200'
                              : 'bg-gray-100 text-gray-700 dark:bg-gray-700/50 dark:text-gray-200';
                  const kindLabel = apiErr
                    ? 'Billing API error'
                    : kind === 'checkout_journey'
                      ? 'Checkout step'
                      : kind === 'payment_success'
                        ? 'Payment success'
                        : kind === 'payment_declined'
                          ? 'Payment declined'
                          : kind === 'payment_leave'
                            ? 'Payment leave / end'
                            : kind === 'billing_api'
                              ? 'Billing & Stripe setup'
                              : 'Stripe notification';
                  const friendlyTitle = (row.audience_title || '').trim();
                  const friendlyDesc = (row.audience_description || '').trim();
                  return (
                    <div
                      key={entry.key}
                      className="rounded-xl border border-gray-100 dark:border-gray-700/80 bg-gray-50/40 dark:bg-gray-900/30 p-3 text-sm"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <span className={`inline-block rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${badge}`}>
                            {kindLabel}
                          </span>
                          {friendlyTitle ? (
                            <p className="mt-2 text-base font-semibold text-gray-900 dark:text-white leading-snug">{friendlyTitle}</p>
                          ) : null}
                          {friendlyDesc ? (
                            <p className={`${friendlyTitle ? 'mt-1' : 'mt-2'} text-sm text-gray-700 dark:text-gray-200 leading-relaxed`}>{friendlyDesc}</p>
                          ) : null}
                          <p className={`text-[11px] text-gray-500 ${friendlyTitle || friendlyDesc ? 'mt-2' : 'mt-1'} border-t border-dashed border-gray-200/80 dark:border-gray-600/60 pt-2`}>
                            <span className="font-medium text-gray-600 dark:text-gray-400">Technical label:</span>{' '}
                            {row.summary || row.stripe_event_type || row.http_path || '—'}
                          </p>
                          <p className="text-[11px] text-gray-500 mt-0.5">
                            {row.created_at ? new Date(row.created_at).toLocaleString() : '—'}
                            {row.http_path ? ` · ${row.http_path}` : ''}
                            {row.http_status != null ? ` · HTTP ${row.http_status}` : ''}
                          </p>
                        </div>
                      </div>
                      {row.error_message && (
                        <p className="mt-2 text-xs text-red-700 dark:text-red-300 whitespace-pre-wrap break-words">{row.error_message}</p>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
            <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30 flex items-center gap-2">
              <Wallet className="w-4 h-4 text-emerald-600" />
              <div>
                <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Stripe gateway log</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                  Technical grid of Stripe webhooks, billing API calls, and checkout steps. Full payloads are truncated here; use your SQL client on the{' '}
                  <span className="font-mono">order_logs</span> view or expand the timeline row above for JSON.
                </p>
              </div>
            </div>
            <div className="p-4 space-y-3">
              {order_logs?.gateway_table_legend && (
                <details className="rounded-lg border border-gray-100 dark:border-gray-700/80 bg-gray-50/50 dark:bg-gray-900/30 px-3 py-2 text-xs text-gray-700 dark:text-gray-300">
                  <summary className="cursor-pointer font-semibold text-gray-800 dark:text-gray-200">
                    What each column means + how Stripe checkout shows up in logs
                  </summary>
                  <ul className="mt-2 space-y-1 list-disc pl-4 text-[11px] leading-relaxed">
                    {order_logs.gateway_table_legend.columns.map((c) => (
                      <li key={c.name}>
                        <span className="font-mono text-amber-700 dark:text-amber-400">{c.name}</span> — {c.description}
                      </li>
                    ))}
                  </ul>
                  <div className="mt-3 space-y-2 border-t border-gray-200/80 dark:border-gray-700/60 pt-2">
                    {(order_logs.gateway_table_legend.stripe_checkout_phases || []).map((row) => (
                      <div key={row.title} className="rounded-md bg-white/70 dark:bg-gray-800/50 px-2 py-1.5 text-[11px]">
                        <p className="font-semibold text-gray-900 dark:text-white">{row.title}</p>
                        <p className="text-gray-500 dark:text-gray-500 mt-0.5">
                          <span className="font-medium text-gray-600 dark:text-gray-400">Stripe:</span> {row.stripe}
                        </p>
                        <p className="text-gray-500 dark:text-gray-500 mt-0.5">
                          <span className="font-medium text-gray-600 dark:text-gray-400">Logged as:</span> {row.logged_as}
                        </p>
                      </div>
                    ))}
                  </div>
                </details>
              )}
              {!order_logs?.gateway_order_logs?.length ? (
                <p className="text-sm text-gray-500 py-4 text-center">No gateway rows yet for this tenant.</p>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-gray-100 dark:border-gray-700/60">
                  <table className="w-full text-left text-[10px] min-w-[920px]">
                    <thead>
                      <tr className="text-[9px] font-bold uppercase tracking-wide text-gray-400 border-b border-gray-100 dark:border-gray-700/60 bg-gray-50/80 dark:bg-gray-900/40">
                        {(
                          [
                            'log_id',
                            'order_id',
                            'customer_id',
                            'category',
                            'scope',
                            'method',
                            'url',
                            'headers',
                            'request_data',
                            'response_data',
                            'date_added',
                            'date_modified',
                          ] as const
                        ).map((col) => (
                          <th key={col} className="py-2 px-1.5 whitespace-nowrap font-mono">
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-100 dark:divide-gray-700/50 font-mono text-[10px]">
                      {order_logs.gateway_order_logs.map((g) => {
                        const clip = (s: string, n: number) => {
                          const t = (s || '').trim();
                          if (t.length <= n) return t;
                          return `${t.slice(0, n)}…`;
                        };
                        return (
                          <tr key={g.log_id} className="hover:bg-amber-50/30 dark:hover:bg-amber-950/10 align-top">
                            <td className="py-1.5 px-1.5 max-w-[7rem] truncate" title={g.log_id}>
                              {clip(g.log_id, 14)}
                            </td>
                            <td className="py-1.5 px-1.5 max-w-[8rem] truncate" title={g.order_id}>
                              {clip(g.order_id, 18)}
                            </td>
                            <td className="py-1.5 px-1.5 max-w-[7rem] truncate" title={g.customer_id}>
                              {clip(g.customer_id, 12)}
                            </td>
                            <td className="py-1.5 px-1.5 text-gray-400">{g.category || '—'}</td>
                            <td className="py-1.5 px-1.5 max-w-[6rem] truncate" title={g.scope}>
                              {clip(g.scope, 16)}
                            </td>
                            <td className="py-1.5 px-1.5 max-w-[10rem] truncate text-gray-800 dark:text-gray-200" title={g.method}>
                              {clip(g.method, 28)}
                            </td>
                            <td className="py-1.5 px-1.5 max-w-[12rem] truncate" title={g.url}>
                              {clip(g.url, 36)}
                            </td>
                            <td className="py-1.5 px-1.5 text-gray-400">{g.headers || '—'}</td>
                            <td className="py-1.5 px-1.5 max-w-[10rem] truncate" title={g.request_data}>
                              {clip(g.request_data, 40)}
                            </td>
                            <td className="py-1.5 px-1.5 max-w-[10rem] truncate" title={g.response_data}>
                              {clip(g.response_data, 40)}
                            </td>
                            <td className="py-1.5 px-1.5 whitespace-nowrap text-gray-600 dark:text-gray-400">
                              {g.date_added ? new Date(g.date_added).toLocaleString() : '—'}
                            </td>
                            <td className="py-1.5 px-1.5 whitespace-nowrap text-gray-600 dark:text-gray-400">
                              {g.date_modified ? new Date(g.date_modified).toLocaleString() : '—'}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
            <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30 flex items-center gap-2">
              <ReceiptText className="w-4 h-4 text-indigo-600" />
              <div>
                <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Stripe invoices</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Recent invoices for this customer</p>
              </div>
            </div>
            <div className="p-4 overflow-x-auto">
              {!order_logs?.stripe_payment_events?.length ? (
                <p className="text-sm text-gray-500 px-2 py-6 text-center">No Stripe invoice history (no customer id or no invoices).</p>
              ) : (
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-[10px] font-semibold uppercase text-gray-400 border-b border-gray-100 dark:border-gray-700/60">
                      <th className="py-2 pl-2 pr-2">Date</th>
                      <th className="py-2 pr-2">Invoice</th>
                      <th className="py-2 pr-2">Status</th>
                      <th className="py-2 pr-2 text-right">Amount</th>
                      <th className="py-2 pr-2 w-12" />
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 dark:divide-gray-700/60">
                    {order_logs.stripe_payment_events.map((inv) => {
                      const d = inv.created ? new Date(inv.created * 1000).toLocaleDateString(undefined, { dateStyle: 'medium' }) : '—';
                      return (
                        <tr key={inv.id || inv.number || String(inv.created)}>
                          <td className="py-2 pl-2 pr-2 whitespace-nowrap text-gray-700 dark:text-gray-300">{d}</td>
                          <td className="py-2 pr-2 font-mono text-xs">{inv.number || inv.id || '—'}</td>
                          <td className="py-2 pr-2 text-xs">{inv.status || '—'}</td>
                          <td className="py-2 pr-2 text-right font-mono tabular-nums">{inv.currency} {inv.amount_paid.toFixed(2)}</td>
                          <td className="py-2 pr-2 text-right">
                            {inv.hosted_invoice_url && (
                              <a href={inv.hosted_invoice_url} target="_blank" rel="noreferrer" className="text-indigo-500 text-xs inline-flex">
                                <ExternalLink className="w-3.5 h-3.5" />
                              </a>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
            <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30 flex items-center gap-2">
              <ScrollText className="w-4 h-4 text-gray-600" />
              <div>
                <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Admin / DB audit</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Actions in the admin panel targeting this tenant</p>
              </div>
            </div>
            <div className="p-4 max-h-80 overflow-y-auto">
              {!order_logs?.audit_log?.length ? (
                <p className="text-sm text-gray-500 py-6 text-center">No audit rows for this tenant yet.</p>
              ) : (
                <ul className="space-y-2 text-sm">
                  {order_logs.audit_log.map((row) => (
                    <li key={row.id} className="rounded-lg border border-gray-100 dark:border-gray-700/80 px-3 py-2">
                      <div className="flex flex-wrap justify-between gap-2">
                        <span className="font-medium text-gray-900 dark:text-white">{row.action}</span>
                        <span className="text-xs text-gray-400">{row.created_at ? new Date(row.created_at).toLocaleString() : '—'}</span>
                      </div>
                      <p className="text-xs text-gray-500 mt-0.5">{row.admin_email || '—'}</p>
                      {row.details != null && (
                        <pre className="mt-1 text-[10px] text-gray-600 dark:text-gray-400 overflow-x-auto max-h-24 whitespace-pre-wrap break-all">
                          {typeof row.details === 'string' ? row.details : JSON.stringify(row.details, null, 0)}
                        </pre>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </div>

          {order_logs?.note && <p className="text-xs text-gray-500 px-1">{order_logs.note}</p>}
        </div>
      )}

      {mainTab === 'order' && (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30">
            <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Order line items</h2>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Limits and pricing by module category (subscription snapshot + plan)</p>
          </div>
          {sortedCategories.length === 0 ? (
            <p className="px-6 py-10 text-center text-sm text-gray-500">No features or line items on this order yet.</p>
          ) : (
            <div className="flex flex-col lg:flex-row min-h-[280px]">
              <nav className="flex lg:flex-col gap-2 p-4 lg:w-52 shrink-0 border-b lg:border-b-0 lg:border-r border-gray-100 dark:border-gray-700/80 bg-gray-50/30 dark:bg-gray-900/20">
                {sortedCategories.map((cat) => {
                  const Icon = CATEGORY_ICONS[cat] || Package;
                  const active = orderCategory === cat;
                  return (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => setOrderCategory(cat)}
                      className={`flex items-center gap-2 rounded-xl px-3 py-2.5 text-left text-sm font-medium transition ${
                        active
                          ? 'bg-amber-100 dark:bg-amber-950/40 text-amber-900 dark:text-amber-200 ring-1 ring-amber-200/80 dark:ring-amber-800/60'
                          : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800/80'
                      }`}
                    >
                      <Icon className="w-4 h-4 shrink-0 opacity-80" />
                      <span className="leading-tight">{cat}</span>
                    </button>
                  );
                })}
              </nav>
              <div className="flex-1 p-4 lg:p-6">
                <ul className="space-y-3">
                  {linesInCategory.map((li, idx) => {
                    const label = li.label || catalogLabel(li.feature_key);
                    const { limit, used } = limitUsedMetrics(
                      li.feature_key,
                      featureLimits,
                      purchasedLinesMerged,
                      current_usage,
                      planCap,
                    );
                    const sell = Number(li.sell_price ?? li.line_price ?? 0);
                    return (
                      <li
                        key={li.feature_key}
                        className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 rounded-xl border border-gray-100 dark:border-gray-700/60 bg-white/80 dark:bg-gray-800/40 px-4 py-3"
                      >
                        <div className="min-w-0">
                          <span className="text-xs font-semibold text-gray-400 dark:text-gray-500 tabular-nums">{idx + 1}.</span>{' '}
                          <span className="font-medium text-gray-900 dark:text-white">{label}</span>
                          {li.price_unit && (
                            <span className="ml-2 text-xs text-gray-500 font-mono">({li.price_unit})</span>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-3 sm:gap-6 text-sm">
                          <div>
                            <p className="text-[10px] uppercase tracking-wide text-gray-400">Limit</p>
                            <p className="font-mono tabular-nums text-gray-800 dark:text-gray-200">{limit}</p>
                          </div>
                          {!isOrdersRoute && (
                            <div>
                              <p className="text-[10px] uppercase tracking-wide text-gray-400">Used</p>
                              <p className="font-mono tabular-nums text-gray-800 dark:text-gray-200">{used}</p>
                            </div>
                          )}
                          <div>
                            <p className="text-[10px] uppercase tracking-wide text-gray-400">Price</p>
                            <p className="font-mono tabular-nums text-emerald-700 dark:text-emerald-400">${sell.toFixed(2)}</p>
                          </div>
                        </div>
                      </li>
                    );
                  })}
                </ul>
              </div>
            </div>
          )}
        </div>
      )}

      {mainTab === 'package' && (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 min-w-0">
              <Package className="w-4 h-4 text-violet-600 shrink-0" />
              <div className="min-w-0">
                <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Package info</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Name, billing cycle, renewal, and promotions</p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setPackageViewOpen(true)}
              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-sm font-medium border border-amber-200 dark:border-amber-800 text-amber-700 dark:text-amber-300 hover:bg-amber-50 dark:hover:bg-amber-950/30 shrink-0"
            >
              <Eye className="w-4 h-4" /> View
            </button>
          </div>
          <div className="p-6 grid grid-cols-1 sm:grid-cols-2 gap-6">
            <div className="sm:col-span-2">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">Package name</p>
              <p className="mt-1 text-lg font-semibold text-gray-900 dark:text-white">{snapName}</p>
            </div>
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">Billing period</p>
              <p className="mt-1 text-gray-900 dark:text-white">{billingPeriodLabel}</p>
            </div>
            <div>
              <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">Current period ends</p>
              <p className="mt-1 text-gray-900 dark:text-white">{periodEndLabel}</p>
              {stripe_subscription?.cancel_at_period_end ? (
                <p className="mt-1 text-xs text-amber-700 dark:text-amber-300">Cancels at period end</p>
              ) : null}
              {stripe_subscription?.status && periodEndLabel !== '—' ? (
                <p className="mt-1 text-xs text-gray-500">Stripe status: {stripe_subscription.status}</p>
              ) : null}
            </div>
            <div className="sm:col-span-2">
              <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400">Promotions</p>
              {allPromoLines.length > 0 ? (
                <ul className="mt-2 space-y-2 text-sm text-gray-800 dark:text-gray-200 list-disc pl-5">
                  {allPromoLines.map((line, i) => (
                    <li key={`promo-${i}`}>{line}</li>
                  ))}
                </ul>
              ) : (
                <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">No package or invoice discounts recorded.</p>
              )}
            </div>
          </div>
        </div>
      )}

      {mainTab === 'client' && (() => {
        const clientName = [client?.first_name, client?.last_name].filter(Boolean).join(' ') || '—';
        const countryLine = client?.billing_address_country
          ? `${getCountryDisplayName(client.billing_address_country)} (${client.billing_address_country})`
          : '—';
        const ClientField = ({
          label,
          value,
          breakAll,
          className = '',
        }: {
          label: string;
          value: string;
          breakAll?: boolean;
          className?: string;
        }) => (
          <div className={['min-w-0', className].filter(Boolean).join(' ')}>
            <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400 dark:text-gray-500">{label}</p>
            <p
              className={`mt-1 text-sm font-medium text-gray-900 dark:text-white leading-snug ${
                breakAll ? 'break-all' : 'break-words'
              }`}
            >
              {value}
            </p>
          </div>
        );
        const rowShell = (
          icon: ReactNode,
          title: string,
          children: ReactNode,
        ) => (
          <div className="rounded-2xl border border-gray-200/70 dark:border-gray-600/50 bg-gradient-to-br from-white via-slate-50/40 to-slate-50/20 dark:from-gray-800/80 dark:via-gray-800/50 dark:to-gray-900/40 px-4 py-4 sm:px-5 sm:py-4 shadow-sm">
            <div className="flex items-center gap-2.5 mb-3 sm:mb-4">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-500/[0.12] text-indigo-600 ring-1 ring-indigo-500/15 dark:bg-indigo-400/10 dark:text-indigo-300 dark:ring-indigo-400/20">
                {icon}
              </div>
              <span className="text-[11px] font-bold uppercase tracking-wider text-gray-500 dark:text-gray-400">{title}</span>
            </div>
            {children}
          </div>
        );
        return (
          <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
            <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30">
              <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Client info</h2>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Primary admin contact for this tenant</p>
            </div>
            <div className="px-6 py-5 space-y-3">
              {rowShell(
                <User className="h-4 w-4" strokeWidth={2.25} />,
                'Contact',
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 sm:gap-6">
                  <ClientField label="Name" value={clientName} />
                  <ClientField label="Email" value={client?.email || '—'} breakAll />
                  <ClientField label="Phone" value={client?.contact_phone || '—'} />
                </div>,
              )}
              {rowShell(
                <Building2 className="h-4 w-4" strokeWidth={2.25} />,
                'Organization',
                <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 sm:gap-6">
                  <ClientField label="Company" value={tenant.name || '—'} />
                  <ClientField label="Domain" value={tenant.domain || '—'} breakAll />
                </div>,
              )}
              {rowShell(
                <MapPin className="h-4 w-4" strokeWidth={2.25} />,
                'Billing address',
                <div className="grid grid-cols-2 gap-x-3 gap-y-4 sm:grid-cols-5 sm:gap-4">
                  <ClientField label="Street" value={client?.billing_address_line1 || '—'} />
                  <ClientField label="City" value={client?.billing_address_city || '—'} />
                  <ClientField label="State" value={client?.billing_address_state || '—'} />
                  <ClientField label="Postal" value={client?.billing_address_postal_code || '—'} />
                  <ClientField label="Country" value={countryLine} className="col-span-2 sm:col-span-1" />
                </div>,
              )}
            </div>
          </div>
        );
      })()}

      {mainTab === 'payment' && (
        <PaymentDetailSection payment={payment} />
      )}

      {!isOrdersRoute && plan.features.length > 0 && (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Live plan — feature usage</h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">Billing month {current_usage.month}</p>
          </div>
          <div className="overflow-hidden divide-y divide-gray-200/70 dark:divide-gray-700/80">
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
          <p className="px-6 py-3 text-center text-[11px] leading-relaxed text-gray-400 dark:text-gray-500 border-t border-gray-100 dark:border-gray-700/80">
            “Used” is this month’s tenant total where the unit matches (calls, documents, tokens, imports).
          </p>
        </div>
      )}

      {!isOrdersRoute && (
        <>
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

          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatCard label="Total Calls" value={lifetime_stats.total_calls} icon={Phone} color="from-blue-500 to-indigo-500" />
            <StatCard label="Completed" value={lifetime_stats.completed_calls} icon={CheckCircle} color="from-emerald-500 to-teal-500" />
            <StatCard label="Inbound" value={lifetime_stats.inbound_calls} icon={PhoneIncoming} color="from-violet-500 to-purple-500" />
            <StatCard label="Users" value={lifetime_stats.user_count} icon={Users} color="from-amber-500 to-orange-500" />
          </div>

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

      {packageViewOpen && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center p-4 bg-black/50"
          role="dialog"
          aria-modal
          aria-labelledby="pkg-view-title"
          onClick={() => setPackageViewOpen(false)}
        >
          <div
            className="bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 shadow-xl max-w-4xl w-full max-h-[90vh] overflow-y-auto p-6"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between gap-3 mb-5">
              <div className="min-w-0">
                <h2 id="pkg-view-title" className="text-lg font-bold text-gray-900 dark:text-white truncate">{snapName}</h2>
                <code className="text-xs text-gray-500 dark:text-gray-400">{plan.slug}</code>
                {orderMeta?.plan_id ? (
                  <p className="text-[11px] text-gray-400 mt-1 font-mono truncate">Package id {orderMeta.plan_id}</p>
                ) : null}
              </div>
              <button
                type="button"
                onClick={() => setPackageViewOpen(false)}
                className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-500 shrink-0"
                aria-label="Close"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="text-sm space-y-4">
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 bg-gray-50/50 dark:bg-gray-900/30 p-4 space-y-2">
                  <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Pricing (this subscription)</p>
                  <p>
                    Catalog <strong className="tabular-nums text-gray-900 dark:text-white">${Number(plan.price_monthly).toFixed(2)}</strong>/mo
                  </p>
                  {typeof snap?.list_price_monthly === 'number' ? (
                    <p className="text-gray-600 dark:text-gray-400">
                      Snapshot list: <span className="font-mono font-semibold">${Number(snap.list_price_monthly).toFixed(2)}</span>/mo
                    </p>
                  ) : null}
                  {typeof snap?.price_monthly === 'number' ? (
                    <p className="text-gray-600 dark:text-gray-400">
                      Snapshot effective: <span className="font-mono font-semibold">${Number(snap.price_monthly).toFixed(2)}</span>/mo
                    </p>
                  ) : null}
                  <p className="text-gray-600 dark:text-gray-400 text-xs">
                    Billing every <strong>{billingMonths}</strong> month{billingMonths === 1 ? '' : 's'} per invoice
                  </p>
                  {totals ? (
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      Cycle (snapshot): list ${totals.cycle_list_total.toFixed(2)} → effective ${totals.cycle_effective_total.toFixed(2)}{' '}
                      {totals.cycle_discount_total > 0 ? `(−$${totals.cycle_discount_total.toFixed(2)})` : ''}
                    </p>
                  ) : null}
                </div>
                <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 bg-gray-50/50 dark:bg-gray-900/30 p-4">
                  <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider mb-2">Promotions (purchase &amp; billing)</p>
                  {allPromoLines.length > 0 ? (
                    <ul className="space-y-1.5 text-gray-800 dark:text-gray-200 text-sm list-disc pl-4">
                      {allPromoLines.map((line, i) => (
                        <li key={`pv-${i}`}>{line}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-gray-400 text-sm">No package or invoice discounts recorded.</p>
                  )}
                </div>
              </div>

              <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 p-4">
                <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider mb-3">Features on plan</p>
                {(() => {
                  const catalogKeys = new Set(FEATURES_CATALOG.map((f) => f.key));
                  const keys = plan.features || [];
                  const known = keys.filter((k) => catalogKeys.has(k));
                  const unknown = keys.filter((k) => !catalogKeys.has(k));
                  const byCategory = FEATURE_CATEGORY_ORDER.map((cat) => ({
                    cat,
                    items: FEATURES_CATALOG.filter((f) => f.category === cat && known.includes(f.key)),
                  })).filter((g) => g.items.length > 0);
                  return (
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                      {byCategory.map(({ cat, items }) => (
                        <div key={cat} className="rounded-lg border border-amber-200/40 dark:border-amber-800/30 bg-amber-50/20 dark:bg-amber-950/10 p-3">
                          <p className="text-[10px] font-semibold text-amber-800 dark:text-amber-300 uppercase tracking-wide">{cat}</p>
                          <div className="flex flex-wrap gap-1 mt-2">
                            {items.map((f) => (
                              <span key={f.key} className="text-xs bg-white/80 dark:bg-gray-800/80 text-amber-900 dark:text-amber-200 px-2 py-0.5 rounded-md border border-amber-100 dark:border-amber-900/40">
                                {f.label}
                              </span>
                            ))}
                          </div>
                        </div>
                      ))}
                      {unknown.length > 0 && (
                        <div className="rounded-lg border border-gray-200 dark:border-gray-600 p-3 sm:col-span-2 lg:col-span-3">
                          <p className="text-[10px] font-semibold text-gray-500 uppercase mb-2">Other keys</p>
                          <div className="flex flex-wrap gap-1">
                            {unknown.map((k) => (
                              <span key={k} className="text-xs font-mono bg-gray-100 dark:bg-gray-700 px-2 py-0.5 rounded">{k}</span>
                            ))}
                          </div>
                        </div>
                      )}
                      {known.length === 0 && unknown.length === 0 && (
                        <p className="text-gray-400 italic sm:col-span-2 lg:col-span-3">No features listed on this plan.</p>
                      )}
                    </div>
                  );
                })()}
              </div>

              {Object.keys(featureLimits).length > 0 && (
                <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 p-4">
                  <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider mb-3">Per-feature limits (merged)</p>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                    {Object.entries(featureLimits).map(([fk, lim]) => {
                      const label = FEATURES_CATALOG.find((f) => f.key === fk)?.label || fk;
                      return (
                        <div
                          key={fk}
                          className="flex items-baseline justify-between gap-2 rounded-lg border border-gray-100 dark:border-gray-700 bg-gray-50/40 dark:bg-gray-900/20 px-3 py-2 text-xs text-gray-700 dark:text-gray-300"
                        >
                          <span className="font-medium text-gray-800 dark:text-gray-200 min-w-0">{label}</span>
                          <span className="tabular-nums text-gray-600 dark:text-gray-400 shrink-0">
                            {lim.value > 0 ? `${lim.value.toLocaleString()} ${lim.unit}/mo` : 'Unlimited'}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {purchasedLinesMerged.length > 0 && (
                <div className="rounded-xl border border-gray-200/80 dark:border-gray-600/80 overflow-hidden">
                  <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider px-4 pt-4 pb-2">Purchased line items</p>
                  <div className="overflow-x-auto px-2 pb-3">
                    <table className="w-full text-xs">
                      <thead>
                        <tr className="text-left text-[10px] font-semibold uppercase tracking-wide text-gray-400 border-b border-gray-100 dark:border-gray-700/60">
                          <th className="py-2 pl-2 pr-2">Property</th>
                          <th className="py-2 pr-2">Mode</th>
                          <th className="py-2 pr-2 text-right">Cost</th>
                          <th className="py-2 pr-2 text-right">Sell</th>
                          <th className="py-2 pr-2 text-right">Limit</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100 dark:divide-gray-700/60">
                        {purchasedLinesMerged.map((li) => (
                          <tr key={li.feature_key}>
                            <td className="py-2 pl-2 pr-2 font-medium text-gray-900 dark:text-gray-100">{li.label || catalogLabel(li.feature_key)}</td>
                            <td className="py-2 pr-2 font-mono text-gray-600 dark:text-gray-400">{li.price_unit || '—'}</td>
                            <td className="py-2 pr-2 text-right font-mono tabular-nums">${Number(li.line_price ?? 0).toFixed(2)}</td>
                            <td className="py-2 pr-2 text-right font-mono tabular-nums text-emerald-700 dark:text-emerald-400">${Number(li.sell_price ?? li.line_price ?? 0).toFixed(2)}</td>
                            <td className="py-2 pr-2 text-right font-mono tabular-nums">{(li.data_limit != null && li.data_limit > 0) ? li.data_limit : '—'}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-gray-100 dark:border-gray-700">
                <Link
                  to="/admin/packages"
                  className="text-sm text-amber-600 dark:text-amber-400 hover:underline"
                  onClick={() => setPackageViewOpen(false)}
                >
                  Manage packages
                </Link>
                <button type="button" onClick={() => setPackageViewOpen(false)} className="btn-secondary text-sm">
                  Close
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
