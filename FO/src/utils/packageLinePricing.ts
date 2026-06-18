/** Package builder: sell price from module unit cost × package limit. */

import { roundUsd } from './providerPricing';

const QUANTITY_MULTIPLIED_UNITS = new Set(['per_call', 'per_minute', 'per_unit']);

export function isQuantityMultipliedBillingUnit(unit: string | undefined | null): boolean {
  return !!unit && QUANTITY_MULTIPLIED_UNITS.has(unit);
}

export function computePackageLineSellPrice(line: {
  line_price: number;
  price_unit?: string | null;
  data_limit?: number | null;
}): number {
  const unitPrice = Math.max(0, roundUsd(Number(line.line_price) || 0, 4));
  const unit = (line.price_unit || '').trim();
  const limit = line.data_limit;
  if (isQuantityMultipliedBillingUnit(unit) && limit != null && limit > 0) {
    return roundUsd(unitPrice * limit, 4);
  }
  return unitPrice;
}
