import { useCallback, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useParams, Link, useLocation, useSearchParams } from 'react-router-dom';
import {
  ArrowLeft, CreditCard, Phone,
  PhoneIncoming, CheckCircle, Package,
  MapPin, User, Mail, BadgeCheck, ReceiptText, ExternalLink, Users,
  Calculator, Tag, Eye, X, Wallet, Building2, Banknote,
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
  limitBarValues,
} from './adminPlanUsageHelpers';
import {
  CATEGORY_ICONS,
  FEATURES_CATALOG,
  FEATURE_CATEGORY_ORDER,
  sortFeatureCategories,
} from './AdminPackages';
import { getCountryDisplayName } from '../../utils/countryOptions';
import AdminAddonOrderPanel from './AdminAddonOrderPanel';

/** Same set as admin Payment list / AdminPaymentLogs filters. */
const ORDER_PAYMENT_STATUS_OPTIONS = [
  'Paid', 'UnPaid', 'Pending', 'Authorized', 'Refunded',
  'Paid Manually', 'Cancelled', 'Cash Refund', 'Partial Refund',
] as const;

interface OrderTransactionStripeIds {
  customer_id?: string | null;
  subscription_id?: string | null;
  invoice_id?: string | null;
  charge_id?: string | null;
  payment_intent_id?: string | null;
  refund_id?: string | null;
  balance_transaction_id?: string | null;
  receipt_url?: string | null;
  hosted_invoice_url?: string | null;
  failure_reason?: string | null;
}

interface OrderTransactionRow {
  kind: string;
  transaction_type: string;
  order_id: string;
  amount: number;
  currency: string;
  order_placed_at: string | null;
  transaction_id: string | null;
  transaction_date: string | null;
  status: string;
  stripe: OrderTransactionStripeIds;
}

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
      /** Admin-facing payment label (includes refund detection). */
      payment_status?: string | null;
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
      /** Normalised label (Paid / Refunded / …) when server computed from refunds. */
      last_invoice_payment_status?: string | null;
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
  };
  /** Admin-entered order payment status log (separate from Stripe activity table). */
  order_status_history?: {
    id: string;
    date_added: string | null;
    payment_status: string;
    comment: string;
    admin_email?: string | null;
  }[];
  /** Stripe-backed invoice + refund rows for the Transactions tab. */
  order_transactions?: {
    stripe_available?: boolean;
    error?: string | null;
    rows: OrderTransactionRow[];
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

/** One row for the subscription detail Log/history table (admin wireframe). */
export type LogHistoryTableRow = {
  id: string;
  orderId: string;
  packageName: string;
  totalAmount: string;
  capturedAmount: string;
  status: string;
  billingMode: string;
  stripeApi: string;
  stripeApiPath: string;
  ourApiPath: string;
  dateLabel: string;
  requestPreview: string;
  responsePreview: string;
  actualLog: string;
  requestFull: string;
  responseFull: string;
};

type PaymentActivityLogRow = NonNullable<NonNullable<SubDetail['order_logs']>['payment_activity_logs']>[number];

function jsonPreview(value: unknown, max: number): string {
  if (value == null) return '—';
  try {
    const s = typeof value === 'string' ? value : JSON.stringify(value);
    if (s.length <= max) return s;
    return `${s.slice(0, max - 1)}…`;
  } catch {
    return String(value).slice(0, max);
  }
}

function jsonFull(value: unknown): string {
  if (value == null) return '';
  try {
    return typeof value === 'string' ? value : JSON.stringify(value, null, 0);
  } catch {
    return String(value);
  }
}

/** Stripe webhook envelope: `{ type, data: { object } }`. */
function stripeWebhookObject(body: unknown): Record<string, unknown> | null {
  if (!body || typeof body !== 'object') return null;
  const b = body as Record<string, unknown>;
  if (typeof b.type !== 'string') return null;
  const data = b.data;
  if (!data || typeof data !== 'object') return null;
  const obj = (data as Record<string, unknown>).object;
  if (obj && typeof obj === 'object') return obj as Record<string, unknown>;
  return null;
}

function currencyFromObject(obj: Record<string, unknown>): string {
  const c = obj.currency;
  return typeof c === 'string' && c.length ? c.toUpperCase() : 'USD';
}

/** Read Stripe-style amounts in minor units (cents) → major. */
function amountsFromStripeObject(obj: Record<string, unknown>): { total: number | null; captured: number | null; cur: string } {
  const cur = currencyFromObject(obj);
  const cents = (k: string): number | undefined => {
    const v = obj[k];
    return typeof v === 'number' && Number.isFinite(v) ? v : undefined;
  };
  let total: number | null = null;
  const tCandidates = ['amount_total', 'total', 'amount_due', 'amount'];
  for (const k of tCandidates) {
    const c = cents(k);
    if (c != null && c > 0) {
      total = c / 100;
      break;
    }
  }
  let captured: number | null = null;
  for (const k of ['amount_paid', 'amount_received', 'amount_captured']) {
    const c = cents(k);
    if (c != null && c >= 0) {
      captured = c / 100;
      break;
    }
  }
  return { total, captured, cur: cur };
}

function amountsFromPlainPayload(body: unknown): { total: number | null; captured: number | null; cur: string } {
  if (!body || typeof body !== 'object') return { total: null, captured: null, cur: 'USD' };
  const o = body as Record<string, unknown>;
  const cur = typeof o.currency === 'string' ? o.currency.toUpperCase() : 'USD';
  const pick = (k: string): number | null => {
    const v = o[k];
    if (typeof v === 'number' && Number.isFinite(v)) return v;
    return null;
  };
  const total = pick('amount_total') ?? pick('amount') ?? pick('total');
  const captured = pick('amount_paid') ?? pick('amount_received');
  return { total, captured, cur };
}

/**
 * Stripe Checkout Session (or our verify/create echo) uses minor units for amount_* when currency is present.
 */
function amountsFromStripeSessionLike(body: unknown): { total: number | null; captured: number | null; cur: string } | null {
  if (!body || typeof body !== 'object') return null;
  const o = body as Record<string, unknown>;
  const hasStripeMoney =
    typeof o.amount_total === 'number'
    || typeof o.amount_subtotal === 'number'
    || typeof o.amount_paid === 'number';
  if (!hasStripeMoney) return null;
  const cur = typeof o.currency === 'string' && o.currency.length ? o.currency.toUpperCase() : 'USD';
  const minor = (k: string): number | undefined => {
    const v = o[k];
    return typeof v === 'number' && Number.isFinite(v) ? v : undefined;
  };
  const at = minor('amount_total') ?? minor('amount_subtotal');
  const ap = minor('amount_paid');
  const total = at != null && at > 0 ? at / 100 : null;
  let captured: number | null = ap != null && ap >= 0 ? ap / 100 : null;
  if (captured == null && total != null) {
    const ps = String(o.payment_status || '').toLowerCase();
    if (ps === 'paid' || ps === 'no_payment_required') captured = total;
  }
  if (total == null && captured == null) return null;
  return { total, captured, cur };
}

/** POST /billing/create-checkout logs `stripe_request.unit_amount_cents` (cycle total, USD). */
function amountsFromCreateCheckoutRequest(body: unknown): { total: number | null; captured: number | null; cur: string } | null {
  if (!body || typeof body !== 'object') return null;
  const sr = (body as Record<string, unknown>).stripe_request;
  if (!sr || typeof sr !== 'object') return null;
  const cents = (sr as Record<string, unknown>).unit_amount_cents;
  if (typeof cents !== 'number' || !Number.isFinite(cents) || cents <= 0) return null;
  return { total: cents / 100, captured: null, cur: 'USD' };
}

function amountsForActivityLog(row: PaymentActivityLogRow): { total: number | null; captured: number | null; cur: string } {
  const nested = stripeWebhookObject(row.request_body);
  if (nested) {
    const m = amountsFromStripeObject(nested);
    return { total: m.total, captured: m.captured, cur: m.cur };
  }
  const res = row.response_body;
  const req = row.request_body;
  const fromSessionRes = amountsFromStripeSessionLike(res);
  if (fromSessionRes && (fromSessionRes.total != null || fromSessionRes.captured != null)) {
    return fromSessionRes;
  }
  const fromSessionReq = amountsFromStripeSessionLike(req);
  if (fromSessionReq && (fromSessionReq.total != null || fromSessionReq.captured != null)) {
    return fromSessionReq;
  }
  const fromCreate = amountsFromCreateCheckoutRequest(req);
  if (fromCreate && fromCreate.total != null) {
    const again = amountsFromStripeSessionLike(res);
    const cap = again?.captured ?? again?.total ?? fromCreate.captured;
    return { total: fromCreate.total, captured: cap, cur: fromCreate.cur };
  }
  const moneyPlain = amountsFromPlainPayload(req);
  const moneyPlainResp = amountsFromPlainPayload(res);
  const cur =
    moneyPlain.total != null || moneyPlain.captured != null ? moneyPlain.cur : moneyPlainResp.cur;
  return {
    total: moneyPlain.total ?? moneyPlainResp.total,
    captured: moneyPlain.captured ?? moneyPlainResp.captured,
    cur,
  };
}

/** Stripe / journey payloads often carry `plan: free` after cancel or for unrelated events — hide it in admin log UI. */
function sanitizePackageLabel(raw: string): string | null {
  const t = raw.trim();
  if (!t) return null;
  if (t.toLowerCase() === 'free') return null;
  return t;
}

function firstNonFreePackageLabel(...candidates: (string | undefined | null)[]): string {
  for (const c of candidates) {
    const s = sanitizePackageLabel(String(c ?? ''));
    if (s) return s;
  }
  return '—';
}

function packageNameFromLog(row: PaymentActivityLogRow, fallback: string): string {
  const nested = stripeWebhookObject(row.request_body);
  if (nested) {
    const meta = nested.metadata;
    if (meta && typeof meta === 'object') {
      const m = meta as Record<string, unknown>;
      const plan = sanitizePackageLabel(String(m.plan || m.plan_slug || ''));
      if (plan) return plan;
    }
    const lineItems = (nested.lines as { data?: unknown[] } | undefined)?.data;
    if (Array.isArray(lineItems) && lineItems[0] && typeof lineItems[0] === 'object') {
      const li = lineItems[0] as Record<string, unknown>;
      const desc = li.description;
      if (typeof desc === 'string' && desc.trim()) {
        const d = sanitizePackageLabel(desc.trim());
        if (d) return d.slice(0, 120);
      }
    }
  }
  const req = row.request_body;
  if (req && typeof req === 'object') {
    const r = req as Record<string, unknown>;
    const slug = sanitizePackageLabel(String(r.plan_slug || r.plan || ''));
    if (slug) return slug;
  }
  return sanitizePackageLabel(fallback) || '—';
}

function orderIdFromLog(row: PaymentActivityLogRow, defaultOrderId: string): string {
  const nested = stripeWebhookObject(row.request_body);
  if (nested) {
    for (const k of ['id', 'subscription', 'invoice']) {
      const v = nested[k];
      if (typeof v === 'string' && v.length > 4) return v;
    }
  }
  const req = row.request_body;
  if (req && typeof req === 'object') {
    const r = req as Record<string, unknown>;
    if (typeof r.session_id === 'string') return r.session_id;
  }
  return defaultOrderId || '—';
}

function statusLabelFromLog(row: PaymentActivityLogRow): string {
  if (row.error_message) return 'Error';
  if (row.http_status != null && row.http_status >= 400) return 'Failed';
  const et = (row.stripe_event_type || '').toLowerCase();
  const hp = (row.http_path || '').toLowerCase();

  if (et === 'payment_intent.processing') return 'Processing';
  if (et === 'payment_intent.requires_action') return 'Action required';
  if (et === 'payment_intent.amount_capturable_updated') return 'Authorizing';
  if (et === 'charge.pending') return 'Pending (charge)';
  if (et === 'checkout.session.async_payment_processing') return 'Processing (async)';
  if (et === 'checkout.session.async_payment_succeeded') return 'Paid (async)';
  if (et === 'checkout.session.async_payment_failed') return 'Failed (async)';

  if (et === 'checkout.session.completed') {
    const obj = stripeWebhookObject(row.request_body);
    const ps = String(obj?.payment_status || '').toLowerCase();
    if (ps === 'unpaid') return 'Unpaid';
    if (ps === 'paid' || ps === 'no_payment_required') return 'Paid';
  }
  if (et === 'refund.created' || et === 'charge.refunded') return 'Refunded';
  if (et.includes('succeeded') || et.includes('async_payment_succeeded')) return 'Paid';
  if (et.includes('failed') || et.includes('payment_failed') || et.includes('async_payment_failed')) return 'Failed';
  if (et.includes('expired')) return 'Expired';
  if (et.includes('deleted') || et.includes('canceled') || et.includes('voided')) return 'Cancelled';
  if (et.includes('requires_action') || et.includes('action_required')) return 'Action required';
  if (et.includes('processing')) return 'Processing';

  if (row.log_kind === 'checkout_journey') {
    // Always resolve step label first so new server-side steps don't bleed into
    // generic payment_status checks (e.g. session_retrieved has paid in response
    // but it is NOT a payment confirmation — it is just a data retrieve).
    const req = row.request_body;
    const step = req && typeof req === 'object'
      ? String((req as Record<string, unknown>).step || '').toLowerCase()
      : '';

    // New server-side journey steps
    if (step === 'verifying') return 'Verifying';
    if (step === 'session_retrieved') return 'Session retrieved';
    if (step === 'package_assigned') return 'Package assigned';
    if (step === 'webhook_received') return 'Webhook received';
    if (step === 'paid') return 'Paid (webhook)';
    if (step === 'redirecting_to_success') return 'Redirecting';

    if (hp.includes('verify-checkout-session')) {
      if (row.http_status != null && row.http_status >= 400) return 'Rejected';
      const rb = row.response_body;
      if (rb && typeof rb === 'object') {
        const r = rb as Record<string, unknown>;
        const ps = String(r.payment_status || '').toLowerCase();
        const st = String(r.status || '').toLowerCase();
        if (ps === 'paid' && st === 'complete') return 'Paid';
        if (ps === 'unpaid' && st === 'open') return 'Awaiting payment';
        if (st === 'expired') return 'Expired';
        if (ps === 'no_payment_required') return 'Paid';
      }
      return 'Verified';
    }
    if (hp.includes('create-checkout')) {
      const rb = row.response_body;
      if (rb && typeof rb === 'object') {
        const r = rb as Record<string, unknown>;
        const ps = String(r.payment_status || '').toLowerCase();
        const st = String(r.status || '').toLowerCase();
        if (ps === 'unpaid' && (st === 'open' || st === '')) return 'Awaiting payment';
        if (ps === 'paid') return 'Paid';
      }
      return 'Session created';
    }
    // Frontend-sent journey steps
    if (step === 'checkout_opened') return 'Checkout opened';
    if (step === 'going_to_stripe') return 'Paying on Stripe';
    if (step === 'stripe_returned_success') return 'Returned from Stripe';
    if (step === 'stripe_returned_cancel') return 'Returned (canceled)';
    if (step === 'billing_period_changed') return 'Billing changed';
    if (step === 'promo_applied') return 'Promo applied';
    if (step === 'checkout_abandoned_hint') return 'Left checkout?';
    if (step === 'subscribe_started') return 'Card submitted';
    if (step === 'subscribe_failed') return 'Card declined';
    if (step === 'subscribe_requires_action') return '3DS required';
    return 'Checkout';
  }
  if (row.log_kind === 'payment_leave') return 'Closed';
  if (row.log_kind === 'payment_declined') return 'Declined';
  if (row.log_kind === 'payment_success') return 'Paid';
  return 'OK';
}

function billingModeFromLog(row: PaymentActivityLogRow): string {
  if (row.stripe_event_type) return 'Stripe webhook';
  const hp = (row.http_path || '').toLowerCase();
  if (hp.includes('checkout-journey')) return 'Stripe (checkout)';
  if (hp.includes('webhook')) return 'Stripe webhook';
  if (row.log_kind === 'billing_api') return 'Stripe (API)';
  return 'Stripe';
}

type StripeApiInfo = { api: string; stripePath: string; ourPath: string };

function stripeApiFromLog(row: PaymentActivityLogRow): StripeApiInfo {
  // 1. Webhook events
  if (row.stripe_event_type) {
    return {
      api: `webhook: ${row.stripe_event_type}`,
      stripePath: 'POST /billing/webhook (received from Stripe)',
      ourPath: 'POST /billing/webhook',
    };
  }

  // 2. Fields embedded in request_body by backend
  const rb = row.request_body;
  if (rb && typeof rb === 'object') {
    const r = rb as Record<string, unknown>;
    const api = typeof r.stripe_api === 'string' ? r.stripe_api.trim() : '';
    const stripePath = typeof r.stripe_api_path === 'string' ? r.stripe_api_path.trim() : '';
    const ourPath = typeof r.our_api_path === 'string' ? r.our_api_path.trim() : '';
    if (api) return { api, stripePath: stripePath || 'none', ourPath: ourPath || (row.http_path || '—') };
  }

  // 3. Fallback: derive from http_path
  const hp = (row.http_path || '').toLowerCase();
  if (hp.includes('create-checkout'))  return { api: 'stripe.checkout.Session.create',        stripePath: 'POST https://api.stripe.com/v1/checkout/sessions',        ourPath: 'POST /billing/create-checkout' };
  if (hp.includes('verify-checkout'))  return { api: 'stripe.checkout.Session.retrieve',       stripePath: 'GET https://api.stripe.com/v1/checkout/sessions/:id',      ourPath: 'POST /billing/verify-checkout-session' };
  if (hp.includes('/subscribe'))       return { api: 'stripe.Subscription.create',             stripePath: 'POST https://api.stripe.com/v1/subscriptions',             ourPath: 'POST /billing/subscribe' };
  if (hp.includes('setup-intent'))     return { api: 'stripe.SetupIntent.create',              stripePath: 'POST https://api.stripe.com/v1/setup_intents',             ourPath: 'POST /billing/setup-intent' };
  if (hp.includes('portal'))           return { api: 'stripe.billing_portal.Session.create',   stripePath: 'POST https://api.stripe.com/v1/billing_portal/sessions',   ourPath: 'POST /billing/portal' };
  if (hp.includes('auto-renewal'))     return { api: 'stripe.Subscription.modify',             stripePath: 'POST https://api.stripe.com/v1/subscriptions/:id',         ourPath: 'POST /billing/auto-renewal' };
  if (hp.includes('validate-promo'))   return { api: 'none (internal DB lookup)',               stripePath: 'none',                                                     ourPath: 'POST /billing/validate-promo' };
  if (hp.includes('checkout-journey')) return { api: 'none (client journey step)',              stripePath: 'none',                                                     ourPath: 'POST /billing/checkout-journey' };
  return { api: '—', stripePath: '—', ourPath: row.http_path || '—' };
}

function actualLogCell(row: PaymentActivityLogRow): string {
  const parts = [row.audience_title, row.audience_description, row.summary].filter((x): x is string => !!x && String(x).trim().length > 0);
  if (parts.length) return parts.join(' — ');
  return row.stripe_event_type || row.http_path || '—';
}

function buildLogHistoryRowFromActivity(
  row: PaymentActivityLogRow,
  defaultOrderId: string,
  packageFallback: string,
): LogHistoryTableRow {
  const money = amountsForActivityLog(row);
  const cur = money.cur;
  const totalVal = money.total;
  const capVal = money.captured;
  const fmt = (n: number | null) => (n == null || Number.isNaN(n) ? '—' : `${cur} ${n.toFixed(2)}`);

  const reqFull = jsonFull(row.request_body);
  const resFull = jsonFull(row.response_body);

  return {
    id: row.id,
    orderId: orderIdFromLog(row, defaultOrderId),
    packageName: packageNameFromLog(row, packageFallback),
    totalAmount: fmt(totalVal),
    capturedAmount: fmt(capVal),
    status: statusLabelFromLog(row),
    billingMode: billingModeFromLog(row),
    stripeApi: stripeApiFromLog(row).api,
    stripeApiPath: stripeApiFromLog(row).stripePath,
    ourApiPath: stripeApiFromLog(row).ourPath,
    dateLabel: row.created_at ? new Date(row.created_at).toLocaleString() : '—',
    requestPreview: jsonPreview(row.request_body, 100),
    responsePreview: jsonPreview(row.response_body, 100),
    actualLog: actualLogCell(row),
    requestFull: reqFull,
    responseFull: resFull,
  };
}

function buildLogHistoryRowsFromGateway(
  rows: NonNullable<NonNullable<SubDetail['order_logs']>['gateway_order_logs']>,
  defaultOrderId: string,
): LogHistoryTableRow[] {
  if (!rows?.length) return [];
  return rows.map((g) => ({
    id: g.log_id,
    orderId: g.order_id || defaultOrderId,
    packageName: '—',
    totalAmount: '—',
    capturedAmount: '—',
    status: g.method || '—',
    billingMode: (g.scope || '').toLowerCase().includes('webhook') ? 'Stripe webhook' : 'Stripe (gateway)',
    stripeApi: (g.scope || '').toLowerCase().includes('webhook') ? `webhook: ${g.method || ''}` : (g.method || '—'),
    stripeApiPath: (g.scope || '').toLowerCase().includes('webhook') ? 'POST /billing/webhook (received from Stripe)' : (g.url || '—'),
    ourApiPath: g.url || '—',
    dateLabel: g.date_added ? new Date(g.date_added).toLocaleString() : '—',
    requestPreview: jsonPreview(g.request_data, 100),
    responsePreview: jsonPreview(g.response_data, 100),
    actualLog: [g.scope, g.method, g.url].filter(Boolean).join(' · ') || '—',
    requestFull: String(g.request_data || ''),
    responseFull: String(g.response_data || ''),
  }));
}

type MainTab = 'order' | 'package' | 'client' | 'payment' | 'transactions' | 'discount' | 'totals' | 'logs';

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
  const lastInvStatusLabel = (sd.last_invoice_payment_status || sd.last_invoice_status || '').trim();
  const cvcOk = sd.card_checks?.cvc_check === 'pass';
  const hasLastInvoice =
    sd.last_invoice_amount != null
    || Boolean(sd.last_invoice_url)
    || (typeof sd.last_invoice_date === 'number' && sd.last_invoice_date > 0)
    || Boolean(sd.last_invoice_status)
    || Boolean(sd.last_invoice_payment_status);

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
                  {lastInvStatusLabel ? <StatusBadge status={lastInvStatusLabel} className="!px-2 !py-0.5 !text-[10px]" /> : null}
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
                      {lastInvStatusLabel ? <StatusBadge status={lastInvStatusLabel} className="!px-2 !py-0.5 !text-[10px]" /> : null}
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
  const [searchParams] = useSearchParams();
  const historicalOrderId = searchParams.get('order') ?? undefined;
  const stripeInvoiceId = searchParams.get('invoice') ?? undefined;
  const addonOrderId = searchParams.get('addon_order') ?? undefined;
  const listPath = location.pathname.startsWith('/admin/orders') ? '/admin/orders' : '/admin/subscriptions';
  const isOrdersRoute = location.pathname.startsWith('/admin/orders');
  const [data, setData] = useState<SubDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [mainTab, setMainTab] = useState<MainTab>('order');
  const [orderCategory, setOrderCategory] = useState<string>('');
  const [packageViewOpen, setPackageViewOpen] = useState(false);
  const [historyPaymentStatus, setHistoryPaymentStatus] = useState<string>(ORDER_PAYMENT_STATUS_OPTIONS[0]);
  const [historyComment, setHistoryComment] = useState('');
  const [historySubmitting, setHistorySubmitting] = useState(false);

  const fetchSubscriptionDetail = useCallback((opts?: { background?: boolean }) => {
    if (!id) return Promise.resolve();
    const bg = Boolean(opts?.background);
    if (!bg) {
      setLoadError(null);
      setLoading(true);
    }
    return adminApi
      .getSubscriptionDetail(id, { orderId: historicalOrderId, stripeInvoiceId })
      .then(({ data: d }) => setData(d))
      .catch((err: { response?: { data?: { detail?: string } } }) => {
        const msg = typeof err?.response?.data?.detail === 'string' ? err.response.data.detail : 'Failed to load subscription detail';
        if (bg) {
          toast.error(msg);
        } else {
          setLoadError(msg);
          toast.error('Failed to load subscription detail');
        }
      })
      .finally(() => {
        if (!bg) setLoading(false);
      });
  }, [id, historicalOrderId, stripeInvoiceId]);

  useEffect(() => {
    if (addonOrderId) return;
    void fetchSubscriptionDetail();
  }, [fetchSubscriptionDetail, addonOrderId]);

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

  const logHistoryRows = useMemo((): LogHistoryTableRow[] => {
    if (!data?.order_logs) return [];
    const defaultOrderId = data.order?.order_id || String(data.tenant.id);
    const snap = data.purchased?.snapshot;
    const snapPlanName =
      snap && typeof snap === 'object' ? String((snap as { plan_name?: string }).plan_name || '').trim() : '';
    const pkgFallback = firstNonFreePackageLabel(
      snapPlanName,
      data.order?.package_name,
      data.plan.slug,
      data.plan.name,
    );
    const activity = data.order_logs.payment_activity_logs;
    if (activity?.length) {
      return [...activity]
        .sort((a, b) => {
          const ta = a.created_at ? new Date(a.created_at).getTime() : 0;
          const tb = b.created_at ? new Date(b.created_at).getTime() : 0;
          return tb - ta;
        })
        .map((row) => buildLogHistoryRowFromActivity(row, defaultOrderId, pkgFallback));
    }
    const gw = data.order_logs.gateway_order_logs;
    if (gw?.length) {
      return buildLogHistoryRowsFromGateway(gw, defaultOrderId);
    }
    return [];
  }, [data]);

  if (addonOrderId) {
    return <AdminAddonOrderPanel tenantId={id} addonOrderId={addonOrderId} listPath={listPath} />;
  }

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
    stripe_subscription,
    order_transactions: orderTransactions,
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
        {tabBtn('transactions', 'Transactions')}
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
            <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30">
              <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Order status</h2>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                Manual payment status notes. Newest first.
              </p>
            </div>
            <div className="p-4 overflow-x-auto">
              {!data.order_status_history?.length ? (
                <p className="text-sm text-gray-500 py-6 text-center">No order status history yet.</p>
              ) : (
                <table className="w-full text-left text-sm border-collapse min-w-[520px]">
                  <thead>
                    <tr className="text-[10px] font-bold uppercase tracking-wide text-gray-500 dark:text-gray-400 border-b border-gray-200 dark:border-gray-700 bg-gray-50/80 dark:bg-gray-900/40">
                      <th className="py-2.5 px-3 whitespace-nowrap">Date added</th>
                      <th className="py-2.5 px-3 whitespace-nowrap">Payment status</th>
                      <th className="py-2.5 px-3">Comment</th>
                      <th className="py-2.5 px-3 whitespace-nowrap">Recorded by</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 dark:divide-gray-700/80 text-gray-800 dark:text-gray-200">
                    {data.order_status_history.map((row) => (
                      <tr key={row.id} className="align-top hover:bg-amber-50/40 dark:hover:bg-amber-950/15">
                        <td className="py-2.5 px-3 whitespace-nowrap text-gray-600 dark:text-gray-400 text-xs">
                          {row.date_added ? new Date(row.date_added).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' }) : '—'}
                        </td>
                        <td className="py-2.5 px-3 whitespace-nowrap">
                          <StatusBadge status={row.payment_status} />
                        </td>
                        <td className="py-2.5 px-3 text-xs leading-relaxed whitespace-pre-wrap break-words max-w-xl">
                          {row.comment?.trim() ? row.comment : '—'}
                        </td>
                        <td className="py-2.5 px-3 text-xs text-gray-600 dark:text-gray-400 whitespace-nowrap">
                          {row.admin_email || '—'}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
          </div>

          <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
            <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30">
              <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Amend status</h2>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                Add a row to Order status above.
              </p>
            </div>
            <form
              className="p-6 space-y-4 max-w-xl"
              onSubmit={(e) => {
                e.preventDefault();
                if (!id || historySubmitting) return;
                setHistorySubmitting(true);
                adminApi
                  .addSubscriptionOrderStatusHistory(id, {
                    payment_status: historyPaymentStatus,
                    comment: historyComment,
                  })
                  .then(() => {
                    toast.success('History added');
                    setHistoryComment('');
                    void fetchSubscriptionDetail({ background: true });
                  })
                  .catch((err: { response?: { data?: { detail?: string } } }) => {
                    const msg = typeof err?.response?.data?.detail === 'string' ? err.response.data.detail : 'Failed to add history';
                    toast.error(msg);
                  })
                  .finally(() => setHistorySubmitting(false));
              }}
            >
              <div>
                <label htmlFor="order-payment-status" className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1.5">
                  Order payment status
                </label>
                <select
                  id="order-payment-status"
                  value={historyPaymentStatus}
                  onChange={(e) => setHistoryPaymentStatus(e.target.value)}
                  className="w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-900 text-gray-900 dark:text-white text-sm px-3 py-2"
                >
                  {ORDER_PAYMENT_STATUS_OPTIONS.map((opt) => (
                    <option key={opt} value={opt}>{opt}</option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="order-status-comment" className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1.5">
                  Comment
                </label>
                <textarea
                  id="order-status-comment"
                  value={historyComment}
                  onChange={(e) => setHistoryComment(e.target.value)}
                  rows={4}
                  placeholder="Notes for this status change…"
                  className="w-full rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-900 text-gray-900 dark:text-white text-sm px-3 py-2 resize-y min-h-[5rem]"
                />
              </div>
              <button
                type="submit"
                disabled={historySubmitting}
                className="inline-flex items-center justify-center rounded-lg bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white text-sm font-medium px-4 py-2.5 transition"
              >
                {historySubmitting ? 'Saving…' : 'Add history'}
              </button>
            </form>
          </div>

          <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
            <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30">
              <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Billing &amp; Stripe events</h2>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                Payment and checkout events for this order (Stripe webhooks, billing API, checkout steps). Amounts come from Stripe payloads when present.
              </p>
            </div>
            <div className="p-4 overflow-x-auto">
              {logHistoryRows.length === 0 ? (
                <p className="text-sm text-gray-500 py-10 text-center">No log rows for this tenant yet.</p>
              ) : (
                <table className="w-full text-left text-xs min-w-[1100px] border-collapse">
                  <thead>
                    <tr className="text-[10px] font-bold uppercase tracking-wide text-gray-500 dark:text-gray-400 border-b border-gray-200 dark:border-gray-700 bg-gray-50/80 dark:bg-gray-900/40">
                      <th className="py-2.5 px-2 whitespace-nowrap">Order id</th>
                      <th className="py-2.5 px-2 whitespace-nowrap">Package name</th>
                      <th className="py-2.5 px-2 text-right whitespace-nowrap">Total amount</th>
                      <th className="py-2.5 px-2 text-right whitespace-nowrap">Captured amount</th>
                      <th className="py-2.5 px-2 whitespace-nowrap">Status</th>
                      <th className="py-2.5 px-2 whitespace-nowrap">Date</th>
                      <th className="py-2.5 px-2 min-w-[7rem] max-w-[10rem]">Request data</th>
                      <th className="py-2.5 px-2 min-w-[7rem] max-w-[10rem]">Response data</th>
                      <th className="py-2.5 px-2 min-w-[12rem]">Actual log</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 dark:divide-gray-700/80 text-gray-800 dark:text-gray-200">
                    {logHistoryRows.map((r) => (
                      <tr key={r.id} className="align-top hover:bg-amber-50/40 dark:hover:bg-amber-950/15">
                        <td className="py-2 px-2 font-mono text-[10px] max-w-[9rem] truncate" title={r.orderId}>
                          {r.orderId}
                        </td>
                        <td className="py-2 px-2 max-w-[8rem] truncate" title={r.packageName}>
                          {r.packageName}
                        </td>
                        <td className="py-2 px-2 text-right font-mono tabular-nums whitespace-nowrap">{r.totalAmount}</td>
                        <td className="py-2 px-2 text-right font-mono tabular-nums whitespace-nowrap">{r.capturedAmount}</td>
                        <td className="py-2 px-2 whitespace-nowrap">
                          <span className="inline-flex rounded-full bg-gray-100 dark:bg-gray-700/80 px-2 py-0.5 text-[10px] font-semibold text-gray-700 dark:text-gray-200">
                            {r.status}
              </span>
                        </td>
                        <td className="py-2 px-2 whitespace-nowrap text-gray-600 dark:text-gray-400">{r.dateLabel}</td>
                        <td className="py-2 px-2 font-mono text-[10px] text-gray-600 dark:text-gray-400 max-w-[10rem] break-all" title={r.requestFull}>
                          {r.requestPreview}
                        </td>
                        <td className="py-2 px-2 font-mono text-[10px] text-gray-600 dark:text-gray-400 max-w-[10rem] break-all" title={r.responseFull}>
                          {r.responsePreview}
                        </td>
                        <td className="py-2 px-2 text-[11px] leading-snug text-gray-700 dark:text-gray-300 max-w-[18rem]">{r.actualLog}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              )}
            </div>
            </div>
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

      {mainTab === 'transactions' && (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30">
            <h2 className="text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
              <Banknote className="w-4 h-4 text-amber-600 shrink-0" />
              Transactions
            </h2>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 max-w-3xl">
              Stripe invoices for this subscription (when linked) plus refund records on this customer&apos;s charges.
              Amounts match Stripe capture/refund; status includes Paid, Partial Refund, and Refunded where detected.
            </p>
            {orderTransactions?.error ? (
              <p className="text-xs text-amber-800 dark:text-amber-200 mt-2">{orderTransactions.error}</p>
            ) : null}
            {orderTransactions && orderTransactions.stripe_available === false && !orderTransactions.error ? (
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-2">Stripe is not configured — no rows loaded.</p>
            ) : null}
          </div>
          <div className="overflow-x-auto">
            {!orderTransactions?.rows?.length ? (
              <p className="px-6 py-10 text-center text-sm text-gray-500 dark:text-gray-400">
                No transactions returned. If this tenant has no Stripe customer id, connect billing first.
              </p>
            ) : (
              <table className="w-full text-left text-xs border-collapse min-w-[1180px]">
                <thead className="bg-gray-50 dark:bg-gray-900/40 text-[10px] uppercase tracking-wide text-gray-500">
                  <tr>
                    <th className="py-2.5 px-3 whitespace-nowrap">Order</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Type</th>
                    <th className="py-2.5 px-3 text-right whitespace-nowrap">Amount</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Cur</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Placed</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Transaction id</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Transaction date</th>
                    <th className="py-2.5 px-3 whitespace-nowrap">Status</th>
                    <th className="py-2.5 px-3 min-w-[320px]">Stripe references</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-700/80">
                  {orderTransactions.rows.map((row, idx) => {
                    const st = (row.status || '').toLowerCase();
                    const badgeClass =
                      st === 'paid' || st === 'paid manually'
                        ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200'
                        : st.includes('partial')
                          ? 'bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200'
                          : st.includes('refund')
                            ? 'bg-slate-200 text-slate-800 dark:bg-gray-600 dark:text-gray-100'
                            : st === 'failed'
                              ? 'bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-200'
                              : st === 'pending' || st === 'authorized'
                                ? 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-200'
                                : 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-200';
                    const refs: { k: string; v: string }[] = [];
                    const s = row.stripe || {};
                    if (s.customer_id) refs.push({ k: 'Customer', v: s.customer_id });
                    if (s.subscription_id) refs.push({ k: 'Subscription', v: s.subscription_id });
                    if (s.invoice_id) refs.push({ k: 'Invoice', v: s.invoice_id });
                    if (s.charge_id) refs.push({ k: 'Charge', v: s.charge_id });
                    if (s.payment_intent_id) refs.push({ k: 'PaymentIntent', v: s.payment_intent_id });
                    if (s.refund_id) refs.push({ k: 'Refund', v: s.refund_id });
                    if (s.balance_transaction_id) refs.push({ k: 'Balance txn', v: s.balance_transaction_id });
                    const placed = row.order_placed_at ? new Date(row.order_placed_at).toLocaleString() : '—';
                    const txd = row.transaction_date ? new Date(row.transaction_date).toLocaleString() : '—';
                    return (
                      <tr key={`${row.transaction_id || idx}-${row.kind}`} className="align-top hover:bg-gray-50/80 dark:hover:bg-gray-900/20">
                        <td className="py-2 px-3 font-mono text-[11px] text-gray-800 dark:text-gray-200 whitespace-nowrap">{row.order_id}</td>
                        <td className="py-2 px-3 text-gray-700 dark:text-gray-300 whitespace-nowrap">{row.transaction_type}</td>
                        <td className="py-2 px-3 text-right font-mono tabular-nums text-gray-900 dark:text-white whitespace-nowrap">
                          {typeof row.amount === 'number' ? row.amount.toFixed(2) : '—'}
                        </td>
                        <td className="py-2 px-3 text-gray-600 dark:text-gray-400 whitespace-nowrap">{row.currency || 'USD'}</td>
                        <td className="py-2 px-3 text-gray-600 dark:text-gray-300 whitespace-nowrap">{placed}</td>
                        <td className="py-2 px-3 font-mono text-[11px] text-primary-700 dark:text-primary-300 break-all max-w-[200px]">
                          {row.transaction_id || '—'}
                        </td>
                        <td className="py-2 px-3 text-gray-600 dark:text-gray-300 whitespace-nowrap">{txd}</td>
                        <td className="py-2 px-3 whitespace-nowrap">
                          <span className={`inline-flex rounded-full px-2 py-0.5 text-[10px] font-semibold ${badgeClass}`}>
                            {row.status}
                          </span>
                        </td>
                        <td className="py-2 px-3 text-[10px] text-gray-600 dark:text-gray-400">
                          <ul className="space-y-0.5 font-mono">
                            {refs.map((r) => (
                              <li key={r.k}>
                                <span className="text-gray-400 dark:text-gray-500">{r.k}: </span>
                                {r.v}
                              </li>
                            ))}
                            {s.hosted_invoice_url ? (
                              <li>
                                <a
                                  href={s.hosted_invoice_url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-primary-600 hover:underline inline-flex items-center gap-0.5"
                                >
                                  Hosted invoice <ExternalLink className="w-3 h-3" />
                                </a>
                              </li>
                            ) : null}
                            {s.receipt_url ? (
                              <li>
                                <a href={s.receipt_url} target="_blank" rel="noopener noreferrer" className="text-primary-600 hover:underline inline-flex items-center gap-0.5">
                                  Receipt <ExternalLink className="w-3 h-3" />
                                </a>
                              </li>
                            ) : null}
                            {s.failure_reason ? (
                              <li className="text-red-600 dark:text-red-300">Reason: {String(s.failure_reason)}</li>
                            ) : null}
                          </ul>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}

      {!isOrdersRoute && plan.features.length > 0 && (
        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden">
          <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4">
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Live plan — feature usage</h3>
            <p className="text-xs text-gray-500 dark:text-gray-400">Billing month {current_usage.month}</p>
          </div>
          <div className="overflow-hidden divide-y divide-gray-200/70 dark:divide-gray-700/80">
            {plan.features.map((f, i) => {
              const metrics = limitUsedMetrics(
                f,
                featureLimits,
                purchasedLinesMerged,
                current_usage,
                planCap,
              );
              const { limit, used } = metrics;
              const barVals = limitBarValues(metrics);
              const showBar = barVals != null;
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
                    {showBar && barVals ? <FeatureLimitBar used={barVals.used} limit={barVals.limit} /> : null}
                  </div>
                </div>
              );
            })}
          </div>
          <p className="px-6 py-3 text-center text-[11px] leading-relaxed text-gray-400 dark:text-gray-500 border-t border-gray-100 dark:border-gray-700/80">
            “Used” is this entitlement period’s total. Per-minute voice is billable seconds (short calls may bill a minimum block).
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
