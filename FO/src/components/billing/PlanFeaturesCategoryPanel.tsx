import { useEffect, useMemo, useState } from 'react';
import {
  Package, Check,
  Phone, Megaphone, Users, Database, Globe, MessageCircle, Mail, Zap, LayoutGrid,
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
  Chat: MessageCircle,
  Email: Mail,
  Phone,
  Advanced: Zap,
  Other: LayoutGrid,
};

export type PlanFeaturesCategoryPanelProps = {
  features: string[];
  feature_limits?: Record<string, { value: number; unit: string }>;
  density?: 'checkout' | 'card';
  size?: 'default' | 'packageCard';
  expanded?: boolean;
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
  const groups = useMemo(
    () => groupPlanFeatureRowsByCategory(features, feature_limits, billingPeriodMonths),
    [features, feature_limits, billingPeriodMonths],
  );

  const [activeCat, setActiveCat] = useState(groups[0]?.category ?? '');

  useEffect(() => {
    if (groups.length === 0) {
      setActiveCat('');
      return;
    }
    if (!groups.some((g) => g.category === activeCat)) {
      setActiveCat(groups[0].category);
    }
  }, [groups, activeCat]);

  const activeGroup = groups.find((g) => g.category === activeCat) ?? groups[0];

  if (groups.length === 0) {
    return (
      <div className={`rounded-xl border border-dashed border-gray-200 dark:border-gray-700 p-4 text-center text-xs text-gray-400 ${className}`}>
        <Package className="w-5 h-5 mx-auto mb-1 opacity-50" />
        No features listed
      </div>
    );
  }

  const isCard = density === 'card';
  const isPackageCard = size === 'packageCard';
  const paneMinH = expanded ? 'min-h-[28rem]' : isPackageCard ? 'min-h-[12rem]' : 'min-h-[16rem]';

  return (
    <div
      className={`flex min-h-0 w-full flex-col overflow-hidden rounded-xl border ${
        isCard
          ? 'border-gray-200/80 bg-white/60 dark:border-gray-700/60 dark:bg-gray-900/40'
          : 'border-indigo-100/80 bg-white/90 dark:border-indigo-900/40 dark:bg-gray-800/80 shadow-sm'
      } ${className}`}
    >
      <div className={`flex min-h-0 flex-1 ${paneMinH}`}>
        <div
          className={`shrink-0 overflow-y-auto border-r border-gray-100 dark:border-gray-700/80 ${
            isPackageCard ? 'w-[28%] max-w-[9rem]' : 'w-[30%] max-w-[15rem]'
          } bg-gray-50/80 dark:bg-gray-900/50 p-1.5`}
        >
          {groups.map((g) => {
            const Icon = CATEGORY_ICON[g.category] ?? LayoutGrid;
            const active = g.category === activeCat;
            return (
              <button
                key={g.category}
                type="button"
                onClick={() => setActiveCat(g.category)}
                className={`mb-0.5 flex w-full items-center gap-1.5 rounded-lg px-2 py-1.5 text-left text-[10px] font-medium transition-colors sm:text-xs ${
                  active
                    ? 'bg-indigo-600 text-white shadow-sm'
                    : 'text-gray-600 hover:bg-gray-100 dark:text-gray-300 dark:hover:bg-gray-800'
                }`}
              >
                <Icon className="h-3.5 w-3.5 shrink-0 opacity-90" />
                <span className="line-clamp-2 leading-tight">{g.category}</span>
              </button>
            );
          })}
        </div>

        <div className="min-w-0 flex-1 overflow-y-auto p-2.5 sm:p-3">
          {activeGroup && (
            <>
              <p className="mb-2 text-[10px] font-bold uppercase tracking-wider text-indigo-600 dark:text-indigo-400">
                {activeGroup.category}
              </p>
              <ul className="space-y-1.5">
                {activeGroup.rows.map((row) => {
                  const desc = FEATURES_CATALOG.find((f) => f.key === row.key)?.description;
                  return (
                    <li
                      key={row.key}
                      className="flex items-start gap-2 rounded-lg bg-gray-50/80 px-2 py-1.5 dark:bg-gray-900/40"
                    >
                      <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-500" />
                      <div className="min-w-0 flex-1">
                        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5">
                          <span className="text-xs font-medium text-gray-900 dark:text-white">{row.label}</span>
                          {row.limitText && (
                            <span className="text-[10px] font-mono text-indigo-600 dark:text-indigo-400">
                              {row.limitText}
                            </span>
                          )}
                        </div>
                        {density === 'checkout' && desc && (
                          <p className="mt-0.5 text-[10px] leading-snug text-gray-500 dark:text-gray-400 line-clamp-2">
                            {desc}
                          </p>
                        )}
                      </div>
                    </li>
                  );
                })}
              </ul>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
