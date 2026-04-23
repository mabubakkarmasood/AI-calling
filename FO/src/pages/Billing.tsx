import { useCallback, useEffect, useMemo, useState } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import {
  Check, Loader2, CreditCard, BarChart3, DollarSign,
  RefreshCw, Calendar, Package, ShoppingCart, Plus, Zap, Tag,
} from 'lucide-react';
import { billingApi } from '../services/api';
import { tenantApi } from '../services/api';
import toast from 'react-hot-toast';
import type { Tenant } from '../types';
import { useAuthStore } from '../store/authStore';
import { planSlugsEqual, resolveEffectiveSubscriptionPlanSlug } from '../utils/checkoutPlanMerge';
import { FEATURES_CATALOG } from './admin/AdminPackages';
import PlanPeriodPriceBreakdown from '../components/billing/PlanPeriodPriceBreakdown';

interface PlanPromotion {
  id: string;
  name: string;
  description?: string | null;
  starts_at: string | null;
  ends_at: string | null;
  status: string;
  promo_price_monthly?: number | null;
  promo_price_annually?: number | null;
  regular_price_monthly?: number;
  regular_price_annually?: number | null;
}

interface PlanDisplay {
  id: string;
  name: string;
  price_monthly: number;
  billing_period_months?: number;
  price_annually?: number;
  regular_price_monthly?: number;
  regular_price_annually?: number | null;
  period_prices?: Record<string, number>;
  period_list_prices?: Record<string, number>;
  billing_periods_offered?: number[];
  calls: number;
  docs: number;
  features: string[];
  feature_limits: Record<string, { value: number; unit: string }>;
  promotions?: PlanPromotion[];
}

interface AddonDisplay {
  id: string;
  slug: string;
  feature_key: string;
  name: string;
  description?: string;
  unit: string;
  quantity: number;
  price: number;
  individual_price?: number;
}

export default function Billing() {
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [plans, setPlans] = useState<PlanDisplay[]>([]);
  const [addons, setAddons] = useState<AddonDisplay[]>([]);
  const [usage, setUsage] = useState<any>(null);
  const [summary, setSummary] = useState<{ spending: number; current_balance: number; auto_renewal: boolean; next_billing_date: string | null } | null>(null);
  const [loading, setLoading] = useState(true);
  const [openingPortal, setOpeningPortal] = useState(false);
  const [togglingRenewal, setTogglingRenewal] = useState(false);
  const [buyingAddon, setBuyingAddon] = useState<string | null>(null);
  const [builderFeatures, setBuilderFeatures] = useState<Set<string>>(new Set());
  const [showBuilder, setShowBuilder] = useState(false);
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const loadData = useCallback(async () => {
    setLoading(true);
    try {
      const [tenantRes, usageRes, summaryRes, plansRes, addonsRes] = await Promise.all([
        tenantApi.getCurrent(),
        billingApi.getUsage(),
        billingApi.getSummary().catch(() => ({ data: null })),
        billingApi.getPlans().catch(() => ({ data: { plans: {} } })),
        billingApi.getAddons().catch(() => ({ data: [] })),
      ]);
      setTenant(tenantRes.data);
      setUsage(usageRes.data);
      setSummary(summaryRes.data);

      const plansData = plansRes.data?.plans || {};
      const list: PlanDisplay[] = Object.entries(plansData).map(([slug, p]: [string, any]) => ({
        id: slug,
        name: p.name || slug,
        price_monthly: p.price_monthly ?? 0,
        billing_period_months: typeof p.billing_period_months === 'number' ? p.billing_period_months : 1,
        price_annually: p.price_annually ?? undefined,
        regular_price_monthly: p.regular_price_monthly ?? p.price_monthly ?? 0,
        regular_price_annually: p.regular_price_annually ?? p.price_annually ?? undefined,
        period_prices: p.period_prices && typeof p.period_prices === 'object' ? p.period_prices : undefined,
        period_list_prices: p.period_list_prices && typeof p.period_list_prices === 'object' ? p.period_list_prices : undefined,
        billing_periods_offered: Array.isArray(p.billing_periods_offered) ? p.billing_periods_offered : undefined,
        calls: p.max_calls_per_month ?? 0,
        docs: p.max_documents ?? 0,
        features: Array.isArray(p.features) ? p.features : [],
        feature_limits: p.feature_limits || {},
        promotions: Array.isArray(p.promotions) ? p.promotions : [],
      }));
      const paidOnly = list.filter((p) => p.id !== 'free');
      setPlans(paidOnly.sort((a, b) => a.price_monthly - b.price_monthly));
      setAddons(addonsRes.data || []);
    } catch {
      toast.error('Failed to load billing data');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    const success = searchParams.get('success');
    const cancelled = searchParams.get('cancelled');
    if (success === '1') {
      toast.success('Subscription updated successfully!');
      void loadData().finally(() => {
        setSearchParams({});
      });
    } else if (cancelled === '1') {
      toast('Checkout cancelled');
      setSearchParams({});
    }
  }, [searchParams, setSearchParams, loadData]);

  const authPlan = useAuthStore((s) => s.user?.subscription_plan);
  const currentPlan = useMemo(
    () => resolveEffectiveSubscriptionPlanSlug(tenant, authPlan),
    [tenant, authPlan],
  );

  const handleUpgrade = (planId: string) => {
    navigate(`/checkout?plan=${encodeURIComponent(planId)}`);
  };

  const handleBuyAddon = async (slug: string) => {
    setBuyingAddon(slug);
    try {
      const { data } = await billingApi.createAddonCheckout(slug, 1);
      if (data.checkout_url) window.location.href = data.checkout_url;
      else toast.error('Addon checkout not available');
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to start add-on checkout');
    } finally {
      setBuyingAddon(null);
    }
  };

  const handleToggleAutoRenewal = async (enabled: boolean) => {
    if (currentPlan === 'free') return;
    setTogglingRenewal(true);
    try {
      await billingApi.setAutoRenewal(enabled);
      setSummary((s) => s ? { ...s, auto_renewal: enabled } : null);
      toast.success(enabled ? 'Auto-renewal turned on' : 'Auto-renewal turned off');
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to update auto-renewal');
    } finally {
      setTogglingRenewal(false);
    }
  };

  const handleOpenPortal = async () => {
    setOpeningPortal(true);
    try {
      const { data } = await billingApi.createPortal();
      if (data.portal_url) window.location.href = data.portal_url;
      else toast.error('Billing portal not available');
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to open billing portal');
    } finally {
      setOpeningPortal(false);
    }
  };

  const toggleBuilderFeature = (key: string) => {
    setBuilderFeatures((prev) => {
      const next = new Set(prev);
      next.has(key) ? next.delete(key) : next.add(key);
      return next;
    });
  };

  // Calculate custom builder price from individual_price of selected features
  const builderPrice = Array.from(builderFeatures).reduce((sum, key) => {
    const addon = addons.find((a) => a.feature_key === key && a.individual_price);
    return sum + (addon?.individual_price ?? 0);
  }, 0);

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[400px] gap-3">
        <div className="relative">
          <div className="w-10 h-10 border-4 border-primary-200/40 border-t-primary-600 rounded-full animate-spin" />
          <div className="absolute inset-0 w-10 h-10 border-4 border-transparent border-b-purple-400/50 rounded-full animate-spin" style={{ animationDirection: 'reverse', animationDuration: '1.5s' }} />
        </div>
        <p className="text-sm text-gray-400 animate-pulse">Loading...</p>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Billing</h1>
        <p className="text-gray-600 dark:text-gray-300 mt-1">Manage your subscription, usage, and add-ons</p>
      </div>

      {/* Summary cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        <div className="card">
          <div className="flex items-center gap-2 mb-2">
            <DollarSign className="w-5 h-5 text-primary-600" />
            <h3 className="font-semibold text-gray-900 dark:text-white">Spending</h3>
          </div>
          <p className="text-2xl font-bold text-gray-900 dark:text-white">${(summary?.spending ?? 0).toFixed(2)}</p>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Next invoice amount</p>
        </div>
        <div className="card">
          <div className="flex items-center gap-2 mb-2">
            <CreditCard className="w-5 h-5 text-emerald-600" />
            <h3 className="font-semibold text-gray-900 dark:text-white">Current Balance</h3>
          </div>
          <p className="text-2xl font-bold text-gray-900 dark:text-white">${(summary?.current_balance ?? 0).toFixed(2)}</p>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Account credit</p>
        </div>
        <div className="card">
          <div className="flex items-center justify-between gap-2 mb-2">
            <div className="flex items-center gap-2">
              <RefreshCw className="w-5 h-5 text-blue-600" />
              <h3 className="font-semibold text-gray-900 dark:text-white">Auto-Renewal</h3>
            </div>
            {currentPlan !== 'free' && (
              <button
                onClick={() => handleToggleAutoRenewal(!summary?.auto_renewal)}
                disabled={togglingRenewal}
                className={`relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors focus:outline-none focus:ring-2 focus:ring-primary-500 focus:ring-offset-2 ${
                  summary?.auto_renewal ? 'bg-primary-600' : 'bg-gray-200 dark:bg-gray-600'
                }`}
              >
                <span className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow ring-0 transition ${summary?.auto_renewal ? 'translate-x-5' : 'translate-x-1'}`} />
              </button>
            )}
          </div>
          <p className="text-lg font-bold text-gray-900 dark:text-white">{summary?.auto_renewal ? 'On' : 'Off'}</p>
          {summary?.next_billing_date && (
            <p className="text-xs text-gray-500 mt-0.5 flex items-center gap-1">
              <Calendar className="w-3 h-3" /> Next: {summary.next_billing_date}
            </p>
          )}
          {currentPlan === 'free' && <p className="text-xs text-gray-500 mt-1">Subscribe to manage auto-renewal</p>}
        </div>
      </div>

      {/* Current plan & Usage */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="card">
          <h3 className="font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-2">
            <CreditCard className="w-5 h-5 text-primary-600" /> Current Package
          </h3>
          <p className="text-2xl font-bold text-gray-900 dark:text-white capitalize">
            {plans.find((p) => planSlugsEqual(p.id, currentPlan))?.name || currentPlan}
          </p>
          {currentPlan !== 'free' && (() => {
            const cp = plans.find((p) => planSlugsEqual(p.id, currentPlan));
            const bpm = cp?.billing_period_months ?? 1;
            return (
              <p className="text-sm text-gray-500 mt-1">
                ${Number(cp?.price_monthly ?? 0).toFixed(2)}
                {bpm === 1 ? ' / month' : ` every ${bpm} months`} (Stripe)
              </p>
            );
          })()}
        </div>
        <div className="card">
          <h3 className="font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-primary-600" /> Usage this month {usage?.month && `(${usage.month})`}
          </h3>
          <div className="grid grid-cols-2 gap-4">
            <div className="p-3 bg-blue-50 dark:bg-blue-900/40 rounded-lg">
              <p className="text-xs text-blue-600 dark:text-blue-300 font-medium">Calls</p>
              <p className="text-lg font-bold text-blue-900 dark:text-white">{usage?.calls?.used ?? 0} / {usage?.calls?.limit ?? 0}</p>
            </div>
            <div className="p-3 bg-emerald-50 dark:bg-emerald-900/40 rounded-lg">
              <p className="text-xs text-emerald-600 dark:text-emerald-300 font-medium">Documents</p>
              <p className="text-lg font-bold text-emerald-900 dark:text-white">{usage?.documents?.used ?? 0} / {usage?.documents?.limit ?? 0}</p>
            </div>
          </div>
          {/* Limit warnings */}
          {(() => {
            const callPct = usage?.calls?.limit > 0 ? (usage.calls.used / usage.calls.limit) * 100 : 0;
            if (callPct >= 80) return (
              <div className="mt-3 p-2.5 bg-amber-50 dark:bg-amber-900/20 rounded-lg flex items-center gap-2">
                <Zap className="w-4 h-4 text-amber-600 shrink-0" />
                <p className="text-xs text-amber-700 dark:text-amber-300">
                  You've used <strong>{callPct.toFixed(0)}%</strong> of your calls. Consider buying a top-up below.
                </p>
              </div>
            );
            return null;
          })()}
        </div>
      </div>

      {/* Manage billing */}
      <div className="card">
        <h3 className="font-semibold text-gray-900 dark:text-white mb-2">Payment &amp; subscription</h3>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
          Manage your payment method, view invoices, and update or cancel your subscription.
        </p>
        <button
          onClick={handleOpenPortal}
          disabled={openingPortal || currentPlan === 'free'}
          className="btn-primary flex items-center gap-2"
        >
          {openingPortal ? <Loader2 className="w-4 h-4 animate-spin" /> : <CreditCard className="w-4 h-4" />}
          {openingPortal ? 'Opening...' : 'Manage billing (Stripe)'}
        </button>
        {currentPlan === 'free' && <p className="text-xs text-gray-500 mt-2">Subscribe to a package first to add a payment method.</p>}
      </div>

      {/* Package selection */}
      <div className="card">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
          <div>
            <h3 className="text-xl font-semibold text-gray-900 dark:text-white">Choose your package</h3>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
              {currentPlan !== 'free'
                ? 'Your current package is highlighted below. To switch plans, choose another package — payment completes on Stripe.'
                : 'Select a package to subscribe — you will complete payment on Stripe.'}
            </p>
          </div>
          <p className="text-sm text-gray-500 dark:text-gray-400 self-start sm:self-auto max-w-md">
            Each package renews on its own billing period (1–12 months). Price shown is the amount charged per renewal.
          </p>
        </div>

        <div
          className={`grid grid-cols-1 gap-4 sm:grid-cols-2 ${
            plans.length >= 4 ? 'lg:grid-cols-4' : plans.length === 3 ? 'lg:grid-cols-3' : 'lg:grid-cols-2'
          }`}
        >
          {plans.map((plan) => {
            const isCurrent = planSlugsEqual(currentPlan, plan.id);
            const bpm = plan.billing_period_months ?? 1;
            const displayPrice = plan.price_monthly;
            const priceLabel = bpm === 1 ? '/month' : ` /${bpm} mo`;
            const hasLivePromo = (plan.promotions?.length ?? 0) > 0;
            const showListStrike = (plan.regular_price_monthly ?? 0) > plan.price_monthly + 0.001;
            const strikeAmount = plan.regular_price_monthly;
            const promoPriceActive = showListStrike && hasLivePromo;
            const featureLabels = plan.features
              .map((k) => FEATURES_CATALOG.find((f) => f.key === k)?.label || k)
              .slice(0, 6);
            const limitEntries = Object.entries(plan.feature_limits || {}).slice(0, 4);

            return (
              <div
                key={plan.id}
                className={`p-5 border-2 rounded-xl flex flex-col ${
                  isCurrent ? 'border-primary-600 bg-primary-50 dark:!bg-gray-700 dark:border-primary-500' : 'border-gray-200 dark:border-gray-600'
                }`}
              >
                <div className="flex items-center justify-between mb-3">
                  <h4 className="font-bold text-gray-900 dark:text-white">{plan.name}</h4>
                  {isCurrent && <Check className="w-5 h-5 text-primary-600 dark:text-primary-400" />}
                </div>
                {(plan.promotions && plan.promotions.length > 0) && (
                  <div className="mb-3 space-y-1.5">
                    {plan.promotions.map((pr) => (
                      <div
                        key={pr.id}
                        className="flex flex-col gap-0.5 rounded-lg border border-rose-200/80 dark:border-rose-800/60 bg-rose-50/90 dark:bg-rose-950/30 px-2.5 py-2"
                      >
                        <div className="flex items-center gap-1.5 text-xs font-semibold text-rose-800 dark:text-rose-200">
                          <Tag className="w-3.5 h-3.5 shrink-0" /> {pr.name}
                        </div>
                        {pr.description && (
                          <p className="text-[11px] text-rose-700/90 dark:text-rose-300/90 leading-snug">{pr.description}</p>
                        )}
                        {pr.starts_at && pr.ends_at && (
                          <p className="text-[10px] text-rose-600/90 dark:text-rose-400/90">
                            {new Date(pr.starts_at).toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' })} →{' '}
                            {new Date(pr.ends_at).toLocaleString(undefined, { dateStyle: 'short', timeStyle: 'short' })}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
                <div className="mb-1 flex flex-col gap-0.5">
                  <div className={`flex flex-col ${showListStrike ? 'gap-2' : 'gap-0'}`}>
                    {showListStrike && strikeAmount != null && (
                      <div className="flex flex-col gap-0">
                        <span className="text-[10px] font-medium uppercase tracking-wide text-gray-400 dark:text-gray-500">List price</span>
                        <span className="text-lg font-semibold text-gray-400 dark:text-gray-500 opacity-75">
                          <span className="line-through decoration-2">${Number(strikeAmount).toFixed(2)}</span>
                          <span className="text-sm font-normal text-gray-400 dark:text-gray-500 ml-0.5">{priceLabel}</span>
                        </span>
                      </div>
                    )}
                    <div className="flex flex-col gap-0">
                      {promoPriceActive && (
                        <span className="text-[10px] font-semibold uppercase tracking-wide text-emerald-600 dark:text-emerald-400">
                          Promo price
                        </span>
                      )}
                      <span
                        className={`text-2xl font-bold tabular-nums ${
                          promoPriceActive
                            ? 'text-emerald-600 dark:text-emerald-400'
                            : 'text-gray-900 dark:text-white'
                        }`}
                      >
                        ${Number(displayPrice).toFixed(2)}
                        <span className="text-sm font-normal text-gray-500 dark:text-gray-400">{priceLabel}</span>
                      </span>
                    </div>
                  </div>
                </div>
                {bpm > 1 && (
                  <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">Billed every {bpm} months via Stripe</p>
                )}

                <PlanPeriodPriceBreakdown
                  periodListPrices={plan.period_list_prices}
                  periodPrices={plan.period_prices}
                  billingPeriodsOffered={plan.billing_periods_offered}
                  className="mb-3 rounded-lg border border-gray-200/90 bg-gray-50/80 px-3 py-2.5 dark:border-gray-600 dark:bg-gray-800/50"
                />

                {/* Feature limit badges */}
                {limitEntries.length > 0 && (
                  <div className="mb-3 space-y-1">
                    {limitEntries.map(([k, lim]) => {
                      const label = FEATURES_CATALOG.find((f) => f.key === k)?.label || k;
                      return (
                        <div key={k} className="flex items-center gap-2 text-sm text-blue-700 dark:text-blue-300">
                          <Check className="w-3.5 h-3.5 shrink-0 text-blue-500" />
                          {lim.value > 0 ? `${lim.value.toLocaleString()} ${lim.unit}` : 'Unlimited'} — {label}
                        </div>
                      );
                    })}
                    {Object.keys(plan.feature_limits || {}).length > 4 && (
                      <p className="text-sm text-gray-400">+{Object.keys(plan.feature_limits).length - 4} more limits</p>
                    )}
                  </div>
                )}

                <ul className="space-y-1.5 flex-1 mb-4 min-h-[4.5rem]">
                  {featureLabels.map((f, i) => (
                    <li key={i} className="text-sm text-gray-600 dark:text-gray-300 flex items-start gap-2">
                      <Check className="w-3.5 h-3.5 text-green-500 flex-shrink-0 mt-0.5" /> {f}
                    </li>
                  ))}
                  {plan.features.length > 6 && (
                    <li className="text-sm text-gray-400">+{plan.features.length - 6} more features</li>
                  )}
                </ul>

                <div className="mt-auto pt-3 border-t border-gray-200 dark:border-gray-600">
                  {isCurrent ? (
                    <p className="text-sm text-primary-600 dark:text-primary-400 font-medium text-center">Current package</p>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleUpgrade(plan.id)}
                      className="w-full py-2.5 bg-primary-600 text-white text-sm font-medium rounded-lg hover:bg-primary-700 flex items-center justify-center gap-2"
                    >
                      Upgrade now
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Add-ons / Top-up shop */}
      {addons.length > 0 && (
        <div className="card">
          <h3 className="text-xl font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-2">
            <ShoppingCart className="w-5 h-5 text-primary-600" /> Add-ons &amp; Top-ups
          </h3>
          <p className="text-sm text-gray-500 dark:text-gray-400 mb-5">
            Running low? Buy more calls, messages, leads, or other resources — like buying connects on Upwork.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {addons.map((a) => {
              const featureLabel = FEATURES_CATALOG.find((f) => f.key === a.feature_key)?.label || a.feature_key;
              return (
                <div key={a.id} className="border border-gray-200 dark:border-gray-700 rounded-xl p-4 flex flex-col gap-3 hover:border-amber-400 dark:hover:border-amber-600 transition-colors">
                  <div>
                    <div className="flex items-center gap-2 mb-1">
                      <Package className="w-4 h-4 text-amber-500" />
                      <span className="font-semibold text-gray-900 dark:text-white text-sm">{a.name}</span>
                    </div>
                    {a.description && <p className="text-xs text-gray-500">{a.description}</p>}
                    <p className="text-xs text-gray-400 mt-1">{featureLabel}</p>
                  </div>
                  <div className="flex items-end justify-between">
                    <div>
                      <p className="text-lg font-bold text-gray-900 dark:text-white">${a.price.toFixed(2)}</p>
                      <p className="text-xs text-gray-500">{a.quantity.toLocaleString()} {a.unit}</p>
                    </div>
                    <button
                      onClick={() => handleBuyAddon(a.slug)}
                      disabled={buyingAddon !== null}
                      className="flex items-center gap-1.5 px-3 py-1.5 bg-amber-500 hover:bg-amber-600 disabled:opacity-50 text-white text-xs font-medium rounded-lg transition-colors"
                    >
                      {buyingAddon === a.slug ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}
                      {buyingAddon === a.slug ? '...' : 'Buy'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Custom package builder */}
      {addons.some((a) => a.individual_price) && (
        <div className="card">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-xl font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                <Zap className="w-5 h-5 text-amber-500" /> Build Your Own Package
              </h3>
              <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
                Only need specific features? Select them and get a custom price.
              </p>
            </div>
            <button onClick={() => setShowBuilder((v) => !v)} className="btn-secondary text-sm">
              {showBuilder ? 'Collapse' : 'Customize'}
            </button>
          </div>

          {showBuilder && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                {addons.filter((a) => a.individual_price).map((a) => {
                  const isSelected = builderFeatures.has(a.feature_key);
                  const featureLabel = FEATURES_CATALOG.find((f) => f.key === a.feature_key)?.label || a.feature_key;
                  return (
                    <label key={a.feature_key}
                      className={`flex items-start gap-3 p-3 rounded-xl border-2 cursor-pointer transition-all ${
                        isSelected
                          ? 'border-amber-400 bg-amber-50 dark:bg-amber-900/10'
                          : 'border-gray-200 dark:border-gray-700 hover:border-amber-300 dark:hover:border-amber-700'
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={isSelected}
                        onChange={() => toggleBuilderFeature(a.feature_key)}
                        className="mt-0.5 w-4 h-4 accent-amber-500"
                      />
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-gray-900 dark:text-white">{featureLabel}</p>
                        <p className="text-xs text-amber-600 dark:text-amber-400 font-semibold mt-0.5">
                          ${a.individual_price!.toFixed(2)}/mo
                        </p>
                        {a.description && <p className="text-xs text-gray-400 mt-0.5">{a.description}</p>}
                      </div>
                    </label>
                  );
                })}
              </div>

              {builderFeatures.size > 0 && (
                <div className="flex items-center justify-between p-4 bg-amber-50 dark:bg-amber-900/20 rounded-xl border border-amber-200 dark:border-amber-700">
                  <div>
                    <p className="font-semibold text-gray-900 dark:text-white">
                      Custom Package — {builderFeatures.size} feature{builderFeatures.size !== 1 ? 's' : ''}
                    </p>
                    <p className="text-sm text-gray-500 dark:text-gray-400">
                      ${builderPrice.toFixed(2)}/month
                    </p>
                  </div>
                  <button
                    onClick={() => toast('Custom package checkout coming soon!')}
                    className="btn-primary flex items-center gap-2"
                  >
                    <CreditCard className="w-4 h-4" /> Subscribe
                  </button>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
