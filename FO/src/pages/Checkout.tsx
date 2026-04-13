import { useEffect, useState, useMemo } from 'react';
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
  CreditCard, ArrowLeft, ChevronDown,
} from 'lucide-react';
import { billingApi } from '../services/api';
import { useAuthStore } from '../store/authStore';
import { buildPlanFeatureRows } from '../utils/planFeatureRows';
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
  regular_price_monthly?: number;
  calls: number;
  docs: number;
  features: string[];
  feature_limits: Record<string, { value: number; unit: string }>;
  promotions?: PlanPromotion[];
}

const CHECKOUT_BILLING_PERIODS = [1, 3, 9, 12] as const;

function monthlyForCheckoutPlan(plan: PlanDisplay, months: number): number {
  const pp = plan.period_prices;
  if (pp && typeof pp === 'object' && pp[String(months)] != null) {
    return Number(pp[String(months)]);
  }
  return plan.price_monthly;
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
}: {
  plan: PlanDisplay;
  allPlans: PlanDisplay[];
}) {
  const stripe = useStripe();
  const elements = useElements();
  const navigate = useNavigate();
  const updateUser = useAuthStore((s) => s.updateUser);

  const [billingPeriod, setBillingPeriod] = useState<number>(() => {
    const d = plan.billing_period_months ?? 1;
    return CHECKOUT_BILLING_PERIODS.includes(d as (typeof CHECKOUT_BILLING_PERIODS)[number]) ? d : 1;
  });
  const [couponCode, setCouponCode] = useState('');
  const [couponLoading, setCouponLoading] = useState(false);
  const [couponResult, setCouponResult] = useState<{
    valid: boolean;
    promo_name?: string;
    discount_amount?: number;
    effective_price?: number;
    original_price?: number;
    message?: string;
  } | null>(null);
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
  const discount = couponResult?.valid ? (couponResult.discount_amount ?? 0) * billingPeriod : 0;
  const subtotal = baseMonthly * billingPeriod;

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

  const featureRows = useMemo(
    () => buildPlanFeatureRows(plan.features, plan.feature_limits || {}),
    [plan.features, plan.feature_limits],
  );

  const handleApplyCoupon = async () => {
    if (!couponCode.trim()) return;
    setCouponLoading(true);
    try {
      const { data } = await billingApi.validatePromo(plan.id, couponCode.trim());
      setCouponResult(data);
      if (data.valid) toast.success(`Coupon "${data.promo_name}" applied!`);
      else toast.error(data.message || 'Invalid coupon code');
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
        toast.error(setupError.message || 'Card verification failed');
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
      const { data: subData } = await billingApi.subscribe({
        plan: plan.id,
        billing_period_months: billingPeriod,
        payment_method_id: paymentMethodId,
        promo_code: couponResult?.valid ? couponCode.trim() : undefined,
      });

      if (subData.status === 'active') {
        updateUser({ subscription_plan: plan.id });
        navigate(`/checkout/success?plan=${encodeURIComponent(plan.id)}&name=${encodeURIComponent(plan.name)}`);
      } else if (subData.status === 'requires_action' && subData.client_secret) {
        const { error: confirmError } = await stripe!.confirmCardPayment(subData.client_secret);
        if (confirmError) {
          toast.error(confirmError.message || 'Payment authentication failed');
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
      toast.error(err.response?.data?.detail || err.message || 'Checkout failed');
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

      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 lg:py-12">
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-8 lg:gap-12">

          {/* ── LEFT COLUMN: Order Summary (scrollable on desktop) ────────────────── */}
          <div className="lg:col-span-2 space-y-6 lg:max-h-[calc(100vh-7rem)] lg:overflow-y-auto lg:pr-2 lg:pb-2 overscroll-contain [scrollbar-gutter:stable]">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600 dark:text-indigo-400 mb-1">Order Summary</p>
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
                {plan.name}
              </h1>
            </div>

            {/* Package features */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm overflow-hidden">
              <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-700/70 bg-gradient-to-r from-indigo-50/50 to-transparent dark:from-indigo-900/10">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-600 dark:text-indigo-400">
                    <Package className="w-4.5 h-4.5" />
                  </div>
                  <div>
                    <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Package features</h3>
                    <p className="text-xs text-gray-500 dark:text-gray-400">{plan.features.length} features included</p>
                  </div>
                </div>
              </div>
              <ul className="divide-y divide-gray-100 dark:divide-gray-700/50 px-5">
                {featureRows.map((row) => (
                  <li
                    key={row.key}
                    className="py-2.5 flex items-start justify-between gap-3 text-sm text-gray-700 dark:text-gray-300"
                  >
                    <span className="flex items-start gap-2.5 min-w-0">
                      <Check className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" />
                      <span className="leading-snug">{row.label}</span>
                    </span>
                    {row.limitText ? (
                      <span className="shrink-0 text-xs font-medium tabular-nums text-indigo-600 dark:text-indigo-400 text-right max-w-[45%]">
                        {row.limitText}
                      </span>
                    ) : (
                      <span className="shrink-0 text-xs text-gray-400 dark:text-gray-500">—</span>
                    )}
                  </li>
                ))}
              </ul>
            </div>

            {/* Billing period selector */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5">
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-3">Billing period</h3>
              <div className="grid grid-cols-4 gap-2">
                {CHECKOUT_BILLING_PERIODS.map((m) => {
                  const isActive = billingPeriod === m;
                  return (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setBillingPeriod(m)}
                      className={`py-2.5 rounded-xl text-sm font-semibold transition-all ${
                        isActive
                          ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-300/30 dark:shadow-indigo-900/50 scale-105'
                          : 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600'
                      }`}
                    >
                      {m} mo
                    </button>
                  );
                })}
              </div>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-2">
                Billed every {billingPeriod} month{billingPeriod !== 1 ? 's' : ''}. Cancel anytime.
              </p>
            </div>

            {/* Coupon code — codes from Admin → Promotions → Coupon codes (separate from package promo price) */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5">
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-1.5">
                <Tag className="w-4 h-4 text-rose-500" /> Use coupon code
              </h3>
              <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                Enter a code you created under Promotions → Coupon codes.
              </p>
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Enter coupon code"
                  aria-label="Coupon code"
                  value={couponCode}
                  onChange={(e) => { setCouponCode(e.target.value); setCouponResult(null); }}
                  className="flex-1 px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                />
                <button
                  type="button"
                  onClick={handleApplyCoupon}
                  disabled={couponLoading || !couponCode.trim()}
                  className="px-4 py-2.5 rounded-xl bg-gray-900 dark:bg-white text-white dark:text-gray-900 text-sm font-medium hover:bg-gray-800 dark:hover:bg-gray-100 disabled:opacity-50 transition-colors"
                >
                  {couponLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Apply'}
                </button>
              </div>
              {couponResult?.valid && (
                <div className="mt-3 flex items-center gap-2 rounded-lg bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-700/50 px-3 py-2">
                  <Check className="w-4 h-4 text-emerald-600" />
                  <span className="text-xs font-medium text-emerald-700 dark:text-emerald-300">
                    Coupon &quot;{couponResult.promo_name}&quot; applied — saves ${(couponResult.discount_amount ?? 0).toFixed(2)}/mo
                  </span>
                </div>
              )}
              {couponResult && !couponResult.valid && (
                <p className="mt-2 text-xs text-red-500">{couponResult.message || 'Invalid coupon code'}</p>
              )}
            </div>

            {/* Price breakdown */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5 space-y-3">
              <div className="flex justify-between text-sm text-gray-600 dark:text-gray-300">
                <span>Subtotal ({billingPeriod} mo × ${baseMonthly.toFixed(2)})</span>
                <span className="font-medium">${subtotal.toFixed(2)}</span>
              </div>
              {discount > 0 && (
                <div className="flex justify-between text-sm text-emerald-600 dark:text-emerald-400">
                  <span>Coupon discount</span>
                  <span className="font-medium">-${discount.toFixed(2)}</span>
                </div>
              )}
              <div className="border-t border-gray-200 dark:border-gray-700 pt-3 flex justify-between">
                <span className="text-base font-bold text-gray-900 dark:text-white">Total due today</span>
                <span className="text-xl font-bold text-indigo-600 dark:text-indigo-400">${totalDue.toFixed(2)}</span>
              </div>
              <p className="text-[11px] text-gray-400">
                Renews at ${pricePerMonth.toFixed(2)}/mo every {billingPeriod} month{billingPeriod !== 1 ? 's' : ''} until cancelled.
              </p>
            </div>
          </div>

          {/* ── RIGHT COLUMN: Payment Form ────────────────── */}
          <div className="lg:col-span-3">
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-lg shadow-gray-200/40 dark:shadow-none p-6 sm:p-8 space-y-6">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-1">Payment details</p>
                <h2 className="text-xl font-bold text-gray-900 dark:text-white">Complete your order</h2>
              </div>

              {/* Personal info */}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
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
              <div className="space-y-4">
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                  <CreditCard className="w-4 h-4 text-indigo-500" /> Card information
                </h3>
                <div className="rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
                  <div className="px-3.5 py-3 bg-white dark:bg-gray-900">
                    <CardNumberElement
                      options={{ ...ELEMENT_OPTS, placeholder: '1234 1234 1234 1234' }}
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
              <div className="space-y-4">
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
}: {
  plan: PlanDisplay;
  allPlans: PlanDisplay[];
}) {
  const navigate = useNavigate();

  const [billingPeriod, setBillingPeriod] = useState<number>(() => {
    const d = plan.billing_period_months ?? 1;
    return CHECKOUT_BILLING_PERIODS.includes(d as (typeof CHECKOUT_BILLING_PERIODS)[number]) ? d : 1;
  });
  const [couponCode, setCouponCode] = useState('');
  const [couponLoading, setCouponLoading] = useState(false);
  const [couponResult, setCouponResult] = useState<{
    valid: boolean;
    promo_name?: string;
    discount_amount?: number;
    effective_price?: number;
    original_price?: number;
    message?: string;
  } | null>(null);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [address, setAddress] = useState({ line1: '', line2: '', city: '', state: '', postal: '', country: 'US' });

  const baseMonthly = monthlyForCheckoutPlan(plan, billingPeriod);
  const pricePerMonth = couponResult?.valid
    ? couponResult.effective_price ?? baseMonthly
    : baseMonthly;
  const totalDue = pricePerMonth * billingPeriod;
  const discount = couponResult?.valid ? (couponResult.discount_amount ?? 0) * billingPeriod : 0;
  const subtotal = baseMonthly * billingPeriod;

  const featureRows = useMemo(
    () => buildPlanFeatureRows(plan.features, plan.feature_limits || {}),
    [plan.features, plan.feature_limits],
  );

  const handleApplyCoupon = async () => {
    if (!couponCode.trim()) return;
    setCouponLoading(true);
    try {
      const { data } = await billingApi.validatePromo(plan.id, couponCode.trim());
      setCouponResult(data);
      if (data.valid) toast.success(`Coupon "${data.promo_name}" applied!`);
      else toast.error(data.message || 'Invalid coupon code');
    } catch {
      toast.error('Could not validate coupon code');
      setCouponResult(null);
    } finally {
      setCouponLoading(false);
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
            <Lock className="w-3.5 h-3.5" />
            <span>Secured by Stripe — 256-bit SSL</span>
          </div>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 lg:py-12">
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-8 lg:gap-12">

          {/* ── LEFT COLUMN: Order Summary (scrollable on desktop) ────────────────── */}
          <div className="lg:col-span-2 space-y-6 lg:max-h-[calc(100vh-7rem)] lg:overflow-y-auto lg:pr-2 lg:pb-2 overscroll-contain [scrollbar-gutter:stable]">
            <div>
              <p className="text-xs font-semibold uppercase tracking-wider text-indigo-600 dark:text-indigo-400 mb-1">Order Summary</p>
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{plan.name}</h1>
            </div>

            {/* Package features */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm overflow-hidden">
              <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-700/70 bg-gradient-to-r from-indigo-50/50 to-transparent dark:from-indigo-900/10">
                <div className="flex items-center gap-2.5">
                  <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-indigo-500/10 text-indigo-600 dark:text-indigo-400">
                    <Package className="w-4.5 h-4.5" />
                  </div>
                  <div>
                    <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Package features</h3>
                    <p className="text-xs text-gray-500 dark:text-gray-400">{plan.features.length} features included</p>
                  </div>
                </div>
              </div>
              <ul className="divide-y divide-gray-100 dark:divide-gray-700/50 px-5">
                {featureRows.map((row) => (
                  <li
                    key={row.key}
                    className="py-2.5 flex items-start justify-between gap-3 text-sm text-gray-700 dark:text-gray-300"
                  >
                    <span className="flex items-start gap-2.5 min-w-0">
                      <Check className="w-4 h-4 text-emerald-500 shrink-0 mt-0.5" />
                      <span className="leading-snug">{row.label}</span>
                    </span>
                    {row.limitText ? (
                      <span className="shrink-0 text-xs font-medium tabular-nums text-indigo-600 dark:text-indigo-400 text-right max-w-[45%]">
                        {row.limitText}
                      </span>
                    ) : (
                      <span className="shrink-0 text-xs text-gray-400 dark:text-gray-500">—</span>
                    )}
                  </li>
                ))}
              </ul>
            </div>

            {/* Billing period selector */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5">
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-3">Billing period</h3>
              <div className="grid grid-cols-4 gap-2">
                {CHECKOUT_BILLING_PERIODS.map((m) => {
                  const isActive = billingPeriod === m;
                  return (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setBillingPeriod(m)}
                      className={`py-2.5 rounded-xl text-sm font-semibold transition-all ${
                        isActive
                          ? 'bg-indigo-600 text-white shadow-lg shadow-indigo-300/30 dark:shadow-indigo-900/50 scale-105'
                          : 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600'
                      }`}
                    >
                      {m} mo
                    </button>
                  );
                })}
              </div>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-2">
                Billed every {billingPeriod} month{billingPeriod !== 1 ? 's' : ''}. Cancel anytime.
              </p>
            </div>

            {/* Coupon code — codes from Admin → Promotions → Coupon codes (separate from package promo price) */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5">
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-1.5">
                <Tag className="w-4 h-4 text-rose-500" /> Use coupon code
              </h3>
              <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                Enter a code you created under Promotions → Coupon codes.
              </p>
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Enter coupon code"
                  aria-label="Coupon code"
                  value={couponCode}
                  onChange={(e) => { setCouponCode(e.target.value); setCouponResult(null); }}
                  className="flex-1 px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                />
                <button
                  type="button"
                  onClick={handleApplyCoupon}
                  disabled={couponLoading || !couponCode.trim()}
                  className="px-4 py-2.5 rounded-xl bg-gray-900 dark:bg-white text-white dark:text-gray-900 text-sm font-medium hover:bg-gray-800 dark:hover:bg-gray-100 disabled:opacity-50 transition-colors"
                >
                  {couponLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Apply'}
                </button>
              </div>
              {couponResult?.valid && (
                <div className="mt-3 flex items-center gap-2 rounded-lg bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-700/50 px-3 py-2">
                  <Check className="w-4 h-4 text-emerald-600" />
                  <span className="text-xs font-medium text-emerald-700 dark:text-emerald-300">
                    Coupon &quot;{couponResult.promo_name}&quot; applied — saves ${(couponResult.discount_amount ?? 0).toFixed(2)}/mo
                  </span>
                </div>
              )}
              {couponResult && !couponResult.valid && (
                <p className="mt-2 text-xs text-red-500">{couponResult.message || 'Invalid coupon code'}</p>
              )}
            </div>

            {/* Price breakdown */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5 space-y-3">
              <div className="flex justify-between text-sm text-gray-600 dark:text-gray-300">
                <span>Subtotal ({billingPeriod} mo × ${baseMonthly.toFixed(2)})</span>
                <span className="font-medium">${subtotal.toFixed(2)}</span>
              </div>
              {discount > 0 && (
                <div className="flex justify-between text-sm text-emerald-600 dark:text-emerald-400">
                  <span>Coupon discount</span>
                  <span className="font-medium">-${discount.toFixed(2)}</span>
                </div>
              )}
              <div className="border-t border-gray-200 dark:border-gray-700 pt-3 flex justify-between">
                <span className="text-base font-bold text-gray-900 dark:text-white">Total due today</span>
                <span className="text-xl font-bold text-indigo-600 dark:text-indigo-400">${totalDue.toFixed(2)}</span>
              </div>
              <p className="text-[11px] text-gray-400">
                Renews at ${pricePerMonth.toFixed(2)}/mo every {billingPeriod} month{billingPeriod !== 1 ? 's' : ''} until cancelled.
              </p>
            </div>
          </div>

          {/* ── RIGHT COLUMN: Payment Form ────────────────── */}
          <div className="lg:col-span-3">
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-lg shadow-gray-200/40 dark:shadow-none p-6 sm:p-8 space-y-6">
              <div>
                <p className="text-xs font-semibold uppercase tracking-wider text-gray-400 mb-1">Payment details</p>
                <h2 className="text-xl font-bold text-gray-900 dark:text-white">Complete your order</h2>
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
  const [stripePromise, setStripePromise] = useState<Promise<StripeType | null> | null>(null);
  const [plans, setPlans] = useState<PlanDisplay[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    (async () => {
      try {
        const [keyRes, plansRes] = await Promise.all([
          billingApi.getStripeKey().catch(() => ({ data: { publishable_key: '' } })),
          billingApi.getPlans(),
        ]);
        const pk = keyRes.data?.publishable_key;
        if (pk) setStripePromise(loadStripe(pk));

        const plansData = plansRes.data?.plans || {};
        const list: PlanDisplay[] = Object.entries(plansData).map(([slug, p]: [string, any]) => ({
          id: slug,
          name: p.name || slug,
          price_monthly: p.price_monthly ?? 0,
          billing_period_months: typeof p.billing_period_months === 'number' ? p.billing_period_months : 1,
          period_prices: p.period_prices && typeof p.period_prices === 'object' ? p.period_prices : undefined,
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

  if (!stripePromise) {
    return <CheckoutFormNoStripe plan={selectedPlan} allPlans={plans} />;
  }

  return (
    <Elements stripe={stripePromise}>
      <CheckoutForm plan={selectedPlan} allPlans={plans} />
    </Elements>
  );
}
