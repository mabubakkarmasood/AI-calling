import { FEATURES_CATALOG } from '../pages/admin/AdminPackages';

/** Human labels for limit keys that are not in the feature catalog */
const EXTRA_LIMIT_LABELS: Record<string, string> = {
  calls: 'Monthly calls',
  documents: 'Documents',
};

export type PlanFeatureRow = { key: string; label: string; limitText: string | null };

/**
 * One row per enabled feature, plus any extra limit-only keys (e.g. calls/doc caps from plan snapshot).
 */
export function buildPlanFeatureRows(
  features: string[],
  featureLimits: Record<string, { value: number; unit: string }>,
): PlanFeatureRow[] {
  const limits = featureLimits || {};
  const labelFor = (key: string) =>
    FEATURES_CATALOG.find((f) => f.key === key)?.label || EXTRA_LIMIT_LABELS[key] || key;

  const rows: PlanFeatureRow[] = features.map((key) => {
    const lim = limits[key];
    const limitText = lim
      ? lim.value > 0
        ? `${lim.value.toLocaleString()} ${lim.unit}`
        : `Unlimited ${lim.unit}`
      : null;
    return { key, label: labelFor(key), limitText };
  });

  const extraKeys = Object.keys(limits).filter((k) => !features.includes(k));
  for (const key of extraKeys) {
    const lim = limits[key];
    const limitText = lim
      ? lim.value > 0
        ? `${lim.value.toLocaleString()} ${lim.unit}`
        : `Unlimited ${lim.unit}`
      : null;
    rows.push({ key, label: labelFor(key), limitText });
  }
  return rows;
}

/** Merge API top-level caps into feature_limits for display when not duplicated */
export function mergePlanLimitsFromApi(plan: {
  feature_limits?: Record<string, { value: number; unit: string }>;
  max_calls_per_month?: number;
  max_documents?: number;
  calls?: number;
  docs?: number;
}): Record<string, { value: number; unit: string }> {
  const merged: Record<string, { value: number; unit: string }> = { ...(plan.feature_limits || {}) };
  const hasCallLimit = Object.keys(merged).some((k) => /call/i.test(k));
  const hasDocLimit = Object.keys(merged).some((k) => /doc/i.test(k));
  const callsVal = plan.max_calls_per_month ?? plan.calls;
  const docsVal = plan.max_documents ?? plan.docs;
  if (typeof callsVal === 'number' && !hasCallLimit) {
    merged.calls = { value: callsVal, unit: 'calls/mo' };
  }
  if (typeof docsVal === 'number' && !hasDocLimit) {
    merged.documents = { value: docsVal, unit: 'documents' };
  }
  return merged;
}
