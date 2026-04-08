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
import { FEATURES_CATALOG } from './admin/AdminPackages';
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
  regular_price_monthly?: number;
  calls: number;
  docs: number;
  features: string[];
  feature_limits: Record<string, { value: number; unit: string }>;
  promotions?: PlanPromotion[];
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

  const [billingPeriod, setBillingPeriod] = useState<number>(plan.billing_period_months ?? 1);
  const [promoCode, setPromoCode] = useState('');
  const [promoLoading, setPromoLoading] = useState(false);
  const [promoResult, setPromoResult] = useState<{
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

  const pricePerMonth = promoResult?.valid
    ? promoResult.effective_price ?? plan.price_monthly
    : plan.price_monthly;
  const totalDue = pricePerMonth * billingPeriod;
  const discount = promoResult?.valid ? (promoResult.discount_amount ?? 0) * billingPeriod : 0;
  const subtotal = plan.price_monthly * billingPeriod;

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

  const featureLabels = useMemo(
    () =>
      plan.features
        .map((k) => FEATURES_CATALOG.find((f) => f.key === k)?.label || k)
        .slice(0, 12),
    [plan.features],
  );

  const handleApplyPromo = async () => {
    if (!promoCode.trim()) return;
    setPromoLoading(true);
    try {
      const { data } = await billingApi.validatePromo(plan.id, promoCode.trim());
      setPromoResult(data);
      if (data.valid) toast.success(`Promo "${data.promo_name}" applied!`);
      else toast.error(data.message || 'Invalid promo code');
    } catch {
      toast.error('Could not validate promo code');
      setPromoResult(null);
    } finally {
      setPromoLoading(false);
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
        promo_code: promoResult?.valid ? promoCode.trim() : undefined,
      });

      if (subData.status === 'active') {
        navigate(`/checkout/success?plan=${encodeURIComponent(plan.id)}&name=${encodeURIComponent(plan.name)}`);
      } else if (subData.status === 'requires_action' && subData.client_secret) {
        const { error: confirmError } = await stripe!.confirmCardPayment(subData.client_secret);
        if (confirmError) {
          toast.error(confirmError.message || 'Payment authentication failed');
        } else {
          navigate(`/checkout/success?plan=${encodeURIComponent(plan.id)}&name=${encodeURIComponent(plan.name)}`);
        }
      } else {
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
            onClick={() => navigate('/billing')}
            className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 dark:text-gray-400 dark:hover:text-gray-200 transition-colors"
          >
            <ArrowLeft className="w-4 h-4" /> Back to Billing
          </button>
          <div className="flex items-center gap-1.5 text-xs text-gray-400">
            <Lock className="w-3.5 h-3.5" />
            <span>Secured by Stripe — 256-bit SSL</span>
          </div>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 lg:py-12">
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-8 lg:gap-12">

          {/* ── LEFT COLUMN: Order Summary ────────────────── */}
          <div className="lg:col-span-2 space-y-6">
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
                {featureLabels.map((f, i) => (
                  <li key={i} className="py-2.5 flex items-center gap-2.5 text-sm text-gray-700 dark:text-gray-300">
                    <Check className="w-4 h-4 text-emerald-500 shrink-0" />
                    {f}
                  </li>
                ))}
                {plan.features.length > 12 && (
                  <li className="py-2.5 text-xs text-gray-400">
                    +{plan.features.length - 12} more features
                  </li>
                )}
              </ul>
              {/* Limits */}
              {Object.keys(plan.feature_limits || {}).length > 0 && (
                <div className="border-t border-gray-100 dark:border-gray-700/70 px-5 py-3 bg-gray-50/50 dark:bg-gray-900/20">
                  <p className="text-[10px] uppercase tracking-wider text-gray-400 mb-2 font-semibold">Limits</p>
                  <div className="flex flex-wrap gap-2">
                    {Object.entries(plan.feature_limits).slice(0, 6).map(([k, lim]) => {
                      const label = FEATURES_CATALOG.find((f) => f.key === k)?.label || k;
                      return (
                        <span key={k} className="inline-flex items-center gap-1 rounded-full bg-blue-50 dark:bg-blue-900/20 px-2.5 py-1 text-[11px] font-medium text-blue-700 dark:text-blue-300">
                          {lim.value > 0 ? lim.value.toLocaleString() : '∞'} {lim.unit} — {label}
                        </span>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            {/* Billing period selector */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5">
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-3">Billing period</h3>
              <div className="grid grid-cols-5 gap-2">
                {[1, 3, 6, 9, 12].map((m) => {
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

            {/* Promo code */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5">
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-1.5">
                <Tag className="w-4 h-4 text-rose-500" /> Promo code
              </h3>
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Enter code"
                  value={promoCode}
                  onChange={(e) => { setPromoCode(e.target.value); setPromoResult(null); }}
                  className="flex-1 px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                />
                <button
                  type="button"
                  onClick={handleApplyPromo}
                  disabled={promoLoading || !promoCode.trim()}
                  className="px-4 py-2.5 rounded-xl bg-gray-900 dark:bg-white text-white dark:text-gray-900 text-sm font-medium hover:bg-gray-800 dark:hover:bg-gray-100 disabled:opacity-50 transition-colors"
                >
                  {promoLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Apply'}
                </button>
              </div>
              {promoResult?.valid && (
                <div className="mt-3 flex items-center gap-2 rounded-lg bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-700/50 px-3 py-2">
                  <Check className="w-4 h-4 text-emerald-600" />
                  <span className="text-xs font-medium text-emerald-700 dark:text-emerald-300">
                    "{promoResult.promo_name}" — saves ${(promoResult.discount_amount ?? 0).toFixed(2)}/mo
                  </span>
                </div>
              )}
              {promoResult && !promoResult.valid && (
                <p className="mt-2 text-xs text-red-500">{promoResult.message || 'Invalid promo code'}</p>
              )}
            </div>

            {/* Price breakdown */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5 space-y-3">
              <div className="flex justify-between text-sm text-gray-600 dark:text-gray-300">
                <span>Subtotal ({billingPeriod} mo × ${plan.price_monthly.toFixed(2)})</span>
                <span className="font-medium">${subtotal.toFixed(2)}</span>
              </div>
              {discount > 0 && (
                <div className="flex justify-between text-sm text-emerald-600 dark:text-emerald-400">
                  <span>Promo discount</span>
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

  const [billingPeriod, setBillingPeriod] = useState<number>(plan.billing_period_months ?? 1);
  const [promoCode, setPromoCode] = useState('');
  const [promoLoading, setPromoLoading] = useState(false);
  const [promoResult, setPromoResult] = useState<{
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

  const pricePerMonth = promoResult?.valid
    ? promoResult.effective_price ?? plan.price_monthly
    : plan.price_monthly;
  const totalDue = pricePerMonth * billingPeriod;
  const discount = promoResult?.valid ? (promoResult.discount_amount ?? 0) * billingPeriod : 0;
  const subtotal = plan.price_monthly * billingPeriod;

  const featureLabels = useMemo(
    () =>
      plan.features
        .map((k) => FEATURES_CATALOG.find((f) => f.key === k)?.label || k)
        .slice(0, 12),
    [plan.features],
  );

  const handleApplyPromo = async () => {
    if (!promoCode.trim()) return;
    setPromoLoading(true);
    try {
      const { data } = await billingApi.validatePromo(plan.id, promoCode.trim());
      setPromoResult(data);
      if (data.valid) toast.success(`Promo "${data.promo_name}" applied!`);
      else toast.error(data.message || 'Invalid promo code');
    } catch {
      toast.error('Could not validate promo code');
      setPromoResult(null);
    } finally {
      setPromoLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gradient-to-br from-slate-50 via-white to-indigo-50/30 dark:from-gray-950 dark:via-gray-900 dark:to-indigo-950/20">
      {/* Top bar */}
      <div className="border-b border-gray-200/80 dark:border-gray-800 bg-white/80 dark:bg-gray-900/80 backdrop-blur-lg sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3 flex items-center justify-between">
          <button
            type="button"
            onClick={() => navigate('/billing')}
            className="flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 dark:text-gray-400 dark:hover:text-gray-200 transition-colors"
          >
            <ArrowLeft className="w-4 h-4" /> Back to Billing
          </button>
          <div className="flex items-center gap-1.5 text-xs text-gray-400">
            <Lock className="w-3.5 h-3.5" />
            <span>Secured by Stripe — 256-bit SSL</span>
          </div>
        </div>
      </div>

      <div className="max-w-6xl mx-auto px-4 sm:px-6 py-8 lg:py-12">
        <div className="grid grid-cols-1 lg:grid-cols-5 gap-8 lg:gap-12">

          {/* ── LEFT COLUMN: Order Summary ────────────────── */}
          <div className="lg:col-span-2 space-y-6">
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
                {featureLabels.map((f, i) => (
                  <li key={i} className="py-2.5 flex items-center gap-2.5 text-sm text-gray-700 dark:text-gray-300">
                    <Check className="w-4 h-4 text-emerald-500 shrink-0" />
                    {f}
                  </li>
                ))}
                {plan.features.length > 12 && (
                  <li className="py-2.5 text-xs text-gray-400">+{plan.features.length - 12} more features</li>
                )}
              </ul>
              {Object.keys(plan.feature_limits || {}).length > 0 && (
                <div className="border-t border-gray-100 dark:border-gray-700/70 px-5 py-3 bg-gray-50/50 dark:bg-gray-900/20">
                  <p className="text-[10px] uppercase tracking-wider text-gray-400 mb-2 font-semibold">Limits</p>
                  <div className="flex flex-wrap gap-2">
                    {Object.entries(plan.feature_limits).slice(0, 6).map(([k, lim]) => {
                      const label = FEATURES_CATALOG.find((f) => f.key === k)?.label || k;
                      return (
                        <span key={k} className="inline-flex items-center gap-1 rounded-full bg-blue-50 dark:bg-blue-900/20 px-2.5 py-1 text-[11px] font-medium text-blue-700 dark:text-blue-300">
                          {lim.value > 0 ? lim.value.toLocaleString() : '∞'} {lim.unit} — {label}
                        </span>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>

            {/* Billing period selector */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5">
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-3">Billing period</h3>
              <div className="grid grid-cols-5 gap-2">
                {[1, 3, 6, 9, 12].map((m) => {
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

            {/* Promo code */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5">
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-1.5">
                <Tag className="w-4 h-4 text-rose-500" /> Promo code
              </h3>
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Enter code"
                  value={promoCode}
                  onChange={(e) => { setPromoCode(e.target.value); setPromoResult(null); }}
                  className="flex-1 px-3.5 py-2.5 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 text-sm focus:ring-2 focus:ring-indigo-500/30 focus:border-indigo-500 outline-none"
                />
                <button
                  type="button"
                  onClick={handleApplyPromo}
                  disabled={promoLoading || !promoCode.trim()}
                  className="px-4 py-2.5 rounded-xl bg-gray-900 dark:bg-white text-white dark:text-gray-900 text-sm font-medium hover:bg-gray-800 dark:hover:bg-gray-100 disabled:opacity-50 transition-colors"
                >
                  {promoLoading ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Apply'}
                </button>
              </div>
              {promoResult?.valid && (
                <div className="mt-3 flex items-center gap-2 rounded-lg bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-700/50 px-3 py-2">
                  <Check className="w-4 h-4 text-emerald-600" />
                  <span className="text-xs font-medium text-emerald-700 dark:text-emerald-300">
                    "{promoResult.promo_name}" — saves ${(promoResult.discount_amount ?? 0).toFixed(2)}/mo
                  </span>
                </div>
              )}
              {promoResult && !promoResult.valid && (
                <p className="mt-2 text-xs text-red-500">{promoResult.message || 'Invalid promo code'}</p>
              )}
            </div>

            {/* Price breakdown */}
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5 space-y-3">
              <div className="flex justify-between text-sm text-gray-600 dark:text-gray-300">
                <span>Subtotal ({billingPeriod} mo × ${plan.price_monthly.toFixed(2)})</span>
                <span className="font-medium">${subtotal.toFixed(2)}</span>
              </div>
              {discount > 0 && (
                <div className="flex justify-between text-sm text-emerald-600 dark:text-emerald-400">
                  <span>Promo discount</span>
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
          onClick={() => navigate('/billing')}
          className="px-4 py-2 rounded-xl bg-indigo-600 text-white text-sm font-medium hover:bg-indigo-700 transition-colors"
        >
          Go to Billing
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
