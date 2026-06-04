import { Sparkles, Tag } from 'lucide-react';
import PlanFeaturesCategoryPanel from './PlanFeaturesCategoryPanel';
import PlanPeriodPriceBreakdown from './PlanPeriodPriceBreakdown';

export interface PackagePickPlan {
  id: string;
  name: string;
  /** Headline amount — always **per month** ($/mo), never a multi-month total. */
  price: number;
  /** Strikethrough list, same unit: $/mo. */
  listPrice?: number;
  /** Sale $/mo per period key "1"|"3"|"9"|"12" */
  periodPrices?: Record<string, number>;
  /** List $/mo before promo (same keys) */
  periodListPrices?: Record<string, number>;
  billingPeriodsOffered?: number[];
  /** Default billing period for limit display (limits are always per month). */
  billing_period_months?: number;
  calls: number;
  docs: number;
  features: string[];
  feature_limits?: Record<string, { value: number; unit: string }>;
  popular?: boolean;
  promotions?: { id: string; name: string; description?: string | null; starts_at: string | null; ends_at: string | null }[];
}

type Props = {
  plan: PackagePickPlan;
  onSelect: () => void;
  ctaLabel?: string;
};

export default function PackagePickCard({ plan, onSelect, ctaLabel = 'Buy Package' }: Props) {
  const bpmForLimits =
    plan.billing_period_months ??
    (plan.billingPeriodsOffered?.length ? Math.max(...plan.billingPeriodsOffered) : 1);
  return (
    <div
      className={`group relative flex h-full min-w-0 w-full max-w-full flex-col overflow-hidden rounded-3xl border bg-white/80 p-1 shadow-[0_4px_24px_-4px_rgba(15,23,42,0.08),0_12px_48px_-12px_rgba(99,102,241,0.12)] backdrop-blur-xl transition-all duration-300 hover:-translate-y-0.5 hover:shadow-[0_8px_32px_-4px_rgba(15,23,42,0.12),0_0_0_1px_rgba(99,102,241,0.08)] dark:bg-gray-900/75 dark:shadow-[0_4px_24px_-4px_rgba(0,0,0,0.4)] dark:hover:shadow-[0_8px_32px_-4px_rgba(0,0,0,0.5)] ${
        plan.popular
          ? 'border-indigo-200/90 ring-1 ring-indigo-400/30 dark:border-indigo-500/40 dark:ring-indigo-400/20'
          : 'border-gray-200/80 dark:border-gray-700/60'
      }`}
    >
      {plan.popular && (
        <div className="pointer-events-none absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-indigo-500 via-violet-500 to-purple-500" />
      )}
      <div className="flex min-h-0 flex-1 flex-col rounded-[1.35rem] bg-gradient-to-b from-white to-gray-50/80 p-4 dark:from-gray-900/90 dark:to-gray-950/95 sm:p-5 lg:p-6">
        <div className="shrink-0 text-center">
          {plan.popular && (
            <span className="mb-2 inline-flex items-center gap-1 rounded-full bg-gradient-to-r from-indigo-600 to-violet-600 px-3 py-1 text-[10px] font-bold uppercase tracking-widest text-white shadow-md shadow-indigo-500/25">
              <Sparkles className="h-3 w-3" />
              Popular
            </span>
          )}
          <h3 className="line-clamp-2 text-base font-bold leading-snug tracking-tight text-slate-900 dark:text-white sm:text-lg">
            {plan.name}
          </h3>
        </div>

        {plan.promotions && plan.promotions.length > 0 && (
          <div className="mt-3 flex flex-wrap justify-center gap-1.5">
            {plan.promotions.map((pr) => (
              <span
                key={pr.id}
                className="inline-flex max-w-full items-center gap-1 rounded-full border border-rose-200/80 bg-gradient-to-r from-rose-50 to-amber-50/80 px-2.5 py-1 text-[10px] font-semibold leading-tight text-rose-800 shadow-sm dark:border-rose-800/60 dark:from-rose-950/50 dark:to-amber-950/30 dark:text-rose-200"
                title={pr.description || pr.name}
              >
                <Tag className="h-3 w-3 shrink-0 opacity-80" />
                <span className="line-clamp-2 break-words text-left">{pr.name}</span>
              </span>
            ))}
          </div>
        )}

        <div className="mt-4 shrink-0 rounded-2xl bg-slate-50/90 px-4 py-3 text-center dark:bg-slate-800/50">
          {plan.listPrice != null && (
            <div className="mb-1 flex flex-col items-center gap-0.5">
              <span className="text-sm text-slate-400 line-through tabular-nums dark:text-slate-500">
                ${plan.listPrice.toFixed(2)}
              </span>
              <span className="text-[10px] font-bold uppercase tracking-[0.18em] text-emerald-600 dark:text-emerald-400">
                Promo price
              </span>
            </div>
          )}
          <div className="flex flex-col items-center">
            <span
              className={`text-3xl font-bold tabular-nums tracking-tight sm:text-4xl ${
                plan.listPrice != null ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-900 dark:text-white'
              }`}
            >
              ${plan.price.toFixed(2)}
              <span className="ml-0.5 text-base font-medium text-slate-500 dark:text-slate-400">/mo</span>
            </span>
            <span className="mt-1 text-[10px] text-slate-500 dark:text-slate-400">
              Headline is per month; table below shows $/mo and total per billing period
            </span>
          </div>
        </div>

        <PlanPeriodPriceBreakdown
          periodListPrices={plan.periodListPrices}
          periodPrices={plan.periodPrices}
          billingPeriodsOffered={plan.billingPeriodsOffered}
          className="mt-3 rounded-xl border border-slate-100/90 bg-white/50 px-3 py-2.5 dark:border-slate-700/50 dark:bg-slate-900/30"
        />

        <div className="mt-4 flex min-h-0 w-full flex-1 flex-col">
          <PlanFeaturesCategoryPanel
            features={plan.features}
            feature_limits={plan.feature_limits}
            density="checkout"
            size="packageCard"
            billingPeriodMonths={bpmForLimits}
          />
        </div>

        <button
          type="button"
          onClick={onSelect}
          className={`mt-auto shrink-0 rounded-2xl py-3.5 text-sm font-semibold tracking-wide shadow-lg transition-all duration-200 active:scale-[0.98] sm:text-base ${
            plan.popular
              ? 'bg-gradient-to-r from-indigo-600 via-violet-600 to-purple-600 text-white shadow-indigo-500/30 hover:brightness-110 hover:shadow-indigo-500/40'
              : 'bg-slate-900 text-white shadow-slate-900/20 hover:bg-slate-800 dark:bg-white dark:text-slate-900 dark:hover:bg-slate-100'
          }`}
        >
          {ctaLabel}
        </button>
      </div>
    </div>
  );
}
