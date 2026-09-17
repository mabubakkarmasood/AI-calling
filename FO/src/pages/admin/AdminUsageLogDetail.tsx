import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, ClipboardList } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';
import type { BuilderLineSnap, CurrentUsageRow } from './adminPlanUsageHelpers';
import {
  mergeBuilderLinesForDisplay,
  ratesFromModuleCatalogSnapshot,
  buildUsageLogPurchaseSummaryStrip,
  type FeatureModuleCatalogSnapshot,
  type FeatureModuleRateSnap,
} from './adminPlanUsageHelpers';
import { UsageLogFeatureSpreadsheet } from './UsageLogFeatureSpreadsheet';
import { UsageLogAddonSection, type AddonUsagePanel } from './UsageLogAddonSection';

interface PlanPayload {
  slug: string;
  name: string;
  features: string[];
  max_calls_per_month?: number;
  max_documents?: number;
  feature_limits?: Record<string, { value: number; unit: string }>;
  builder_line_items?: BuilderLineSnap[];
}

interface UsageLogDetailResponse {
  tenant: { id: string; name: string; is_active: boolean; created_at?: string | null };
  client: { first_name: string; last_name: string; email?: string | null };
  order: { order_id: string; plan_id?: string | null; package_name?: string };
  pricing_from_snapshot?: {
    list_price_monthly?: number | null;
    effective_price_monthly?: number | null;
    billing_period_months?: number | null;
    currency?: string;
  };
  /** Frozen module rates from API (payment row, plan apply on tenant, or absent = live). */
  feature_module_rates?: Record<string, FeatureModuleRateSnap>;
  feature_module_catalog_snapshot?: FeatureModuleCatalogSnapshot | null;
  feature_module_rates_frozen_meta?: {
    source?: string;
    usage_log_order_id?: string | null;
    frozen_at?: string | null;
    stripe_invoice_id?: string | null;
    has_full_catalog_snapshot?: boolean;
  } | null;
  economics_note?: string;
  plan: PlanPayload;
  purchased: {
    snapshot?: Record<string, unknown> | null;
    builder_line_items?: BuilderLineSnap[];
    feature_limits?: Record<string, { value: number; unit: string }>;
  };
  current_usage: CurrentUsageRow;
  package_pool_estimate?: {
    pool_cents: number;
    by_feature: Record<string, { used_cents: number | null; remaining_cents: number | null }>;
  } | null;
  addon_usage?: AddonUsagePanel | null;
}

export default function AdminUsageLogDetail() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<UsageLogDetailResponse | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const fetchDetail = useCallback(() => {
    if (!id) return;
    setLoadError(null);
    setLoading(true);
    adminApi
      .getUsageLogDetail(id)
      .then((res) => setData(res.data as UsageLogDetailResponse))
      .catch((err: { response?: { data?: { detail?: string } } }) => {
        const msg =
          typeof err?.response?.data?.detail === 'string' ? err.response.data.detail : 'Failed to load usage detail';
        setLoadError(msg);
        toast.error(msg);
      })
      .finally(() => setLoading(false));
  }, [id]);

  useEffect(() => {
    void fetchDetail();
  }, [fetchDetail]);

  const purchasedLinesMerged = useMemo(() => {
    if (!data) return [];
    const purchasedLines = Array.isArray(data.purchased?.builder_line_items) ? data.purchased!.builder_line_items! : [];
    return mergeBuilderLinesForDisplay(purchasedLines, data.plan.builder_line_items || []);
  }, [data]);

  const featureLimits = useMemo(() => {
    if (!data) return {};
    const purchased = data.purchased;
    const plan = data.plan;
    const featureLimitsSnap =
      purchased?.feature_limits && typeof purchased.feature_limits === 'object' ? purchased.feature_limits : {};
    const planLimits = plan.feature_limits && typeof plan.feature_limits === 'object' ? plan.feature_limits : {};
    return { ...planLimits, ...featureLimitsSnap };
  }, [data]);

  const ratesByFeatureForSpreadsheet = useMemo(() => {
    if (!data) return {} as Record<string, FeatureModuleRateSnap>;
    const fromFull = ratesFromModuleCatalogSnapshot(data.feature_module_catalog_snapshot);
    if (fromFull) return fromFull;
    return data.feature_module_rates || {};
  }, [data]);

  const purchaseSummary = useMemo(() => {
    if (!data) return null;
    const snap = data.purchased?.snapshot;
    return buildUsageLogPurchaseSummaryStrip(
      snap && typeof snap === 'object' ? (snap as Record<string, unknown>) : null,
      data.pricing_from_snapshot,
      undefined,
      data.pricing_from_snapshot?.currency || 'USD',
    );
  }, [data]);

  /** Backend usually fills `plan.features` from snapshot + builder + limits; keep a client fallback so the grid is not hidden. */
  const featuresForSpreadsheet = useMemo(() => {
    if (!data) return [];
    const fromApi = Array.isArray(data.plan.features) ? data.plan.features.filter((x) => String(x).trim()) : [];
    if (fromApi.length > 0) return fromApi as string[];
    const keys = new Set<string>();
    const fl = data.purchased?.feature_limits;
    if (fl && typeof fl === 'object') {
      for (const k of Object.keys(fl)) {
        if (k.trim()) keys.add(k.trim());
      }
    }
    const lines = data.purchased?.builder_line_items;
    if (Array.isArray(lines)) {
      for (const li of lines) {
        const fk = (li as { feature_key?: string }).feature_key;
        if (fk && String(fk).trim()) keys.add(String(fk).trim());
      }
    }
    const cap = data.plan;
    const u = data.current_usage;
    if ((cap.max_calls_per_month ?? 0) > 0 || (u.calls_used ?? 0) > 0) keys.add('outbound_calling');
    if ((cap.max_documents ?? 0) > 0 || (u.documents_used ?? 0) > 0 || (u.tokens_used ?? 0) > 0) {
      keys.add('knowledge_base_calling');
    }
    return Array.from(keys).sort();
  }, [data]);

  const showUsageSpreadsheet = featuresForSpreadsheet.length > 0;

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }

  if (!data || !id) {
    return (
      <div className="text-center py-12 space-y-2">
        <p className="text-gray-700 dark:text-gray-300 font-medium">{loadError || 'Not found'}</p>
        <Link to="/admin/usage-log" className="text-sm text-amber-600 hover:underline">
          Back to usage log
        </Link>
      </div>
    );
  }

  const { tenant, client, order, plan, current_usage } = data;
  const planCap = {
    max_calls_per_month: plan.max_calls_per_month ?? 0,
    max_documents: plan.max_documents ?? 0,
  };
  const clientLabel = [client.first_name, client.last_name].filter(Boolean).join(' ').trim() || tenant.name;

  return (
    <div className="space-y-6 max-w-7xl">
      <div className="flex flex-wrap items-start gap-4 justify-between">
        <div>
          <Link
            to="/admin/usage-log"
            className="inline-flex items-center gap-1.5 text-sm text-amber-600 hover:text-amber-700 mb-2"
          >
            <ArrowLeft className="w-4 h-4" />
            Usage log
          </Link>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <ClipboardList className="w-7 h-7" />
            {clientLabel}
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Order <span className="font-mono text-xs">{order.order_id}</span>
          </p>
        </div>
      </div>

      <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md p-6">
        <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3">Purchased package</h2>
        <p className="text-lg font-semibold text-gray-900 dark:text-white">{order.package_name || plan.name}</p>
        <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 font-mono">{plan.slug}</p>
        {order.plan_id ? <p className="text-[11px] text-gray-400 mt-1 font-mono">Package id {order.plan_id}</p> : null}
      </div>

      <UsageLogAddonSection addonUsage={data.addon_usage} />

      {showUsageSpreadsheet && (
        <UsageLogFeatureSpreadsheet
          features={featuresForSpreadsheet}
          featureLimits={featureLimits}
          purchasedLinesMerged={purchasedLinesMerged}
          current_usage={current_usage}
          planCap={planCap}
          ratesByFeature={ratesByFeatureForSpreadsheet}
          billingMonth={current_usage.month}
          purchaseSummary={purchaseSummary}
          packagePoolFromApi={data.package_pool_estimate ?? null}
        />
      )}
    </div>
  );
}
