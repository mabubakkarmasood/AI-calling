import { useEffect, useMemo, useState } from 'react';
import {
  Package, Check,
  Phone, Megaphone, Users, Database, Globe, MessageCircle, ShoppingCart, Headphones, Zap, LayoutGrid,
} from 'lucide-react';
import { groupPlanFeatureRowsByCategory } from '../../utils/planFeatureRows';
import { FEATURES_CATALOG } from '../../pages/admin/AdminPackages';

const CATEGORY_ICON: Record<string, typeof Phone> = {
  Calling: Phone,
  Campaigns: Megaphone,
  'Leads & Lists': Users,
  'Knowledge Base': Database,
  'Google Integrations': Globe,
  'CRM Integrations': Globe,
  Messaging: MessageCircle,
  'E-commerce': ShoppingCart,
  'Customer Support': Headphones,
  Phone,
  Advanced: Zap,
  Other: LayoutGrid,
};

export type PlanFeaturesCategoryPanelProps = {
  features: string[];
  feature_limits?: Record<string, { value: number; unit: string }>;
  /** checkout: indigo header + descriptions; card: compact for package pricing cards */
  density?: 'checkout' | 'card';
  /**
   * Package selection cards: ~720px max width, ~500px min two-pane height.
   * Category rail uses a % of the card (capped at 15rem) so narrow grid cells
   * (2-up / 4-up) still leave room for feature copy — fixed 240px rails were
   * stealing ~80% of a 350px-wide card.
   */
  size?: 'default' | 'packageCard';
  /** checkout only: taller two-pane area when the panel has a wide column (e.g. hosted checkout) */
  expanded?: boolean;
  /** Selected billing period — limits shown as /month with term total when &gt; 1 */
  billingPeriodMonths?: number;
  className?: string;
};

export default function PlanFeaturesCategoryPanel({
  features,
  feature_limits = {},
  density = 'checkout',
  size = 'default',
  expanded = false,
  billingPeriodMonths = 1,
  className = '',
}: PlanFeaturesCategoryPanelProps) {
  const bpm = Math.max(1, billingPeriodMonths || 1);
  const groups = useMemo(
    () => groupPlanFeatureRowsByCategory(features, feature_limits, bpm),
    [features, feature_limits, bpm],
  );
  const [activeCategory, setActiveCategory] = useState<string | null>(null);

  useEffect(() => {
    if (!groups.length) return;
    setActiveCategory((prev) => {
      if (prev && groups.some((g) => g.category === prev)) return prev;
      return groups[0].category;
    });
  }, [groups]);

  const activeGroup = groups.find((g) => g.category === activeCategory);
  const totalFeatures = features?.length ?? 0;
  const isCard = density === 'card';
  const isPackageCard = size === 'packageCard';
  /** Slightly larger type in checkout when `expanded` (e.g. hosted Stripe checkout). */
  const relaxed = expanded && !isCard;

  const shell = isCard
    ? `rounded-2xl border border-slate-100/80 bg-white/60 shadow-inner dark:border-slate-700/50 dark:bg-slate-900/40 ${className}`
    : `rounded-xl border border-gray-200/90 dark:border-gray-700/80 bg-white/95 dark:bg-gray-800/95 shadow-sm overflow-hidden ring-1 ring-gray-100/80 dark:ring-gray-700/40 ${className}`;

  const shellClass = isPackageCard ? `${shell} w-full max-w-[720px] mx-auto` : shell;

  return (
    <div className={shellClass}>
      {isCard ? (
        <div className="border-b border-slate-100/90 px-3 py-2 text-center dark:border-slate-700/50">
          <p className="text-[10px] font-bold uppercase tracking-[0.2em] text-slate-400 dark:text-slate-500">
            Features & limits
          </p>
          {groups.length > 0 && (
            <p className="mt-0.5 text-[9px] text-slate-500 dark:text-slate-400">
              {totalFeatures} items · {groups.length} {groups.length === 1 ? 'area' : 'areas'}
            </p>
          )}
        </div>
      ) : (
        <div className="px-3 py-2 border-b border-gray-100 dark:border-gray-700/70 bg-gradient-to-r from-indigo-50/50 to-transparent dark:from-indigo-900/25">
          <div className="flex items-center gap-2 min-w-0">
            <div
              className={`flex shrink-0 items-center justify-center rounded-lg bg-indigo-500/12 text-indigo-600 dark:text-indigo-400 ${
                relaxed ? 'h-9 w-9' : 'h-8 w-8'
              }`}
            >
              <Package className={relaxed ? 'h-5 w-5' : 'h-4 w-4'} />
            </div>
            <div className="min-w-0">
              <h3 className={`font-semibold text-gray-900 dark:text-white ${relaxed ? 'text-sm' : 'text-xs'}`}>
                Included features
              </h3>
              <p className={`text-gray-500 dark:text-gray-400 ${relaxed ? 'text-[11px]' : 'text-[10px]'}`}>
                {totalFeatures} items · {groups.length} {groups.length === 1 ? 'area' : 'areas'}
                {bpm > 1 ? ` · limits per month (${bpm}-mo term)` : ''}
              </p>
            </div>
          </div>
        </div>
      )}

      {!groups.length ? (
        <p
          className={`p-3 text-center ${
            isCard ? 'text-[10px] text-slate-500 dark:text-slate-400' : 'text-[11px] text-gray-500 dark:text-gray-400 p-4'
          }`}
        >
          No features listed for this package.
        </p>
      ) : (
        <div
          className={`flex flex-col sm:flex-row ${
            isPackageCard
              ? 'sm:min-h-[500px]'
              : isCard
                ? ''
                : expanded
                  ? 'sm:min-h-[min(32rem,65vh)]'
                  : 'sm:min-h-[10.5rem]'
          }`}
        >
          <nav
            className={`flex flex-col gap-1 p-2 shrink-0 w-full border-b sm:border-b-0 sm:border-r ${
              isPackageCard
                ? 'sm:w-[max(7rem,min(15rem,30%))]'
                : isCard
                  ? 'sm:w-40 md:w-44'
                  : 'sm:w-36 md:w-40'
            } ${
              isCard
                ? 'border-slate-100/90 bg-slate-50/80 dark:border-slate-700/50 dark:bg-slate-900/30'
                : expanded
                  ? 'border-gray-100 dark:border-gray-700/60 bg-gray-50/60 dark:bg-gray-900/25 max-h-[min(48vh,360px)] sm:max-h-none overflow-y-auto [scrollbar-width:thin]'
                  : 'border-gray-100 dark:border-gray-700/60 bg-gray-50/60 dark:bg-gray-900/25 max-h-[min(40vh,280px)] sm:max-h-none overflow-y-auto [scrollbar-width:thin]'
            }`}
            aria-label="Feature categories"
          >
            {groups.map((g) => {
              const Icon = CATEGORY_ICON[g.category] || LayoutGrid;
              const sel = activeCategory === g.category;
              return (
                <button
                  key={g.category}
                  type="button"
                  onClick={() => setActiveCategory(g.category)}
                  className={`w-full flex items-start gap-2 rounded-lg px-2 py-2 text-left transition-all ${
                    sel
                      ? isCard
                        ? 'bg-indigo-600 text-white shadow-sm ring-1 ring-indigo-500/40'
                        : 'bg-indigo-600 text-white shadow-md shadow-indigo-300/20 dark:shadow-indigo-900/30'
                      : isCard
                        ? 'text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800/80'
                        : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800/80'
                  }`}
                >
                  <Icon
                    className={`shrink-0 mt-0.5 ${relaxed ? 'h-4 w-4' : 'h-3.5 w-3.5'} ${sel ? 'text-white' : 'text-indigo-500 dark:text-indigo-400'}`}
                  />
                  <span
                    className={`font-semibold leading-snug min-w-0 ${relaxed ? 'text-[10px] sm:text-[11px]' : 'text-[9px] sm:text-[10px]'}`}
                  >
                    {g.category}
                  </span>
                </button>
              );
            })}
          </nav>

          <div
            className={`flex-1 min-w-0 border-t sm:border-t-0 sm:border-l ${
              isCard
                ? 'border-slate-100/90 dark:border-slate-700/50'
                : 'border-gray-100 dark:border-gray-700/60'
            } ${isCard ? 'p-2 sm:p-2' : 'p-2 sm:p-2.5 sm:pt-2'} ${isPackageCard && !isCard ? 'flex flex-col min-h-0' : ''}`}
          >
              <ul
                className={
                  isCard
                    ? 'space-y-1'
                    : isPackageCard
                      ? 'space-y-1.5 overflow-y-auto pr-0.5 [scrollbar-gutter:stable] flex-1 min-h-0'
                      : expanded
                        ? 'space-y-1.5 overflow-y-auto pr-0.5 [scrollbar-gutter:stable] max-h-[min(52vh,400px)] sm:max-h-[min(58vh,520px)]'
                        : 'space-y-1.5 overflow-y-auto pr-0.5 [scrollbar-gutter:stable] max-h-[min(44vh,280px)] sm:max-h-[min(50vh,320px)]'
                }
              >
                {activeGroup?.rows.map((row) => {
                  const desc = FEATURES_CATALOG.find((f) => f.key === row.key)?.description;
                  return (
                    <li
                      key={row.key}
                      className={`rounded-lg border px-2 py-1 ${
                        isCard
                          ? 'border-slate-100/90 bg-white/80 dark:border-slate-700/45 dark:bg-slate-950/30'
                          : 'border-gray-100/90 dark:border-gray-700/45 bg-gray-50/80 dark:bg-gray-900/35 transition-colors hover:border-indigo-200/60 dark:hover:border-indigo-800/50'
                      }`}
                    >
                      {isCard ? (
                        <div className="flex items-start justify-between gap-3 text-[9px] leading-snug sm:text-[10px]">
                          <span className="min-w-0 flex-1 break-words text-slate-600 dark:text-slate-300">{row.label}</span>
                          <span
                            className={`shrink-0 text-right tabular-nums ${
                              row.limitText
                                ? 'font-semibold text-indigo-600 dark:text-indigo-400'
                                : 'text-slate-400 dark:text-slate-500'
                            }`}
                          >
                            {row.limitText ?? '—'}
                          </span>
                        </div>
                      ) : (
                        <div className="flex gap-2 items-start">
                          <Check
                            className={`shrink-0 text-emerald-500 mt-0.5 ${relaxed ? 'h-4 w-4' : 'h-3.5 w-3.5'}`}
                            aria-hidden
                          />
                          <div className="min-w-0 flex-1">
                            <div className="flex justify-between gap-2 items-start">
                              <span
                                className={`font-medium text-gray-800 dark:text-gray-200 leading-snug ${relaxed ? 'text-[13px] sm:text-sm' : 'text-[11px]'}`}
                              >
                                {row.label}
                              </span>
                              {row.limitText ? (
                                <span
                                  className={`shrink-0 font-semibold tabular-nums text-indigo-600 dark:text-indigo-400 text-right max-w-[min(11rem,42%)] ${relaxed ? 'text-xs' : 'text-[10px]'}`}
                                >
                                  {row.limitText}
                                </span>
                              ) : null}
                            </div>
                            {desc ? (
                              <p
                                className={`text-gray-500 dark:text-gray-400 mt-0.5 leading-snug ${relaxed ? 'text-xs' : 'text-[10px]'}`}
                              >
                                {desc}
                              </p>
                            ) : null}
                          </div>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
          </div>
        </div>
      )}
    </div>
  );
}
