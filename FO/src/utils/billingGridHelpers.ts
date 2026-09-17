import { roundUsd } from './providerPricing';

/** Billing modes removed platform-wide. */
export const DISALLOWED_BILLING_UNITS = new Set(['flat']);

export function filterBillingOptionsNoFlat<T extends { unit: string }>(options: T[]): T[] {
  return options.filter((o) => !DISALLOWED_BILLING_UNITS.has(o.unit));
}

/** Unit price derived from grid: Price ÷ Price for. */
export function unitPriceFromGridPrice(price: number, priceFor: number | null | undefined): number {
  const pf = priceFor != null && priceFor > 0 ? priceFor : 1;
  return roundUsd(Math.max(0, Number(price) || 0) / pf, 4);
}

/**
 * Show price = Price × (How many ÷ Price for).
 * Example: $10 for 5 projects, how many 10 → $20.
 */
export function billingGridShowPrice(
  price: number,
  priceFor: number | null | undefined,
  howMany: number | null | undefined,
): number | null {
  if (howMany == null || howMany <= 0) return null;
  const pf = priceFor != null && priceFor > 0 ? priceFor : 1;
  const p = Math.max(0, Number(price) || 0);
  return roundUsd(p * (howMany / pf), 4);
}

export function formatBillingGridTotal(total: number | null): string {
  if (total == null) return '—';
  return `$${total.toFixed(2)}`;
}

/** @deprecated use billingGridShowPrice */
export function billingGridTotalPrice(
  _unit: string,
  priceForOne: number,
  quantity: number | null | undefined,
): number | null {
  return billingGridShowPrice(priceForOne, 1, quantity);
}
