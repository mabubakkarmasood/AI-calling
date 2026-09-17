import { roundUsd } from './providerPricing';
import { unitPriceFromGridPrice, billingGridShowPrice } from './billingGridHelpers';

/** Package builder: sell price from module unit cost × package limit. */

export function isQuantityMultipliedBillingUnit(unit: string | undefined | null): boolean {
  return !!unit && ['per_call', 'per_minute', 'per_unit', 'per_month'].includes(unit);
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

/** Sell price when grid stores price for N units (admin Modules spreadsheet). */
export function computePackageLineSellPriceFromGrid(
  priceUsd: number,
  priceFor: number | null | undefined,
  howMany: number | null | undefined,
  priceUnit?: string | null,
): number {
  const total = billingGridShowPrice(priceUsd, priceFor, howMany);
  if (total != null) return total;
  return computePackageLineSellPrice({
    line_price: unitPriceFromGridPrice(priceUsd, priceFor),
    price_unit: priceUnit,
    data_limit: howMany,
  });
}
