import { useEffect, useState, useMemo, useRef } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import {
  loadStripe, type Stripe as StripeType,
} from '@stripe/stripe-js';
import {
  Elements,
  CardNumberElement,
  CardExpiryElement,
  CardCvcElement,
  useStripe,
  useElements,
} from '@stripe/react-stripe-js';
import {
  Package, Shield, Check, Loader2, Tag, Lock,
  CreditCard, ArrowLeft, ChevronDown, Sparkles,
} from 'lucide-react';
import { billingApi } from '../services/api';
import { useAuthStore } from '../store/authStore';
import PlanFeaturesCategoryPanel from '../components/billing/PlanFeaturesCategoryPanel';
import PlanPeriodPriceBreakdown from '../components/billing/PlanPeriodPriceBreakdown';
import toast from 'react-hot-toast';

/* ── Types ──────────────────────────────────────────────── */

interface PlanPromotion {
  id: string;
  name: string;
  description?: string | null;
  promo_price_monthly?: number | null;
  regular_price_monthly?: number;
}

interface PlanDisplay {
  id: string;
  name: string;
  price_monthly: number;
  billing_period_months?: number;
  /** Per-period monthly amounts from admin (keys "1","3","9","12") after promos + billing-period rules */
  period_prices?: Record<string, number>;
  /** List $/mo before promo (same keys) */
  period_list_prices?: Record<string, number>;
  /** Which renewal lengths this package sells (from admin package checkboxes). */
  billing_periods_offered?: number[];
  regular_price_monthly?: number;
  calls: number;
  docs: number;
  features: string[];
  feature_limits: Record<string, { value: number; unit: string }>;
  promotions?: PlanPromotion[];
}

const DEFAULT_BILLING_CATALOG = [1, 3, 9, 12];

/** Fire-and-forget: records a plain-language row for admin order Log/history. */
function logCheckoutJourney(payload: Record<string, unknown>) {
  void billingApi.checkoutJourney(payload).catch(() => {});
}

/** Stripe billing lengths available for this plan (filtered by server catalog when provided). */
function periodsOfferedForPlan(plan: PlanDisplay, catalog?: number[]): number[] {
  const allowed = catalog?.length ? new Set<number>(catalog) : new Set<number>(DEFAULT_BILLING_CATALOG);
  const raw = plan.billing_periods_offered;
  if (Array.isArray(raw) && raw.length > 0) {
    const nums = raw.map((n) => Number(n)).filter((n) => allowed.has(n));
    if (nums.length) return [...new Set(nums)].sort((a, b) => a - b);
  }
  return [...allowed].sort((a, b) => a - b);
}

function monthlyForCheckoutPlan(plan: PlanDisplay, months: number): number {
  const pp = plan.period_prices;
  if (pp && typeof pp === 'object' && pp[String(months)] != null) {
    return Number(pp[String(months)]);
  }
  return plan.price_monthly;
}

/** Headline $/mo when no billing length is chosen yet (1‑month row if present, else package default). */
function packageHeadlineMonthly(plan: PlanDisplay): number {
  const pp = plan.period_prices;
  if (pp && typeof pp === 'object' && pp['1'] != null) {
    return Number(pp['1']);
  }
  return plan.price_monthly;
}

/** List (pre–package-promo) $/mo for a billing length; uses `period_list_prices` then `regular_price_monthly`. */
function listMonthlyForCheckoutPlan(plan: PlanDisplay, billingPeriodMonths: number | null): number {
  const m = billingPeriodMonths ?? 1;
  const plp = plan.period_list_prices;
  if (plp && typeof plp === 'object' && plp[String(m)] != null) {
    return Number(plp[String(m)]);
  }
  const reg = plan.regular_price_monthly;
  if (reg != null && reg > 0) {
    return Number(reg);
  }
  return monthlyForCheckoutPlan(plan, m);
}

/** POST /billing/validate-promo (admin coupon + package name codes) */
interface PromoValidationResult {
  valid: boolean;
  /** From POST /billing/validate-promo when valid */
  promo_kind?: 'admin_coupon' | 'package_promotion';
  /** Set when promo_kind is package_promotion — sent to /subscribe and create-checkout for snapshot metadata */
  package_promotion_id?: string;
  promo_name?: string;
  /** Per-month share of coupon savings (admin) or $/mo vs list (package name match) */
  discount_amount?: number;
  /** Dollars off the invoice total after package promotions for this billing length */
  discount_off_cycle?: number;
  /** Admin percent coupons only */
  discount_percent?: number;
  effective_price?: number;
  original_price?: number;
  message?: string;
}

function couponDiscountOffTerm(result: PromoValidationResult | null, billingPeriodMonths: number): number {
  if (!result?.valid) return 0;
  const c = result.discount_off_cycle;
  if (c != null && Number.isFinite(c)) return Math.max(0, c);
  return Math.max(0, (result.discount_amount ?? 0) * billingPeriodMonths);
}

function couponAppliedSummaryLine(
  result: PromoValidationResult,
  billingPeriod: number,
  termAfterPackagePromo: number,
): string {
  const off = couponDiscountOffTerm(result, billingPeriod);
  if (result.discount_percent != null) {
    return `${result.discount_percent}% off order total ($${off.toFixed(2)} off $${termAfterPackagePromo.toFixed(2)})`;
  }
  if (off > 0) {
    return `$${off.toFixed(2)} off this period (subtotal $${termAfterPackagePromo.toFixed(2)} before this code)`;
  }
  return `"${result.promo_name ?? 'Code'}" applied`;
}

/* ── Stripe element styles ──────────────────────────────── */

const ELEMENT_OPTS = {
  style: {
    base: {
      fontSize: '15px',
      color: '#1f2937',
      fontFamily: 'Inter, system-ui, sans-serif',
      '::placeholder': { color: '#9ca3af' },
    },
    invalid: { color: '#ef4444' },
  },
};

/* ── Inner checkout form (needs Stripe context) ────────── */

function CheckoutForm({
  plan,
  allPlans,
  billingCatalog,
}: {
  plan: PlanDisplay;
  allPlans: PlanDisplay[];
  billingCatalog?: number[];
}) {
  const stripe = useStripe();
  const elements = useElements();
  const navigate = useNavigate();
  const updateUser = useAuthStore((s) => s.updateUser);

  const offeredPeriods = useMemo(() => periodsOfferedForPlan(plan, billingCatalog), [plan, billingCatalog]);

  const [billingPeriod, setBillingPeriod] = useState<number>(() => {
    const offered = periodsOfferedForPlan(plan, billingCatalog);
    const d = plan.billing_period_months ?? 1;
    if (offered.includes(d)) return d;
    return offered[0] ?? 1;
  });
  const [couponCode, setCouponCode] = useState('');
  const [couponLoading, setCouponLoading] = useState(false);
  const [couponResult, setCouponResult] = useState<PromoValidationResult | null>(null);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [address, setAddress] = useState({ line1: '', line2: '', city: '', state: '', postal: '', country: 'US' });
  const [processing, setProcessing] = useState(false);
  const [cardComplete, setCardComplete] = useState({ number: false, expiry: false, cvc: false });

  const baseMonthly = monthlyForCheckoutPlan(plan, billingPeriod);
  const pricePerMonth = couponResult?.valid
    ? couponResult.effective_price ?? baseMonthly
    : baseMonthly;
  const totalDue = pricePerMonth * billingPeriod;
  const subtotal = baseMonthly * billingPeriod;
  const discount = couponDiscountOffTerm(couponResult, billingPeriod);

  const canSubmit =
    stripe &&
    elements &&
    fullName.trim().length >= 2 &&
    email.includes('@') &&
    address.line1.trim() &&
    address.city.trim() &&
    address.postal.trim() &&
    cardComplete.number &&
    cardComplete.expiry &&
    cardComplete.cvc;

  useEffect(() => {
    if (!couponCode.trim()) setCouponResult(null);
  }, [couponCode]);

  useEffect(() => {
    setCouponResult(null);
  }, [billingPeriod]);

  useEffect(() => {
    const offered = periodsOfferedForPlan(plan, billingCatalog);
    setBillingPeriod((cur) => (offered.includes(cur) ? cur : offered[0] ?? 1));
  }, [plan, billingCatalog]);

  const journeyPlanRef = useRef<string | null>(null);
  const journeyBpRef = useRef<number | null>(null);
  useEffect(() => {
    if (journeyPlanRef.current !== plan.id) {
      journeyPlanRef.current = plan.id;
      journeyBpRef.current = billingPeriod;
      logCheckoutJourney({
        step: 'checkout_opened',
        plan_slug: plan.id,
        billing_period_months: billingPeriod,
      });
      return;
    }
    if (journeyBpRef.current !== billingPeriod) {
      journeyBpRef.current = billingPeriod;
      logCheckoutJourney({
        step: 'billing_period_changed',
        plan_slug: plan.id,
        billing_period_months: billingPeriod,
      });
    }
  }, [plan.id, billingPeriod]);

  const handleApplyCoupon = async () => {
    if (!couponCode.trim()) return;
    setCouponLoading(true);
    try {
      const { data } = await billingApi.validatePromo(plan.id, couponCode.trim(), billingPeriod);
      setCouponResult(data);
      if (data.valid) {
        toast.success(`Coupon "${data.promo_name}" applied!`);
        logCheckoutJourney({
          step: 'promo_applied',
          plan_slug: plan.id,
          billing_period_months: billingPeriod,
          promo_code_preview: couponCode.trim(),
          ...(data.promo_kind === 'package_promotion' && data.package_promotion_id
            ? { package_promotion_id: data.package_promotion_id }
            : {}),
        });
      } else toast.error(data.message || 'Invalid coupon code');
    } catch {
      toast.error('Could not validate coupon code');
      setCouponResult(null);
    } finally {
      setCouponLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;
    setProcessing(true);
    logCheckoutJourney({
      step: 'subscribe_started',
      plan_slug: plan.id,
      billing_period_months: billingPeriod,
      promo_code_preview: couponCode.trim() || undefined,
      ...(couponResult?.valid &&
      couponResult.promo_kind === 'package_promotion' &&
      couponResult.package_promotion_id
        ? { package_promotion_id: couponResult.package_promotion_id }
        : {}),
    });

    try {
      // 1. Get SetupIntent client_secret
      const { data: siData } = await billingApi.createSetupIntent();
      const clientSecret = siData.client_secret;

      // 2. Confirm card setup with Stripe.js
      const cardNumber = elements!.getElement(CardNumberElement);
      if (!cardNumber) throw new Error('Card element not found');

      const { error: setupError, setupIntent } = await stripe!.confirmCardSetup(clientSecret, {
        payment_method: {
          card: cardNumber,
          billing_details: {
            name: fullName,
            email,
            address: {
              line1: address.line1,
              line2: address.line2 || undefined,
              city: address.city,
              state: address.state || undefined,
              postal_code: address.postal,
              country: address.country,
            },
          },
        },
      });

      if (setupError) {
        const m = setupError.message || 'Card verification failed';
        if (/invalid api key/i.test(m)) {
          toast.error(
            'Stripe rejected the publishable key (it may be revoked or rolled). Open Stripe Dashboard → Developers → API keys (test mode), reveal the Publishable key, replace STRIPE_PUBLISHABLE_KEY in .env, restart the backend, then hard-refresh this page. Also try a private window in case an extension blocks Stripe.',
            { duration: 14000 },
          );
        } else {
          toast.error(m);
        }
        logCheckoutJourney({
          step: 'subscribe_failed',
          plan_slug: plan.id,
          billing_period_months: billingPeriod,
          note: m.slice(0, 400),
        });
        setProcessing(false);
        return;
      }

      const paymentMethodId = setupIntent?.payment_method;
      if (!paymentMethodId || typeof paymentMethodId !== 'string') {
        toast.error('Payment method not created');
        setProcessing(false);
        return;
      }

      // 3. Create subscription on backend
      const pkgPid =
        couponResult?.valid &&
        couponResult.promo_kind === 'package_promotion' &&
        couponResult.package_promotion_id
          ? couponResult.package_promotion_id
          : undefined;
      const { data: subData } = await billingApi.subscribe({
        plan: plan.id,
        billing_period_months: billingPeriod,
        payment_method_id: paymentMethodId,
        // Always send a non-empty code so the backend can apply it (user may skip "Apply" and go straight to pay).
        promo_code: couponCode.trim() || undefined,
        ...(pkgPid ? { package_promotion_id: pkgPid } : {}),
      });

      if (subData.status === 'active') {
        updateUser({ subscription_plan: plan.id });
        navigate(`/checkout/success?plan=${encodeURIComponent(plan.id)}&name=${encodeURIComponent(plan.name)}`);
      } else if (subData.status === 'requires_action' && subData.client_secret) {
        logCheckoutJourney({
          step: 'subscribe_requires_action',
          plan_slug: plan.id,
          billing_period_months: billingPeriod,
        });
        const { error: confirmError } = await stripe!.confirmCardPayment(subData.client_secret);
        if (confirmError) {
          const m = confirmError.message || 'Payment authentication failed';
          toast.error(m);
          logCheckoutJourney({
            step: 'subscribe_failed',
            plan_slug: plan.id,
            billing_period_months: billingPeriod,
            note: `3DS / SCA confirm failed: ${m.slice(0, 300)}`,
          });
        } else {
          updateUser({ subscription_plan: plan.id });
          navigate(`/checkout/success?plan=${encodeURIComponent(plan.id)}&name=${encodeURIComponent(plan.name)}`);
        }
      } else {
        updateUser({ subscription_plan: plan.id });
        toast.error('Subscription created but payment is pending. Please check your billing page.');
        navigate('/billing');
      }
    } catch (err: any) {
      const m = err?.response?.data?.detail || err?.message || 'Checkout failed';
      toast.error(m);
      logCheckoutJourney({
        step: 'subscribe_failed',
        plan_slug: plan.id,
        billing_period_months: billingPeriod,
        note: String(m).slice(0, 400),
      });
    } finally {
      setProcessing(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-indigo-50/30 dark:from-gray-950 dark:via-gray-900 dark:to-indigo-950/20">
      {/* Top bar */}
      <div className="border-b border-gray-200/80 dark:border-gray-800 bg-white/80 dark:bg-gray-900/80 backdrop-blur-lg sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3 flex items-center justify-between">
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 dark:text-gray-400 dark:hover:text-gray-200 transition-colors"
          >
            <ArrowLeft className="w-4 h-4" /> Back to Packages
          </button>
          <div className="flex items-center gap-1.5 text-xs text-gray-400">
            <Lock className="w-3.5 h-3.5" />
            <span>Secured by Stripe — 256-bit SSL</span>
          </div>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-4 sm:py-6 lg:py-8">
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-5 lg:gap-8 lg:items-start">

          {/* ── LEFT: Order summary (dense, no isolated column scroll) ────────────────── */}
          <div className="lg:col-span-2 space-y-3 lg:space-y-4">
            <div className="rounded-2xl border border-indigo-200/60 dark:border-indigo-800/50 bg-gradient-to-br from-white via-indigo-50/40 to-white dark:from-gray-800 dark:via-indigo-950/30 dark:to-gray-800 px-4 py-3 shadow-sm shadow-indigo-100/40 dark:shadow-none">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-indigo-600 dark:text-indigo-400 mb-0.5">Order summary</p>
              <h1 className="text-lg sm:text-xl font-bold text-gray-900 dark:text-white leading-tight tracking-tight">
                {plan.name}
              </h1>
            </div>

            <PlanFeaturesCategoryPanel
              features={plan.features}
              feature_limits={plan.feature_limits}
              density="checkout"
            />

            <PlanPeriodPriceBreakdown
              periodListPrices={plan.period_list_prices}
              periodPrices={plan.period_prices}
              billingPeriodsOffered={plan.billing_periods_offered}
              className="rounded-xl border border-emerald-200/50 bg-emerald-50/30 px-3 py-2.5 dark:border-emerald-900/40 dark:bg-emerald-950/20"
            />

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
              {/* Billing period */}
              <div className="rounded-xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-3.5 ring-1 ring-gray-100/70 dark:ring-gray-700/40">
                <h3 className="text-xs font-semibold text-gray-900 dark:text-white mb-2">Billing period</h3>
                <div
                  className="grid gap-1.5"
                  style={{ gridTemplateColumns: `repeat(${offeredPeriods.length}, minmax(0, 1fr))` }}
                >
                  {offeredPeriods.map((m) => {
                    const isActive = billingPeriod === m;
                    return (
                      <button
                        key={m}
                        type="button"
                        onClick={() => setBillingPeriod(m)}
                        className={`py-2 rounded-lg text-xs font-semibold transition-all ${
                          isActive
                            ? 'bg-indigo-600 text-white shadow-md shadow-indigo-300/25 dark:shadow-indigo-900/40'
                            : 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600'
                        }`}
                      >
                        {m} mo
                      </button>
                    );
                  })}
                </div>
                <p className="text-[10px] text-gray-500 dark:text-gray-400 mt-1.5 leading-tight">
                  Every {billingPeriod} mo · cancel anytime
                </p>
              </div>

              {/* Coupon code */}
              <div className="rounded-xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-3.5 ring-1 ring-gray-100/70 dark:ring-gray-700/40">
                <h3 className="text-xs font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-1">
                  <Tag className="w-3.5 h-3.5 text-rose-500 shrink-0" /> Coupon
                </h3>
                <p className="text-[10px] text-gray-500 dark:text-gray-400 mb-2 leading-tight">
                  Promotions → Coupon codes
                </p>
                <div className="flex gap-1.5">
                  <input
                    type="text"
                    placeholder="Code"
                    aria-label="Coupon code"
                    value={couponCode}
                    onChange={(e) => { setCouponCode(e.target.value); setCouponResult(null); }}
                    className="flex-1 min-w-0 px-2.5 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-xs focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                  <button
                    type="button"
                    onClick={handleApplyCoupon}
                    disabled={couponLoading || !couponCode.trim()}
                    className="shrink-0 px-3 py-2 rounded-lg bg-gray-900 dark:bg-white text-white dark:text-gray-900 text-xs font-medium hover:bg-gray-800 dark:hover:bg-gray-100 disabled:opacity-50 transition-colors"
                  >
                    {couponLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Apply'}
                  </button>
                </div>
                {couponResult?.valid && (
                  <div className="mt-2 flex items-start gap-1.5 rounded-md bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200/80 dark:border-emerald-700/50 px-2 py-1.5">
                    <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                    <span className="text-[10px] font-medium text-emerald-700 dark:text-emerald-300 leading-snug">
                      &quot;{couponResult.promo_name}&quot; — {couponAppliedSummaryLine(couponResult, billingPeriod, subtotal)}
                    </span>
                  </div>
                )}
                {couponResult && !couponResult.valid && (
                  <p className="mt-1.5 text-[10px] text-red-500">{couponResult.message || 'Invalid coupon code'}</p>
                )}
              </div>
            </div>

            {/* Price breakdown */}
            <div className="rounded-xl border border-indigo-200/50 dark:border-indigo-800/40 bg-gradient-to-br from-indigo-50/50 to-white dark:from-indigo-950/40 dark:to-gray-800 shadow-sm p-3.5 space-y-1.5 ring-1 ring-indigo-100/60 dark:ring-indigo-900/30">
              <div className="flex justify-between text-xs text-gray-600 dark:text-gray-300">
                <span className="min-w-0 pr-2">Subtotal ({billingPeriod} mo × ${baseMonthly.toFixed(2)})</span>
                <span className="font-medium shrink-0">${subtotal.toFixed(2)}</span>
              </div>
              {discount > 0 && (
                <div className="flex justify-between text-xs text-emerald-600 dark:text-emerald-400">
                  <span>Coupon discount</span>
                  <span className="font-medium">-${discount.toFixed(2)}</span>
                </div>
              )}
              <div className="border-t border-gray-200/90 dark:border-gray-700 pt-2 flex justify-between items-baseline gap-2">
                <span className="text-sm font-bold text-gray-900 dark:text-white">Total due today</span>
                <span className="text-lg font-bold text-indigo-600 dark:text-indigo-400 tabular-nums">${totalDue.toFixed(2)}</span>
              </div>
              <p className="text-[10px] text-gray-500 dark:text-gray-400 leading-snug">
                Renews at ${pricePerMonth.toFixed(2)}/mo every {billingPeriod} month{billingPeriod !== 1 ? 's' : ''} until cancelled.
              </p>
            </div>
          </div>

          {/* ── RIGHT COLUMN: Payment Form ────────────────── */}
          <div className="lg:col-span-3">
            <div className="rounded-2xl border border-gray-200/70 dark:border-gray-700/70 bg-white dark:bg-gray-800/95 shadow-xl shadow-indigo-100/20 dark:shadow-none ring-1 ring-gray-200/60 dark:ring-gray-700/50 p-5 sm:p-6 space-y-5">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-1">Payment details</p>
                <h2 className="text-lg sm:text-xl font-bold text-gray-900 dark:text-white">Complete your order</h2>
              </div>

              {/* Personal info */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1.5">Full name *</label>
                  <input
                    type="text"
                    required
                    value={fullName}
                    onChange={(e) => {
                      const v = e.target.value.replace(/[^a-zA-Z\s.\-']/g, '');
                      setFullName(v);
                    }}
                    onKeyDown={(e) => { if (/\d/.test(e.key)) e.preventDefault(); }}
                    placeholder="John Doe"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1.5">Email *</label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="john@company.com"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                </div>
              </div>

              {/* Card fields */}
              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                  <CreditCard className="w-4 h-4 text-indigo-500" /> Card information
                </h3>
                <div className="rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
                  <div className="px-3.5 py-3 bg-white dark:bg-gray-900">
                    <CardNumberElement
                      options={{
                        ...ELEMENT_OPTS,
                        placeholder: '1234 1234 1234 1234',
                        /* Avoids POST merchant-ui-api…/wallet-config (often 401 in dev; Link not needed for card-only) */
                        disableLink: true,
                      }}
                      onChange={(e) => setCardComplete((s) => ({ ...s, number: e.complete }))}
                    />
                  </div>
                  <div className="flex border-t border-gray-200 dark:border-gray-700">
                    <div className="flex-1 px-3.5 py-3 border-r border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900">
                      <CardExpiryElement
                        options={ELEMENT_OPTS}
                        onChange={(e) => setCardComplete((s) => ({ ...s, expiry: e.complete }))}
                      />
                    </div>
                    <div className="flex-1 px-3.5 py-3 bg-white dark:bg-gray-900">
                      <CardCvcElement
                        options={ELEMENT_OPTS}
                        onChange={(e) => setCardComplete((s) => ({ ...s, cvc: e.complete }))}
                      />
                    </div>
                  </div>
                </div>
              </div>

              {/* Billing address */}
              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Billing address</h3>
                <input
                  type="text"
                  required
                  placeholder="Address line 1 *"
                  value={address.line1}
                  onChange={(e) => setAddress((a) => ({ ...a, line1: e.target.value }))}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                />
                <input
                  type="text"
                  placeholder="Address line 2 (optional)"
                  value={address.line2}
                  onChange={(e) => setAddress((a) => ({ ...a, line2: e.target.value }))}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                />
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  <input
                    type="text"
                    required
                    placeholder="City *"
                    value={address.city}
                    onChange={(e) => {
                      const v = e.target.value.replace(/[^a-zA-Z\s.\-']/g, '');
                      setAddress((a) => ({ ...a, city: v }));
                    }}
                    onKeyDown={(e) => { if (/\d/.test(e.key)) e.preventDefault(); }}
                    className="px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                  <input
                    type="text"
                    placeholder="State / Province"
                    value={address.state}
                    onChange={(e) => {
                      const v = e.target.value.replace(/[^a-zA-Z\s.\-']/g, '');
                      setAddress((a) => ({ ...a, state: v }));
                    }}
                    onKeyDown={(e) => { if (/\d/.test(e.key)) e.preventDefault(); }}
                    className="px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                  <input
                    type="text"
                    required
                    placeholder="Postal / ZIP *"
                    value={address.postal}
                    onChange={(e) => setAddress((a) => ({ ...a, postal: e.target.value }))}
                    className="px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                </div>
                <select
                  value={address.country}
                  onChange={(e) => setAddress((a) => ({ ...a, country: e.target.value }))}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                >
                  <option value="US">United States</option>
                  <option value="GB">United Kingdom</option>
                  <option value="CA">Canada</option>
                  <option value="AU">Australia</option>
                  <option value="DE">Germany</option>
                  <option value="FR">France</option>
                  <option value="IN">India</option>
                  <option value="PK">Pakistan</option>
                  <option value="AE">UAE</option>
                  <option value="SA">Saudi Arabia</option>
                  <option value="SG">Singapore</option>
                  <option value="NL">Netherlands</option>
                  <option value="IT">Italy</option>
                  <option value="ES">Spain</option>
                  <option value="BR">Brazil</option>
                  <option value="MX">Mexico</option>
                  <option value="JP">Japan</option>
                  <option value="KR">South Korea</option>
                  <option value="SE">Sweden</option>
                  <option value="NO">Norway</option>
                  <option value="CH">Switzerland</option>
                </select>
              </div>

              {/* Submit */}
              <button
                type="submit"
                disabled={!canSubmit || processing}
                className="w-full py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:bg-gray-300 dark:disabled:bg-gray-700 text-white font-semibold text-sm transition-all flex items-center justify-center gap-2.5 shadow-lg shadow-indigo-300/30 dark:shadow-indigo-900/50 disabled:shadow-none"
              >
                {processing ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Processing payment...
                  </>
                ) : (
                  <>
                    <Lock className="w-4 h-4" />
                    Complete Order — ${totalDue.toFixed(2)}
                  </>
                )}
              </button>

              {/* Trust badges */}
              <div className="flex items-center justify-center gap-4 pt-2">
                <div className="flex items-center gap-1.5 text-xs text-gray-400">
                  <Shield className="w-3.5 h-3.5" /> PCI Compliant
                </div>
                <div className="flex items-center gap-1.5 text-xs text-gray-400">
                  <Lock className="w-3.5 h-3.5" /> 256-bit SSL
                </div>
                <div className="flex items-center gap-1.5 text-xs text-gray-400">
                  <CreditCard className="w-3.5 h-3.5" /> Powered by Stripe
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </form>
  );
}

/* ── Fallback checkout form when Stripe keys aren't configured ── */

function CheckoutFormNoStripe({
  plan,
  allPlans,
  billingCatalog,
  devBypass = false,
}: {
  plan: PlanDisplay;
  allPlans: PlanDisplay[];
  billingCatalog?: number[];
  /** Developer / QA: activate package without Stripe (see backend BILLING_BYPASS_EMAILS). */
  devBypass?: boolean;
}) {
  const navigate = useNavigate();
  const updateUser = useAuthStore((s) => s.updateUser);
  const [devProcessing, setDevProcessing] = useState(false);

  const offeredPeriods = useMemo(() => periodsOfferedForPlan(plan, billingCatalog), [plan, billingCatalog]);

  const [billingPeriod, setBillingPeriod] = useState<number>(() => {
    const offered = periodsOfferedForPlan(plan, billingCatalog);
    const d = plan.billing_period_months ?? 1;
    if (offered.includes(d)) return d;
    return offered[0] ?? 1;
  });
  const [couponCode, setCouponCode] = useState('');
  const [couponLoading, setCouponLoading] = useState(false);
  const [couponResult, setCouponResult] = useState<PromoValidationResult | null>(null);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [address, setAddress] = useState({ line1: '', line2: '', city: '', state: '', postal: '', country: 'US' });

  const baseMonthly = monthlyForCheckoutPlan(plan, billingPeriod);
  const pricePerMonth = couponResult?.valid
    ? couponResult.effective_price ?? baseMonthly
    : baseMonthly;
  const totalDue = pricePerMonth * billingPeriod;
  const subtotal = baseMonthly * billingPeriod;
  const discount = couponDiscountOffTerm(couponResult, billingPeriod);

  useEffect(() => {
    if (!couponCode.trim()) setCouponResult(null);
  }, [couponCode]);

  useEffect(() => {
    setCouponResult(null);
  }, [billingPeriod]);

  useEffect(() => {
    const offered = periodsOfferedForPlan(plan, billingCatalog);
    setBillingPeriod((cur) => (offered.includes(cur) ? cur : offered[0] ?? 1));
  }, [plan, billingCatalog]);

  const nsJourneyPlanRef = useRef<string | null>(null);
  const nsJourneyBpRef = useRef<number | null>(null);
  useEffect(() => {
    if (nsJourneyPlanRef.current !== plan.id) {
      nsJourneyPlanRef.current = plan.id;
      nsJourneyBpRef.current = billingPeriod;
      logCheckoutJourney({
        step: 'checkout_opened',
        plan_slug: plan.id,
        billing_period_months: billingPeriod,
      });
      return;
    }
    if (nsJourneyBpRef.current !== billingPeriod) {
      nsJourneyBpRef.current = billingPeriod;
      logCheckoutJourney({
        step: 'billing_period_changed',
        plan_slug: plan.id,
        billing_period_months: billingPeriod,
      });
    }
  }, [plan.id, billingPeriod]);

  const handleApplyCoupon = async () => {
    if (!couponCode.trim()) return;
    setCouponLoading(true);
    try {
      const { data } = await billingApi.validatePromo(plan.id, couponCode.trim(), billingPeriod);
      setCouponResult(data);
      if (data.valid) {
        toast.success(`Coupon "${data.promo_name}" applied!`);
        logCheckoutJourney({
          step: 'promo_applied',
          plan_slug: plan.id,
          billing_period_months: billingPeriod,
          promo_code_preview: couponCode.trim(),
          ...(data.promo_kind === 'package_promotion' && data.package_promotion_id
            ? { package_promotion_id: data.package_promotion_id }
            : {}),
        });
      } else toast.error(data.message || 'Invalid coupon code');
    } catch {
      toast.error('Could not validate coupon code');
      setCouponResult(null);
    } finally {
      setCouponLoading(false);
    }
  };

  const handleDevActivate = async () => {
    if (!devBypass) return;
    setDevProcessing(true);
    logCheckoutJourney({
      step: 'subscribe_started',
      plan_slug: plan.id,
      billing_period_months: billingPeriod,
      promo_code_preview: couponCode.trim() || undefined,
      note: 'Developer bypass checkout (no Stripe charge)',
    });
    try {
      const payload: {
        plan: string;
        billing_period_months: number;
        promo_code?: string;
      } = {
        plan: plan.id,
        billing_period_months: billingPeriod,
      };
      // Match Stripe checkout path: send code whenever non-empty so backend applies without requiring "Apply" first.
      const pc = couponCode.trim();
      if (pc) payload.promo_code = pc;
      const pkgPid =
        couponResult?.valid &&
        couponResult.promo_kind === 'package_promotion' &&
        couponResult.package_promotion_id
          ? couponResult.package_promotion_id
          : undefined;
      if (pkgPid) (payload as { package_promotion_id?: string }).package_promotion_id = pkgPid;
      const { data: subData } = await billingApi.subscribe(payload);
      if (subData.status === 'active') {
        updateUser({ subscription_plan: plan.id });
        toast.success('Package activated (developer account — no charge)');
        navigate(
          `/checkout/success?plan=${encodeURIComponent(plan.id)}&name=${encodeURIComponent(plan.name)}`,
        );
      } else {
        toast.error('Could not activate package');
      }
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof msg === 'string' ? msg : 'Activation failed');
    } finally {
      setDevProcessing(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-indigo-50/30 dark:from-gray-950 dark:via-gray-900 dark:to-indigo-950/20">
      {/* Top bar */}
      <div className="border-b border-gray-200/80 dark:border-gray-800 bg-white/80 dark:bg-gray-900/80 backdrop-blur-lg sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3 flex items-center justify-between">
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 dark:text-gray-400 dark:hover:text-gray-200 transition-colors"
          >
            <ArrowLeft className="w-4 h-4" /> Back to Packages
          </button>
          <div className="flex items-center gap-1.5 text-xs text-gray-400">
            {devBypass ? (
              <>
                <Sparkles className="w-3.5 h-3.5 text-amber-500" />
                <span>Developer checkout — no payment</span>
              </>
            ) : (
              <>
                <Lock className="w-3.5 h-3.5" />
                <span>Secured by Stripe — 256-bit SSL</span>
              </>
            )}
          </div>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-4 sm:py-6 lg:py-8">
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-5 lg:gap-8 lg:items-start">

          {/* ── LEFT: Order summary (dense, no isolated column scroll) ────────────────── */}
          <div className="lg:col-span-2 space-y-3 lg:space-y-4">
            <div className="rounded-2xl border border-indigo-200/60 dark:border-indigo-800/50 bg-gradient-to-br from-white via-indigo-50/40 to-white dark:from-gray-800 dark:via-indigo-950/30 dark:to-gray-800 px-4 py-3 shadow-sm shadow-indigo-100/40 dark:shadow-none">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-indigo-600 dark:text-indigo-400 mb-0.5">Order summary</p>
              <h1 className="text-lg sm:text-xl font-bold text-gray-900 dark:text-white leading-tight tracking-tight">{plan.name}</h1>
            </div>

            <PlanFeaturesCategoryPanel
              features={plan.features}
              feature_limits={plan.feature_limits}
              density="checkout"
            />

            <PlanPeriodPriceBreakdown
              periodListPrices={plan.period_list_prices}
              periodPrices={plan.period_prices}
              billingPeriodsOffered={plan.billing_periods_offered}
              className="rounded-xl border border-emerald-200/50 bg-emerald-50/30 px-3 py-2.5 dark:border-emerald-900/40 dark:bg-emerald-950/20"
            />

            <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
              <div className="rounded-xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-3.5 ring-1 ring-gray-100/70 dark:ring-gray-700/40">
                <h3 className="text-xs font-semibold text-gray-900 dark:text-white mb-2">Billing period</h3>
                <div
                  className="grid gap-1.5"
                  style={{ gridTemplateColumns: `repeat(${offeredPeriods.length}, minmax(0, 1fr))` }}
                >
                  {offeredPeriods.map((m) => {
                    const isActive = billingPeriod === m;
                    return (
                      <button
                        key={m}
                        type="button"
                        onClick={() => setBillingPeriod(m)}
                        className={`py-2 rounded-lg text-xs font-semibold transition-all ${
                          isActive
                            ? 'bg-indigo-600 text-white shadow-md shadow-indigo-300/25 dark:shadow-indigo-900/40'
                            : 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600'
                        }`}
                      >
                        {m} mo
                      </button>
                    );
                  })}
                </div>
                <p className="text-[10px] text-gray-500 dark:text-gray-400 mt-1.5 leading-tight">
                  Every {billingPeriod} mo · cancel anytime
                </p>
              </div>

              <div className="rounded-xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-3.5 ring-1 ring-gray-100/70 dark:ring-gray-700/40">
                <h3 className="text-xs font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-1">
                  <Tag className="w-3.5 h-3.5 text-rose-500 shrink-0" /> Coupon
                </h3>
                <p className="text-[10px] text-gray-500 dark:text-gray-400 mb-2 leading-tight">
                  Promotions → Coupon codes
                </p>
                <div className="flex gap-1.5">
                  <input
                    type="text"
                    placeholder="Code"
                    aria-label="Coupon code"
                    value={couponCode}
                    onChange={(e) => { setCouponCode(e.target.value); setCouponResult(null); }}
                    className="flex-1 min-w-0 px-2.5 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-xs focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                  <button
                    type="button"
                    onClick={handleApplyCoupon}
                    disabled={couponLoading || !couponCode.trim()}
                    className="shrink-0 px-3 py-2 rounded-lg bg-gray-900 dark:bg-white text-white dark:text-gray-900 text-xs font-medium hover:bg-gray-800 dark:hover:bg-gray-100 disabled:opacity-50 transition-colors"
                  >
                    {couponLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Apply'}
                  </button>
                </div>
                {couponResult?.valid && (
                  <div className="mt-2 flex items-start gap-1.5 rounded-md bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200/80 dark:border-emerald-700/50 px-2 py-1.5">
                    <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                    <span className="text-[10px] font-medium text-emerald-700 dark:text-emerald-300 leading-snug">
                      &quot;{couponResult.promo_name}&quot; — {couponAppliedSummaryLine(couponResult, billingPeriod, subtotal)}
                    </span>
                  </div>
                )}
                {couponResult && !couponResult.valid && (
                  <p className="mt-1.5 text-[10px] text-red-500">{couponResult.message || 'Invalid coupon code'}</p>
                )}
              </div>
            </div>

            <div className="rounded-xl border border-indigo-200/50 dark:border-indigo-800/40 bg-gradient-to-br from-indigo-50/50 to-white dark:from-indigo-950/40 dark:to-gray-800 shadow-sm p-3.5 space-y-1.5 ring-1 ring-indigo-100/60 dark:ring-indigo-900/30">
              <div className="flex justify-between text-xs text-gray-600 dark:text-gray-300">
                <span className="min-w-0 pr-2">Subtotal ({billingPeriod} mo × ${baseMonthly.toFixed(2)})</span>
                <span className="font-medium shrink-0">${subtotal.toFixed(2)}</span>
              </div>
              {discount > 0 && (
                <div className="flex justify-between text-xs text-emerald-600 dark:text-emerald-400">
                  <span>Coupon discount</span>
                  <span className="font-medium">-${discount.toFixed(2)}</span>
                </div>
              )}
              <div className="border-t border-gray-200/90 dark:border-gray-700 pt-2 flex justify-between items-baseline gap-2">
                <span className="text-sm font-bold text-gray-900 dark:text-white">Total due today</span>
                <span className="text-lg font-bold text-indigo-600 dark:text-indigo-400 tabular-nums">${totalDue.toFixed(2)}</span>
              </div>
              <p className="text-[10px] text-gray-500 dark:text-gray-400 leading-snug">
                Renews at ${pricePerMonth.toFixed(2)}/mo every {billingPeriod} month{billingPeriod !== 1 ? 's' : ''} until cancelled.
              </p>
            </div>
          </div>

          {/* ── RIGHT COLUMN: Payment Form ────────────────── */}
          <div className="lg:col-span-3">
            {devBypass ? (
              <div className="rounded-2xl border border-amber-200/80 dark:border-amber-800/50 bg-gradient-to-br from-amber-50/90 via-white to-white dark:from-amber-950/30 dark:via-gray-900 dark:to-gray-900 shadow-xl ring-1 ring-amber-200/50 dark:ring-amber-900/30 p-5 sm:p-8 space-y-6">
                <div>
                  <p className="text-xs font-semibold uppercase tracking-wider text-amber-700 dark:text-amber-400 mb-1">
                    Developer
                  </p>
                  <h2 className="text-xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
                    <Sparkles className="w-6 h-6 text-amber-500 shrink-0" />
                    Activate without payment
                  </h2>
                  <p className="mt-2 text-sm text-gray-600 dark:text-gray-400 leading-relaxed">
                    Your login is on the billing bypass list. You can assign this package to your workspace without Stripe. No
                    card and no invoice are created.
                  </p>
                </div>
                <div className="rounded-xl border border-amber-100 dark:border-amber-900/40 bg-white/80 dark:bg-gray-950/40 p-4 text-xs text-gray-600 dark:text-gray-400">
                  List price is shown for reference only; your tenant is upgraded the same way as a paid subscription for feature limits.
                </div>
                <button
                  type="button"
                  onClick={handleDevActivate}
                  disabled={devProcessing}
                  className="w-full py-3.5 rounded-xl bg-amber-600 hover:bg-amber-700 disabled:opacity-60 text-white font-semibold text-sm transition flex items-center justify-center gap-2 shadow-lg shadow-amber-500/20"
                >
                  {devProcessing ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin" />
                      Activating…
                    </>
                  ) : (
                    <>
                      <Sparkles className="w-4 h-4" />
                      Activate package
                    </>
                  )}
                </button>
              </div>
            ) : (
            <div className="rounded-2xl border border-gray-200/70 dark:border-gray-700/70 bg-white dark:bg-gray-800/95 shadow-xl shadow-indigo-100/20 dark:shadow-none ring-1 ring-gray-200/60 dark:ring-gray-700/50 p-5 sm:p-6 space-y-5">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-1">Payment details</p>
                <h2 className="text-lg sm:text-xl font-bold text-gray-900 dark:text-white">Complete your order</h2>
              </div>

              {/* Stripe not configured banner */}
              <div className="rounded-xl border border-amber-200 dark:border-amber-700/50 bg-amber-50 dark:bg-amber-900/20 p-4">
                <p className="text-sm font-medium text-amber-800 dark:text-amber-200">Stripe payment keys are not configured yet.</p>
                <p className="text-xs text-amber-600 dark:text-amber-400 mt-1">
                  Add your Stripe publishable and secret keys in the .env file and restart the backend to enable payments.
                </p>
              </div>

              {/* Personal info */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1.5">Full name *</label>
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => {
                      const v = e.target.value.replace(/[^a-zA-Z\s.\-']/g, '');
                      setFullName(v);
                    }}
                    onKeyDown={(e) => { if (/\d/.test(e.key)) e.preventDefault(); }}
                    placeholder="John Doe"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1.5">Email *</label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="john@company.com"
                    className="w-full px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                </div>
              </div>

              {/* Card fields (placeholder inputs) */}
              <div className="space-y-4">
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                  <CreditCard className="w-4 h-4 text-indigo-500" /> Card information
                </h3>
                <div className="rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
                  <div className="px-3.5 py-3 bg-white dark:bg-gray-900">
                    <input type="text" disabled placeholder="1234 1234 1234 1234" className="w-full bg-transparent text-sm text-gray-400 outline-none cursor-not-allowed" />
                  </div>
                  <div className="flex border-t border-gray-200 dark:border-gray-700">
                    <div className="flex-1 px-3.5 py-3 border-r border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900">
                      <input type="text" disabled placeholder="MM / YY" className="w-full bg-transparent text-sm text-gray-400 outline-none cursor-not-allowed" />
                    </div>
                    <div className="flex-1 px-3.5 py-3 bg-white dark:bg-gray-900">
                      <input type="text" disabled placeholder="CVC" className="w-full bg-transparent text-sm text-gray-400 outline-none cursor-not-allowed" />
                    </div>
                  </div>
                </div>
              </div>

              {/* Billing address */}
              <div className="space-y-4">
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Billing address</h3>
                <input
                  type="text"
                  placeholder="Address line 1 *"
                  value={address.line1}
                  onChange={(e) => setAddress((a) => ({ ...a, line1: e.target.value }))}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                />
                <input
                  type="text"
                  placeholder="Address line 2 (optional)"
                  value={address.line2}
                  onChange={(e) => setAddress((a) => ({ ...a, line2: e.target.value }))}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                />
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-3">
                  <input
                    type="text"
                    placeholder="City *"
                    value={address.city}
                    onChange={(e) => {
                      const v = e.target.value.replace(/[^a-zA-Z\s.\-']/g, '');
                      setAddress((a) => ({ ...a, city: v }));
                    }}
                    onKeyDown={(e) => { if (/\d/.test(e.key)) e.preventDefault(); }}
                    className="px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                  <input
                    type="text"
                    placeholder="State / Province"
                    value={address.state}
                    onChange={(e) => {
                      const v = e.target.value.replace(/[^a-zA-Z\s.\-']/g, '');
                      setAddress((a) => ({ ...a, state: v }));
                    }}
                    onKeyDown={(e) => { if (/\d/.test(e.key)) e.preventDefault(); }}
                    className="px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                  <input
                    type="text"
                    placeholder="Postal / ZIP *"
                    value={address.postal}
                    onChange={(e) => setAddress((a) => ({ ...a, postal: e.target.value }))}
                    className="px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                </div>
                <select
                  value={address.country}
                  onChange={(e) => setAddress((a) => ({ ...a, country: e.target.value }))}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                >
                  <option value="US">United States</option>
                  <option value="GB">United Kingdom</option>
                  <option value="CA">Canada</option>
                  <option value="AU">Australia</option>
                  <option value="DE">Germany</option>
                  <option value="FR">France</option>
                  <option value="IN">India</option>
                  <option value="PK">Pakistan</option>
                  <option value="AE">UAE</option>
                  <option value="SA">Saudi Arabia</option>
                  <option value="SG">Singapore</option>
                  <option value="NL">Netherlands</option>
                  <option value="IT">Italy</option>
                  <option value="ES">Spain</option>
                  <option value="BR">Brazil</option>
                  <option value="MX">Mexico</option>
                  <option value="JP">Japan</option>
                  <option value="KR">South Korea</option>
                  <option value="SE">Sweden</option>
                  <option value="NO">Norway</option>
                  <option value="CH">Switzerland</option>
                </select>
              </div>

              {/* Submit (disabled) */}
              <button
                type="button"
                disabled
                className="w-full py-3.5 rounded-xl bg-gray-300 dark:bg-gray-700 text-white font-semibold text-sm cursor-not-allowed flex items-center justify-center gap-2.5"
              >
                <Lock className="w-4 h-4" />
                Complete Order — ${totalDue.toFixed(2)}
              </button>

              {/* Trust badges */}
              <div className="flex items-center justify-center gap-4 pt-2">
                <div className="flex items-center gap-1.5 text-xs text-gray-400">
                  <Shield className="w-3.5 h-3.5" /> PCI Compliant
                </div>
                <div className="flex items-center gap-1.5 text-xs text-gray-400">
                  <Lock className="w-3.5 h-3.5" /> 256-bit SSL
                </div>
                <div className="flex items-center gap-1.5 text-xs text-gray-400">
                  <CreditCard className="w-3.5 h-3.5" /> Powered by Stripe
                </div>
              </div>
            </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

/** Stripe Checkout (hosted): plan + period + coupon on our site; card entry only on stripe.com */
function HostedStripeCheckout({
  plan,
  billingCatalog,
}: {
  plan: PlanDisplay;
  allPlans: PlanDisplay[];
  billingCatalog?: number[];
}) {
  const navigate = useNavigate();
  const offeredPeriods = useMemo(() => periodsOfferedForPlan(plan, billingCatalog), [plan, billingCatalog]);
  const [billingPeriod, setBillingPeriod] = useState<number | null>(null);
  const [couponCode, setCouponCode] = useState('');
  const [couponLoading, setCouponLoading] = useState(false);
  const [couponResult, setCouponResult] = useState<PromoValidationResult | null>(null);
  const [redirecting, setRedirecting] = useState(false);

  const headlineMonthly = packageHeadlineMonthly(plan);
  const baseMonthly =
    billingPeriod == null ? headlineMonthly : monthlyForCheckoutPlan(plan, billingPeriod);
  const pricePerMonth = couponResult?.valid
    ? couponResult.effective_price ?? baseMonthly
    : baseMonthly;
  const monthsMult = billingPeriod ?? 1;
  const listMonthly = listMonthlyForCheckoutPlan(plan, billingPeriod);
  const subtotalListCycle = listMonthly * monthsMult;
  const promoPerMonth = Math.max(0, listMonthly - baseMonthly);
  const promotionCycleAmount = promoPerMonth * monthsMult;
  const showPromotionLine = promotionCycleAmount > 0.005;
  const promoPctOffList =
    listMonthly > 0.001 ? Math.min(100, Math.round((promoPerMonth / listMonthly) * 100)) : 0;
  const totalDue = pricePerMonth * monthsMult;
  const afterPackagePromoCycle = baseMonthly * monthsMult;
  /** Dollars off the post–package-promo total (matches Stripe / validate-promo). */
  const couponCycleAmount =
    billingPeriod != null && couponResult?.valid
      ? couponDiscountOffTerm(couponResult, billingPeriod)
      : 0;
  const couponPerMonthOff =
    billingPeriod != null && couponCycleAmount > 0 ? couponCycleAmount / billingPeriod : 0;
  const showCouponInTotals = billingPeriod != null && couponResult?.valid;

  useEffect(() => {
    if (!couponCode.trim()) setCouponResult(null);
  }, [couponCode]);

  useEffect(() => {
    setCouponResult(null);
  }, [billingPeriod]);

  useEffect(() => {
    const offered = periodsOfferedForPlan(plan, billingCatalog);
    setBillingPeriod((cur) => (cur != null && !offered.includes(cur) ? null : cur));
  }, [plan, billingCatalog]);

  const hostJourneyPlanRef = useRef<string | null>(null);
  const hostJourneyBpRef = useRef<number | null>(null);
  useEffect(() => {
    if (billingPeriod == null) return;
    if (hostJourneyPlanRef.current !== plan.id) {
      hostJourneyPlanRef.current = plan.id;
      hostJourneyBpRef.current = billingPeriod;
      logCheckoutJourney({
        step: 'checkout_opened',
        plan_slug: plan.id,
        billing_period_months: billingPeriod,
      });
      return;
    }
    if (hostJourneyBpRef.current !== billingPeriod) {
      hostJourneyBpRef.current = billingPeriod;
      logCheckoutJourney({
        step: 'billing_period_changed',
        plan_slug: plan.id,
        billing_period_months: billingPeriod,
      });
    }
  }, [plan.id, billingPeriod]);

  const handleApplyCoupon = async () => {
    if (!couponCode.trim()) return;
    if (billingPeriod == null) {
      toast.error('Select a billing period first');
      return;
    }
    setCouponLoading(true);
    try {
      const { data } = await billingApi.validatePromo(plan.id, couponCode.trim(), billingPeriod);
      setCouponResult(data);
      if (data.valid) {
        toast.success(`Coupon "${data.promo_name}" applied!`);
        logCheckoutJourney({
          step: 'promo_applied',
          plan_slug: plan.id,
          billing_period_months: billingPeriod,
          promo_code_preview: couponCode.trim(),
          ...(data.promo_kind === 'package_promotion' && data.package_promotion_id
            ? { package_promotion_id: data.package_promotion_id }
            : {}),
        });
      } else toast.error(data.message || 'Invalid coupon code');
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof detail === 'string' ? detail : 'Could not validate coupon code');
      setCouponResult(null);
    } finally {
      setCouponLoading(false);
    }
  };

  const handleContinueToStripe = async () => {
    if (billingPeriod == null) {
      toast.error('Select a billing period to continue');
      return;
    }
    setRedirecting(true);
    logCheckoutJourney({
      step: 'going_to_stripe',
      plan_slug: plan.id,
      billing_period_months: billingPeriod,
      promo_code_preview: couponCode.trim() || undefined,
      ...(couponResult?.valid &&
      couponResult.promo_kind === 'package_promotion' &&
      couponResult.package_promotion_id
        ? { package_promotion_id: couponResult.package_promotion_id }
        : {}),
    });
    try {
      const pkgPid =
        couponResult?.valid &&
        couponResult.promo_kind === 'package_promotion' &&
        couponResult.package_promotion_id
          ? couponResult.package_promotion_id
          : undefined;
      const { data } = await billingApi.createCheckout(
        plan.id,
        billingPeriod,
        couponCode.trim() || undefined,
        pkgPid,
      );
      const url = data?.checkout_url;
      if (!url) {
        toast.error('Checkout URL missing — check Stripe configuration on the server.');
        return;
      }
      window.location.href = url;
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof detail === 'string' ? detail : 'Could not start checkout');
    } finally {
      setRedirecting(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-indigo-50/30 dark:from-gray-950 dark:via-gray-900 dark:to-indigo-950/20">
      <div className="border-b border-gray-200/80 dark:border-gray-800 bg-white/80 dark:bg-gray-900/80 backdrop-blur-lg sticky top-0 z-20">
        <div className="max-w-[90rem] mx-auto px-4 sm:px-6 lg:px-8 py-3 flex items-center justify-between">
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 dark:text-gray-400 dark:hover:text-gray-200 transition-colors"
          >
            <ArrowLeft className="w-4 h-4" /> Back to Packages
          </button>
          <div className="flex items-center gap-1.5 text-xs text-gray-400">
            <Lock className="w-3.5 h-3.5" />
            <span>Pay on Stripe — no card data on this site</span>
          </div>
        </div>
      </div>

      <div className="max-w-[90rem] mx-auto px-4 sm:px-6 lg:px-8 py-4 sm:py-6 lg:py-8">
        <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 xl:gap-8 2xl:gap-10 xl:items-stretch">
          {/* Left: order title + features (wider column to reduce side whitespace) */}
          <div className="xl:col-span-8 flex flex-col gap-4 min-w-0">
            <div className="rounded-2xl border border-indigo-200/60 dark:border-indigo-800/50 bg-gradient-to-br from-white via-indigo-50/40 to-white dark:from-gray-800 dark:via-indigo-950/30 dark:to-gray-800 px-5 py-4 sm:px-6 sm:py-5 shadow-sm shadow-indigo-100/40 dark:shadow-none shrink-0">
              <p className="text-[11px] font-semibold uppercase tracking-wider text-indigo-600 dark:text-indigo-400 mb-1">Order summary</p>
              <h1 className="text-xl sm:text-2xl font-bold text-gray-900 dark:text-white leading-tight tracking-tight">
                {plan.name}
              </h1>
            </div>

            <PlanFeaturesCategoryPanel
              features={plan.features}
              feature_limits={plan.feature_limits}
              density="checkout"
              expanded
              className="flex-1 min-h-0 shadow-md shadow-gray-200/30 dark:shadow-none"
            />
          </div>

          {/* Right: billing breakdown → period/coupon → totals → Stripe at bottom */}
          <div className="xl:col-span-4 flex flex-col gap-4 min-w-0 xl:min-h-[min(100%,42rem)]">
            <PlanPeriodPriceBreakdown
              periodListPrices={plan.period_list_prices}
              periodPrices={plan.period_prices}
              billingPeriodsOffered={plan.billing_periods_offered}
              className="rounded-xl border border-emerald-200/50 bg-emerald-50/30 px-3 py-2.5 dark:border-emerald-900/40 dark:bg-emerald-950/20 shrink-0"
            />

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 shrink-0">
              <div className="rounded-xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-3.5 ring-1 ring-gray-100/70 dark:ring-gray-700/40">
                <h3 className="text-xs font-semibold text-gray-900 dark:text-white mb-2">Billing period</h3>
                <div
                  className="grid gap-1.5"
                  style={{ gridTemplateColumns: `repeat(${offeredPeriods.length}, minmax(0, 1fr))` }}
                >
                  {offeredPeriods.map((m) => {
                    const isActive = billingPeriod === m;
                    return (
                      <button
                        key={m}
                        type="button"
                        onClick={() => setBillingPeriod(m)}
                        className={`py-2 rounded-lg text-xs font-semibold transition-all ${
                          isActive
                            ? 'bg-indigo-600 text-white shadow-md shadow-indigo-300/25 dark:shadow-indigo-900/40'
                            : 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 ring-1 ring-gray-200/80 dark:ring-gray-600/60 hover:bg-gray-200 dark:hover:bg-gray-600'
                        }`}
                      >
                        {m} mo
                      </button>
                    );
                  })}
                </div>
                <p className="text-[10px] text-gray-500 dark:text-gray-400 mt-1.5 leading-tight">
                  {billingPeriod == null
                    ? 'Select a period to see your renewal total. Amount below is the monthly package rate.'
                    : `Every ${billingPeriod} mo · cancel anytime`}
                </p>
              </div>

              <div className="rounded-xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-3.5 ring-1 ring-gray-100/70 dark:ring-gray-700/40">
                <h3 className="text-xs font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-1">
                  <Tag className="w-3.5 h-3.5 text-rose-500 shrink-0" /> Coupon
                </h3>
                <p className="text-[10px] text-gray-500 dark:text-gray-400 mb-2 leading-tight">
                  {billingPeriod == null
                    ? 'Select a billing period before applying a code.'
                    : 'Applied when you open Stripe Checkout'}
                </p>
                <div className="flex gap-1.5">
                  <input
                    type="text"
                    placeholder="Code"
                    aria-label="Coupon code"
                    value={couponCode}
                    onChange={(e) => { setCouponCode(e.target.value); setCouponResult(null); }}
                    className="flex-1 min-w-0 px-2.5 py-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-xs focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                  />
                  <button
                    type="button"
                    onClick={handleApplyCoupon}
                    disabled={couponLoading || !couponCode.trim() || billingPeriod == null}
                    className="shrink-0 px-3 py-2 rounded-lg bg-gray-900 dark:bg-white text-white dark:text-gray-900 text-xs font-medium hover:bg-gray-800 dark:hover:bg-gray-100 disabled:opacity-50 transition-colors"
                  >
                    {couponLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : 'Apply'}
                  </button>
                </div>
                {couponResult?.valid && billingPeriod != null && (
                  <div className="mt-2 flex items-start gap-1.5 rounded-md bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200/80 dark:border-emerald-700/50 px-2 py-1.5">
                    <Check className="w-3.5 h-3.5 text-emerald-600 shrink-0 mt-0.5" />
                    <span className="text-[10px] font-medium text-emerald-700 dark:text-emerald-300 leading-snug">
                      &quot;{couponResult.promo_name}&quot; —{' '}
                      {couponAppliedSummaryLine(couponResult, billingPeriod, afterPackagePromoCycle)}
                    </span>
                  </div>
                )}
                {couponResult && !couponResult.valid && (
                  <p className="mt-1.5 text-[10px] text-red-500">{couponResult.message || 'Invalid coupon code'}</p>
                )}
              </div>
            </div>

            <div className="rounded-xl border border-indigo-200/50 dark:border-indigo-800/40 bg-gradient-to-br from-indigo-50/50 to-white dark:from-indigo-950/40 dark:to-gray-800 shadow-sm p-3.5 space-y-2 ring-1 ring-indigo-100/60 dark:ring-indigo-900/30 shrink-0">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-indigo-600/90 dark:text-indigo-400/90">
                Order totals
              </p>
              <div className="space-y-1.5 text-xs text-gray-600 dark:text-gray-300">
                <div className="flex justify-between gap-3">
                  <div className="min-w-0">
                    <span className="font-semibold text-gray-800 dark:text-gray-200">Subtotal</span>
                    <p className="text-[10px] text-gray-500 dark:text-gray-400 mt-0.5 leading-snug">
                      {billingPeriod == null
                        ? `List rate · 1 mo × $${listMonthly.toFixed(2)}/mo`
                        : `List rate · ${monthsMult} mo × $${listMonthly.toFixed(2)}/mo`}
                    </p>
                  </div>
                  <span className="font-medium tabular-nums shrink-0">${subtotalListCycle.toFixed(2)}</span>
                </div>
                {showPromotionLine && (
                  <div className="flex justify-between gap-3 text-emerald-700 dark:text-emerald-300">
                    <div className="min-w-0">
                      <span className="font-semibold">
                        Package promotion
                        {plan.promotions?.[0]?.name ? ` (${plan.promotions[0].name})` : ''}
                      </span>
                      <p className="text-[10px] opacity-90 mt-0.5 leading-snug">
                        −${promoPerMonth.toFixed(2)}/mo
                        {promoPctOffList > 0 ? ` (~${promoPctOffList}% off list)` : ''}
                      </p>
                    </div>
                    <span className="font-medium tabular-nums shrink-0">−${promotionCycleAmount.toFixed(2)}</span>
                  </div>
                )}
                {showCouponInTotals && (
                  <div className="flex justify-between gap-3 text-rose-700 dark:text-rose-300">
                    <div className="min-w-0">
                      <span className="font-semibold">
                        Coupon{couponResult?.promo_name ? ` (${couponResult.promo_name})` : ''}
                      </span>
                      <p className="text-[10px] opacity-90 mt-0.5 leading-snug">
                        {couponResult?.discount_percent != null ? (
                          <>
                            {couponResult.discount_percent}% off the billed total after package promotions (subtotal $
                            {afterPackagePromoCycle.toFixed(2)})
                          </>
                        ) : couponCycleAmount > 0.005 ? (
                          <>
                            −${couponPerMonthOff.toFixed(2)}/mo × {billingPeriod} mo beyond the package rate
                          </>
                        ) : (
                          <>No extra discount vs the package rate for this term; code is still sent to Stripe.</>
                        )}
                      </p>
                    </div>
                    <span className="font-medium tabular-nums shrink-0 text-right">
                      {couponCycleAmount > 0.005 ? `−$${couponCycleAmount.toFixed(2)}` : '—'}
                    </span>
                  </div>
                )}
              </div>
              <div className="border-t border-gray-200/90 dark:border-gray-700 pt-2 flex justify-between items-baseline gap-2">
                <span className="text-sm font-bold text-gray-900 dark:text-white">Total</span>
                <span className="text-lg font-bold text-indigo-600 dark:text-indigo-400 tabular-nums">${totalDue.toFixed(2)}</span>
              </div>
              <p className="text-[10px] text-gray-500 dark:text-gray-400 leading-snug">
                {billingPeriod == null ? (
                  <>
                    Select a billing period to lock in your renewal length. Final charge is confirmed on Stripe.
                  </>
                ) : (
                  <>
                    Final amount is confirmed on Stripe. Renews at ${pricePerMonth.toFixed(2)}/mo every {billingPeriod} month
                    {billingPeriod !== 1 ? 's' : ''} until cancelled.
                  </>
                )}
              </p>
            </div>

            <div className="flex-1 min-h-8 xl:min-h-12" aria-hidden />

            <div className="rounded-2xl border border-gray-200/70 dark:border-gray-700/70 bg-white dark:bg-gray-800/95 shadow-xl shadow-indigo-100/20 dark:shadow-none ring-1 ring-gray-200/60 dark:ring-gray-700/50 p-5 sm:p-6 space-y-5 shrink-0 xl:mt-auto">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-1">Secure payment</p>
                <h2 className="text-lg sm:text-xl font-bold text-gray-900 dark:text-white">Continue to Stripe</h2>
                <p className="mt-2 text-sm text-gray-600 dark:text-gray-400 leading-relaxed">
                  Card number, billing address, and authentication (3D Secure) are handled on Stripe’s hosted checkout page.
                  We never store your full card details.
                </p>
              </div>
              <button
                type="button"
                onClick={handleContinueToStripe}
                disabled={redirecting || billingPeriod == null}
                className="w-full py-3.5 rounded-xl bg-indigo-600 hover:bg-indigo-700 disabled:bg-gray-300 disabled:text-gray-500 dark:disabled:bg-gray-700 dark:disabled:text-gray-400 text-white font-semibold text-sm transition-all flex items-center justify-center gap-2.5 shadow-lg shadow-indigo-300/30 dark:shadow-indigo-900/50"
              >
                {redirecting ? (
                  <>
                    <Loader2 className="w-4 h-4 animate-spin" />
                    Opening Stripe…
                  </>
                ) : (
                  <>
                    <Lock className="w-4 h-4" />
                    Continue to secure payment — ${totalDue.toFixed(2)}
                  </>
                )}
              </button>
              <div className="flex items-center justify-center gap-4 pt-2 flex-wrap">
                <div className="flex items-center gap-1.5 text-xs text-gray-400">
                  <Shield className="w-3.5 h-3.5" /> PCI scope reduced
                </div>
                <div className="flex items-center gap-1.5 text-xs text-gray-400">
                  <CreditCard className="w-3.5 h-3.5" /> Stripe Checkout
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ── Main Checkout Page (loads Stripe, plans, wraps Elements) */

export default function CheckoutPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const planSlug = searchParams.get('plan') || '';
  const [publishableKey, setPublishableKey] = useState<string | null>(null);
  const [hostedCheckoutAvailable, setHostedCheckoutAvailable] = useState(false);
  const [plans, setPlans] = useState<PlanDisplay[]>([]);
  const [billingCatalog, setBillingCatalog] = useState<number[] | undefined>(undefined);
  const [bypassEligible, setBypassEligible] = useState(false);
  const [loading, setLoading] = useState(true);

  const checkoutCancelled = searchParams.get('cancelled');
  const cancelLoggedRef = useRef(false);
  useEffect(() => {
    if (checkoutCancelled !== '1') return;
    toast('Checkout was cancelled. You can try again when you are ready.');
    if (cancelLoggedRef.current) return;
    cancelLoggedRef.current = true;
    logCheckoutJourney({
      step: 'stripe_returned_cancel',
      plan_slug: planSlug || undefined,
      note: 'User returned from Stripe via cancel_url without paying.',
    });
  }, [checkoutCancelled, planSlug]);

  useEffect(() => {
    (async () => {
      try {
        const [bypassRes, keyRes, plansRes] = await Promise.all([
          billingApi.getCheckoutBypassEligible().catch(() => ({ data: { eligible: false } })),
          billingApi.getStripeKey().catch(() => ({ data: { publishable_key: '' } })),
          billingApi.getPlans(),
        ]);
        setBypassEligible(!!bypassRes.data?.eligible);
        setHostedCheckoutAvailable(!!(keyRes.data as { hosted_checkout_available?: boolean })?.hosted_checkout_available);
        const pk = (keyRes.data?.publishable_key || '').trim();
        const pairingOk = (keyRes.data as { pairing_ok?: boolean })?.pairing_ok !== false;
        const fmtOk = (keyRes.data as { format_ok?: boolean })?.format_ok !== false;
        if (pk && !pairingOk) {
          toast.error(
            'Stripe keys are misconfigured: publishable and secret keys must be from the same Stripe account (Developers → API keys). Restart the backend after updating .env.',
            { duration: 8000 },
          );
        } else if (pk && !fmtOk) {
          toast.error(
            'Publishable key format looks wrong (quotes, spaces, or truncation in .env). Fix STRIPE_PUBLISHABLE_KEY and restart the backend.',
            { duration: 10000 },
          );
          setPublishableKey(pk);
        } else if (pk) {
          setPublishableKey(pk);
        }

        const rawCat = plansRes.data?.billing_period_months_catalog;
        if (Array.isArray(rawCat) && rawCat.length) {
          setBillingCatalog(rawCat.map((n: unknown) => Number(n)).filter((n: number) => Number.isFinite(n)));
        }

        const plansData = plansRes.data?.plans || {};
        const list: PlanDisplay[] = Object.entries(plansData).map(([slug, p]: [string, any]) => ({
          id: slug,
          name: p.name || slug,
          price_monthly: p.price_monthly ?? 0,
          billing_period_months: typeof p.billing_period_months === 'number' ? p.billing_period_months : 1,
          period_prices: p.period_prices && typeof p.period_prices === 'object' ? p.period_prices : undefined,
          period_list_prices: p.period_list_prices && typeof p.period_list_prices === 'object' ? p.period_list_prices : undefined,
          billing_periods_offered: Array.isArray(p.billing_periods_offered)
            ? p.billing_periods_offered
            : undefined,
          regular_price_monthly: p.regular_price_monthly ?? p.price_monthly ?? 0,
          calls: p.max_calls_per_month ?? 0,
          docs: p.max_documents ?? 0,
          features: Array.isArray(p.features) ? p.features : [],
          feature_limits: p.feature_limits || {},
          promotions: Array.isArray(p.promotions) ? p.promotions : [],
        }));
        setPlans(list);
      } catch {
        toast.error('Failed to load checkout data');
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const stripePromise = useMemo(
    () => (publishableKey ? loadStripe(publishableKey) : null),
    [publishableKey],
  );

  const selectedPlan = plans.find((p) => p.id === planSlug);

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen gap-3">
        <div className="w-10 h-10 border-4 border-indigo-200/40 border-t-indigo-600 rounded-full animate-spin" />
        <p className="text-sm text-gray-400 animate-pulse">Loading checkout...</p>
      </div>
    );
  }

  if (!planSlug || !selectedPlan) {
    return (
      <div className="flex flex-col items-center justify-center min-h-screen gap-4">
        <Package className="w-12 h-12 text-gray-300" />
        <p className="text-gray-500">No package selected. Please choose a package first.</p>
        <button
          onClick={() => navigate(-1)}
          className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 transition-colors"
        >
          Browse Packages
        </button>
      </div>
    );
  }

  if (bypassEligible) {
    return (
      <CheckoutFormNoStripe
        devBypass
        plan={selectedPlan}
        allPlans={plans}
        billingCatalog={billingCatalog}
      />
    );
  }

  if (hostedCheckoutAvailable) {
    return (
      <HostedStripeCheckout
        plan={selectedPlan}
        allPlans={plans}
        billingCatalog={billingCatalog}
      />
    );
  }

  if (!stripePromise) {
    return <CheckoutFormNoStripe plan={selectedPlan} allPlans={plans} billingCatalog={billingCatalog} />;
  }

  return (
    <Elements stripe={stripePromise}>
      <CheckoutForm plan={selectedPlan} allPlans={plans} billingCatalog={billingCatalog} />
    </Elements>
  );
}
