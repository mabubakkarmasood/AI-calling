import { useEffect, useMemo, useState } from 'react';
import { tenantApi } from '../services/api';
import { clearBillingPlansCache, fetchBillingPlansCached } from '../utils/billingPlansCache';
import { useAuthStore } from '../store/authStore';
import { FEATURES_CATALOG } from '../pages/admin/AdminPackages';
import { AGENT_FEATURE_KEYS, LEGACY_ALL_AGENTS_FEATURE } from '../utils/agentFeatureKeys';

let cachedPlanSlug: string | null = null;
let cachedFeatures: string[] | null = null;
let inflight: Promise<{ planSlug: string; features: string[] }> | null = null;

async function fetchPlanFeatures() {
  if (cachedPlanSlug && cachedFeatures) {
    return { planSlug: cachedPlanSlug, features: cachedFeatures };
  }
  if (inflight) return inflight;

  inflight = (async () => {
    const [tenantRes, plansRes] = await Promise.all([
      tenantApi.getCurrent(),
      fetchBillingPlansCached(),
    ]);
    // Tenant row from API is authoritative — never fall back to stale auth store after revocation.
    const planSlug = tenantRes.data?.subscription_plan || 'free';
    const snap = tenantRes.data?.subscription_plan_snapshot as Record<string, unknown> | null | undefined;
    const plans: Record<string, { features?: string[] }> = plansRes.data?.plans || {};
    let features: string[] = [];
    const snapLines = snap?.builder_line_items;
    if (Array.isArray(snapLines) && snapLines.length > 0) {
      const seen = new Set<string>();
      for (const row of snapLines) {
        const fk = row && typeof row === 'object' && (row as { feature_key?: string }).feature_key;
        if (typeof fk === 'string' && fk && !seen.has(fk)) {
          seen.add(fk);
          features.push(fk);
        }
      }
    }
    if (features.length === 0 && snap?.features && Array.isArray(snap.features) && snap.features.length > 0) {
      features = snap.features as string[];
    } else if (features.length === 0) {
      const planFeatures = plans[planSlug]?.features;
      if (Array.isArray(planFeatures) && planFeatures.length > 0) {
        features = planFeatures;
      }
    }

    cachedPlanSlug = planSlug;
    cachedFeatures = features;
    return { planSlug, features };
  })();

  try {
    return await inflight;
  } finally {
    inflight = null;
  }
}

export function clearPlanFeaturesCache() {
  cachedPlanSlug = null;
  cachedFeatures = null;
  inflight = null;
  clearBillingPlansCache();
}

const ALL_CATALOG_KEYS = FEATURES_CATALOG.map((f) => f.key);

export function usePlanFeatures() {
  const fullPlatformAccess = useAuthStore((s) => !!s.user?.full_platform_access);
  const subscriptionPlan = useAuthStore((s) => s.user?.subscription_plan);
  const [loading, setLoading] = useState(
    () => !fullPlatformAccess && !(cachedFeatures && cachedFeatures.length > 0),
  );
  const [planSlug, setPlanSlug] = useState(
    fullPlatformAccess ? 'full_platform' : cachedPlanSlug ?? 'free',
  );
  const [features, setFeatures] = useState<string[]>(
    fullPlatformAccess ? [...ALL_CATALOG_KEYS] : cachedFeatures ?? [],
  );

  useEffect(() => {
    if (fullPlatformAccess) {
      setPlanSlug('full_platform');
      setFeatures([...ALL_CATALOG_KEYS]);
      setLoading(false);
      return;
    }
    const cached = cachedPlanSlug ?? 'free';
    if ((subscriptionPlan ?? 'free') !== cached) {
      clearPlanFeaturesCache();
    }
    let active = true;
    const hadFeatures = features.length > 0 || (cachedFeatures != null && cachedFeatures.length > 0);
    if (!hadFeatures) setLoading(true);
    fetchPlanFeatures()
      .then((result) => {
        if (!active) return;
        if (useAuthStore.getState().user?.full_platform_access) {
          setPlanSlug('full_platform');
          setFeatures([...ALL_CATALOG_KEYS]);
          return;
        }
        setPlanSlug(result.planSlug);
        setFeatures(result.features);
      })
      .catch(() => {
        if (!active) return;
        if (useAuthStore.getState().user?.full_platform_access) {
          setPlanSlug('full_platform');
          setFeatures([...ALL_CATALOG_KEYS]);
          return;
        }
        setPlanSlug((prev) => prev || 'free');
        setFeatures((prev) => (prev.length > 0 ? prev : []));
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [fullPlatformAccess, subscriptionPlan]);

  const featureSet = useMemo(() => new Set(features), [features]);

  const requiredFeatureKeys = (required: string): string[] => {
    const aliases: Record<string, string[]> = {
      lead_management: ['lead_management', 'outbound_calling'],
      outbound_calling: ['outbound_calling', 'lead_management'],
      campaigns: ['campaigns', 'outbound_calling'],
      lists: ['lists', 'lead_management', 'outbound_calling'],
      csv_import: ['csv_import', 'csv_export', 'lead_management', 'outbound_calling'],
      csv_export: ['csv_export', 'csv_import', 'lead_management', 'outbound_calling'],
      customer_support_mode: ['embed_chat_widget', 'chat_projects', 'customer_support_mode'],
      chat_conversations: ['embed_chat_widget', 'chat_projects', 'chat_conversations'],
      embed_chat_widget: ['embed_chat_widget', 'chat_projects', 'customer_support_mode'],
      chat_projects: ['chat_projects', 'embed_chat_widget', 'customer_support_mode', 'chat_conversations'],
      knowledge_base_chat: ['knowledge_base_chat', 'chat_projects', 'embed_chat_widget'],
      ecommerce_orders: ['embed_chat_widget', 'chat_projects', 'ecommerce_orders'],
      whatsapp: ['embed_chat_widget', 'chat_projects', 'whatsapp'],
    };
    return aliases[required] || [required];
  };

  const featureEntitled = (key: string) => {
    if (featureSet.has(key)) return true;
    if (AGENT_FEATURE_KEYS.includes(key) && featureSet.has(LEGACY_ALL_AGENTS_FEATURE)) return true;
    return requiredFeatureKeys(key).some((alias) => featureSet.has(alias));
  };

  const hasFeature = (required?: string | readonly string[]) => {
    if (fullPlatformAccess) return true;
    if (!required) return true;
    if (typeof required === 'string') {
      return featureEntitled(required);
    }
    return required.some((k) => featureEntitled(k));
  };

  return { loading, planSlug, features, hasFeature };
}
