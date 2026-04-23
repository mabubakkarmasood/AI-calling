import { useEffect, useMemo, useState } from 'react';
import { billingApi, tenantApi } from '../services/api';
import { useAuthStore } from '../store/authStore';
import { FEATURES_CATALOG } from '../pages/admin/AdminPackages';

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
      billingApi.getPlans(),
    ]);
    const tenantPlan = tenantRes.data?.subscription_plan || 'free';
    const authPlan = useAuthStore.getState().user?.subscription_plan || 'free';
    // After checkout, JWT user can reflect the paid plan before /tenants/current catches the webhook.
    const planSlug =
      tenantPlan !== 'free' ? tenantPlan : authPlan !== 'free' ? authPlan : 'free';
    const snap = tenantRes.data?.subscription_plan_snapshot as Record<string, unknown> | null | undefined;
    const plans = plansRes.data?.plans || {};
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
    } else if (features.length === 0 && Array.isArray(plans?.[planSlug]?.features)) {
      features = plans[planSlug].features as string[];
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
}

const ALL_CATALOG_KEYS = FEATURES_CATALOG.map((f) => f.key);

export function usePlanFeatures() {
  const fullPlatformAccess = useAuthStore((s) => !!s.user?.full_platform_access);
  const subscriptionPlan = useAuthStore((s) => s.user?.subscription_plan);
  const [loading, setLoading] = useState(!fullPlatformAccess);
  const [planSlug, setPlanSlug] = useState(fullPlatformAccess ? 'full_platform' : 'free');
  const [features, setFeatures] = useState<string[]>(fullPlatformAccess ? [...ALL_CATALOG_KEYS] : []);

  useEffect(() => {
    if (fullPlatformAccess) {
      setPlanSlug('full_platform');
      setFeatures([...ALL_CATALOG_KEYS]);
      setLoading(false);
      return;
    }
    const auth = subscriptionPlan ?? 'free';
    const cached = cachedPlanSlug ?? 'free';
    if (auth !== cached) {
      clearPlanFeaturesCache();
    }
    let active = true;
    setLoading(true);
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
        setPlanSlug('free');
        setFeatures([]);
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
      // Calling & leads aliases
      lead_management: ['lead_management', 'outbound_calling'],
      outbound_calling: ['outbound_calling', 'lead_management'],
      campaigns: ['campaigns', 'outbound_calling'],
      lists: ['lists', 'lead_management', 'outbound_calling'],
      // CSV import/export alias support for legacy/custom package keys
      csv_import: ['csv_import', 'csv_export', 'lead_management', 'outbound_calling'],
      csv_export: ['csv_export', 'csv_import', 'lead_management', 'outbound_calling'],
    };
    return aliases[required] || [required];
  };

  const hasFeature = (required?: string | string[]) => {
    if (fullPlatformAccess) return true;
    if (!required) return true;
    if (Array.isArray(required)) {
      return required.some((k) => requiredFeatureKeys(k).some((alias) => featureSet.has(alias)));
    }
    return requiredFeatureKeys(required).some((alias) => featureSet.has(alias));
  };

  return { loading, planSlug, features, hasFeature };
}
