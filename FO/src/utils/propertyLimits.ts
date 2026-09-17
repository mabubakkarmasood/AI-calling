/** Fallback ceiling for generic properties (projects, calls, minutes, etc.). */
export const MAX_PROPERTY_DATA_LIMIT_ABS = 5000;

export type PropertyLimitRow = {
  extra_metadata?: Record<string, unknown> | null;
  data_limit_unit?: string | null;
  feature_key?: string;
};

/** Hard ceiling for the admin "max limit for packages" field (varies by limit unit). */
export function getMaxDataLimitAbsoluteForRow(row: PropertyLimitRow): number {
  const unit = (row.data_limit_unit || '').toLowerCase();
  if (unit === 'tokens') return 10_000_000;
  if (unit === 'documents' || unit === 'products') return 100_000;
  return MAX_PROPERTY_DATA_LIMIT_ABS;
}

/** Default cap when admin has not saved `max_data_limit` yet. */
export function getDefaultMaxDataLimitForRow(row: PropertyLimitRow): number {
  const unit = (row.data_limit_unit || '').toLowerCase();
  if (unit === 'tokens') return 1_000_000;
  if (unit === 'documents' || unit === 'products') return 10_000;
  return MAX_PROPERTY_DATA_LIMIT_ABS;
}

/** Effective package-builder cap from saved metadata (or unit default). */
export function getMaxDataLimitCap(row: PropertyLimitRow): number {
  const abs = getMaxDataLimitAbsoluteForRow(row);
  const raw =
    row.extra_metadata && typeof row.extra_metadata === 'object' && 'max_data_limit' in row.extra_metadata
      ? Number((row.extra_metadata as { max_data_limit?: unknown }).max_data_limit)
      : NaN;
  if (!Number.isFinite(raw) || raw <= 0) return getDefaultMaxDataLimitForRow(row);
  return Math.min(abs, Math.max(1, Math.floor(raw)));
}

/** Clamp a package line limit to [0, cap]. Null stays null. */
export function clampDataLimitForPackage(
  row: PropertyLimitRow,
  value: number | null | undefined,
): number | null {
  if (value == null || Number.isNaN(Number(value))) return null;
  const cap = getMaxDataLimitCap(row);
  return Math.max(0, Math.min(Math.floor(Number(value)), cap));
}
