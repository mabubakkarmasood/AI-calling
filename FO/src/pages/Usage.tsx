import { useCallback, useEffect, useMemo, useState } from 'react';
import { Gauge, Loader2 } from 'lucide-react';
import { billingApi } from '../services/api';
import toast from 'react-hot-toast';
import UsageGauge from '../components/billing/UsageGauge';
import UsageHeroMeter from '../components/billing/UsageHeroMeter';
import { UsageLogAddonSection, type AddonUsagePanel } from './admin/UsageLogAddonSection';
import {
  catalogLabel,
  limitUsedMetrics,
  mergeBuilderLinesForDisplay,
  type BuilderLineSnap,
  type CurrentUsageRow,
} from './admin/adminPlanUsageHelpers';

interface CurrentUsagePayload {
  package_name?: string;
  plan_slug?: string;
  plan?: {
    features?: string[];
    feature_limits?: Record<string, { value: number; unit: string }>;
    max_calls_per_month?: number;
    max_documents?: number;
    builder_line_items?: BuilderLineSnap[];
  };
  purchased?: {
    builder_line_items?: BuilderLineSnap[];
    feature_limits?: Record<string, { value: number; unit: string }>;
  };
  current_usage?: CurrentUsageRow;
  addon_usage?: AddonUsagePanel | null;
}

function fmtPeriodDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleDateString();
  } catch {
    return iso;
  }
}

export default function Usage() {
  const [data, setData] = useState<CurrentUsagePayload | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data: res } = await billingApi.getCurrentUsage();
      setData(res as CurrentUsagePayload);
    } catch {
      toast.error('Failed to load usage');
      setData(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const gauges = useMemo(() => {
    if (!data?.current_usage) return [];
    const plan = data.plan || {};
    const purchased = data.purchased || {};
    const featureLimits = purchased.feature_limits || plan.feature_limits || {};
    const features = plan.features || [];
    const purchasedLines = mergeBuilderLinesForDisplay(
      (purchased.builder_line_items || plan.builder_line_items || []) as BuilderLineSnap[],
      [],
    );
    const planCap = {
      max_calls_per_month: plan.max_calls_per_month ?? 0,
      max_documents: plan.max_documents ?? 0,
    };
    const cu = data.current_usage;

    return features
      .map((fk) => {
        const m = limitUsedMetrics(fk, featureLimits, purchasedLines, cu, planCap);
        if (m.limitNum <= 0 && (m.usedNum == null || m.usedNum === 0)) return null;
        let pct: number | null = null;
        if (m.usedNum != null && m.limitCapacity > 0) {
          pct = Math.min(100, (m.usedNum / m.limitCapacity) * 100);
        }
        return {
          key: fk,
          label: catalogLabel(fk),
          usedLabel: m.used,
          limitLabel: m.limit,
          pct,
          warning: pct != null && pct >= 80 && pct < 100,
        };
      })
      .filter(Boolean) as Array<{
      key: string;
      label: string;
      usedLabel: string;
      limitLabel: string;
      pct: number | null;
      warning: boolean;
    }>;
  }, [data]);

  const overallPct = useMemo(() => {
    if (!data?.current_usage) return 0;
    const plan = data.plan || {};
    const purchased = data.purchased || {};
    const featureLimits = purchased.feature_limits || plan.feature_limits || {};
    const features = plan.features || [];
    const purchasedLines = mergeBuilderLinesForDisplay(
      (purchased.builder_line_items || plan.builder_line_items || []) as BuilderLineSnap[],
      [],
    );
    const planCap = {
      max_calls_per_month: plan.max_calls_per_month ?? 0,
      max_documents: plan.max_documents ?? 0,
    };
    const cu = data.current_usage;
    let usedTotal = 0;
    let capTotal = 0;
    for (const fk of features) {
      const m = limitUsedMetrics(fk, featureLimits, purchasedLines, cu, planCap);
      if (m.limitCapacity > 0 && m.usedNum != null) {
        usedTotal += m.usedNum;
        capTotal += m.limitCapacity;
      }
    }
    if (capTotal <= 0) return 0;
    return Math.min(100, (usedTotal / capTotal) * 100);
  }, [data]);

  const cu = data?.current_usage;
  const isFree = (data?.plan_slug || '').toLowerCase() === 'free' || gauges.length === 0;

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[400px] gap-3">
        <Loader2 className="w-8 h-8 animate-spin text-primary-600" />
        <p className="text-sm text-gray-400">Loading usage…</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Gauge className="w-7 h-7 text-primary-600" />
          Usage
        </h1>
        <p className="text-gray-600 dark:text-gray-300 mt-1">Current package allowance — live meters</p>
      </div>

      <div className="card">
        <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_auto_minmax(0,1fr)] gap-4 lg:gap-6 items-center mb-6">
          <div className="text-center lg:text-left order-2 lg:order-1">
            <p className="text-xs text-gray-500 uppercase tracking-wide">Current package</p>
            <p className="text-lg sm:text-xl font-bold text-gray-900 dark:text-white leading-snug">
              {data?.package_name || '—'}
            </p>
          </div>

          <div className="order-1 lg:order-2 flex justify-center py-2 lg:py-0">
            {!isFree && <UsageHeroMeter pct={overallPct} />}
          </div>

          <div className="text-center lg:text-right order-3">
            {cu?.period_started_at && (
              <p className="text-xs text-gray-500">
                <span className="uppercase tracking-wide block mb-0.5">Billing period</span>
                {fmtPeriodDate(cu.period_started_at)}
                {cu.period_ends_at ? ` → ${fmtPeriodDate(cu.period_ends_at)}` : ''}
              </p>
            )}
          </div>
        </div>

        {isFree ? (
          <p className="text-sm text-gray-500 dark:text-gray-400 py-6 text-center">
            No active paid package. Subscribe on Billing to see usage meters.
          </p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
            {gauges.map((g) => (
              <UsageGauge
                key={g.key}
                label={g.label}
                usedLabel={g.usedLabel}
                limitLabel={g.limitLabel}
                pct={g.pct}
                warning={g.warning}
              />
            ))}
          </div>
        )}
      </div>

      <UsageLogAddonSection
        addonUsage={data?.addon_usage}
        orderLinkTo={(id) => `/billing?order=${id}`}
      />
    </div>
  );
}
