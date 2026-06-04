/** Display helpers for per-month limits vs multi-month term totals. */

export function termTotalFromMonthly(monthly: number, billingPeriodMonths: number): number {
  const bpm = Math.max(1, billingPeriodMonths || 1);
  return Math.max(0, Math.floor(monthly)) * bpm;
}

export function formatLimitPerMonth(value: number, unit: string): string {
  if (value <= 0) return `Unlimited ${unit}`;
  return `${value.toLocaleString()} ${unit}/month`;
}

/** Customer-facing: monthly cap + optional term commitment. */
export function formatLimitWithTerm(
  value: number,
  unit: string,
  billingPeriodMonths: number,
): string {
  if (value <= 0) return `Unlimited ${unit}`;
  const bpm = Math.max(1, billingPeriodMonths || 1);
  const monthly = formatLimitPerMonth(value, unit);
  if (bpm <= 1) return monthly;
  const term = termTotalFromMonthly(value, bpm);
  return `${monthly} (${term.toLocaleString()} ${unit} over ${bpm} mo — enforced monthly, unused expires)`;
}
