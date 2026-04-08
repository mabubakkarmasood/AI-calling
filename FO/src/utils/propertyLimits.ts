/** Absolute ceiling for per-property package limits (also caps module `max_data_limit`). */
export const MAX_PROPERTY_DATA_LIMIT_ABS = 5000;

export function getMaxDataLimitCap(row: { extra_metadata?: Record<string, unknown> | null }): number {
  const raw = row.extra_metadata && typeof row.extra_metadata === 'object' && 'max_data_limit' in row.extra_metadata
    ? Number((row.extra_metadata as { max_data_limit?: unknown }).max_data_limit)
    : NaN;
  if (!Number.isFinite(raw) || raw <= 0) return MAX_PROPERTY_DATA_LIMIT_ABS;
  return Math.min(MAX_PROPERTY_DATA_LIMIT_ABS, Math.max(1, Math.floor(raw)));
}

/** Clamp a package line limit to [0, cap]. Null stays null. */
export function clampDataLimitForPackage(
  row: { extra_metadata?: Record<string, unknown> | null },
  value: number | null | undefined,
): number | null {
  if (value == null || Number.isNaN(Number(value))) return null;
  const cap = getMaxDataLimitCap(row);
  return Math.max(0, Math.min(Math.floor(Number(value)), cap));
}
