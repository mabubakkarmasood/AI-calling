import { getLinePriceAndLimitForRow, type ModuleRowBilling } from './billingOptions';
import { isAgentFeatureKey } from './moduleCategoryConfig';

const KNOWLEDGE_BASE_FEATURES = new Set(['knowledge_base_calling', 'knowledge_base_chat']);

/** Resolve limit unit for package builder + feature_limits (documents vs tokens vs calls…). */
export function resolvePackageLimitUnit(
  row: ModuleRowBilling,
  priceUnit: string,
  line?: { data_limit_unit?: string | null } | null,
): string | null {
  const fromLine = line?.data_limit_unit?.trim();
  if (fromLine) return fromLine;

  const fromBilling = getLinePriceAndLimitForRow(row, priceUnit, row.category || '').data_limit_unit;
  if (fromBilling) return fromBilling;

  const pu = (priceUnit || '').trim();
  if (pu === 'per_unit' && KNOWLEDGE_BASE_FEATURES.has(row.feature_key)) {
    return 'documents';
  }
  if (pu === 'per_unit' && isAgentFeatureKey(row.feature_key)) {
    return 'tokens';
  }
  if (pu === 'per_minute') return 'minutes';
  if (pu === 'per_call') return 'calls';

  if (row.data_limit_unit?.trim()) return row.data_limit_unit.trim();

  return null;
}
