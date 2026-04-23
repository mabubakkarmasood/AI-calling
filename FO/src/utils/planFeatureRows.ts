import { FEATURES_CATALOG } from '../pages/admin/AdminPackages';

/** Human labels for limit keys that are not in the feature catalog */
const EXTRA_LIMIT_LABELS: Record<string, string> = {
  calls: 'Monthly calls',
  documents: 'Documents',
};

export type PlanFeatureRow = { key: string; label: string; limitText: string | null };

/**
 * One row per enabled feature, plus any extra keys present only in feature_limits.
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

export type PlanFeatureCategoryGroup = {
  category: string;
  rows: PlanFeatureRow[];
};

/** Groups enabled plan features by catalog category (Calling, Campaigns, …). Unknown keys → Other. */
export function groupPlanFeatureRowsByCategory(
  features: string[],
  featureLimits: Record<string, { value: number; unit: string }>,
): PlanFeatureCategoryGroup[] {
  const rows = buildPlanFeatureRows(features, featureLimits);
  const categoryOrder: string[] = [];
  for (const f of FEATURES_CATALOG) {
    if (!categoryOrder.includes(f.category)) categoryOrder.push(f.category);
  }
  categoryOrder.push('Other');

  const map = new Map<string, PlanFeatureRow[]>();
  for (const row of rows) {
    const cat = FEATURES_CATALOG.find((c) => c.key === row.key)?.category ?? 'Other';
    if (!map.has(cat)) map.set(cat, []);
    map.get(cat)!.push(row);
  }

  const out: PlanFeatureCategoryGroup[] = [];
  for (const cat of categoryOrder) {
    const list = map.get(cat);
    if (list && list.length > 0) out.push({ category: cat, rows: list });
  }
  return out;
}
