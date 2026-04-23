/**
 * Per billing length: shows $/mo and total for that period (e.g. $90/mo = $270 for 3 months).
 * Uses API `period_list_prices` + `period_prices` + `billing_periods_offered`.
 */
export default function PlanPeriodPriceBreakdown({
  periodListPrices,
  periodPrices,
  billingPeriodsOffered,
  className = '',
}: {
  periodListPrices?: Record<string, number>;
  periodPrices?: Record<string, number>;
  billingPeriodsOffered?: number[];
  /** Extra wrapper classes (e.g. Billing card spacing) */
  className?: string;
}) {
  if (!periodListPrices || !periodPrices) return null;

  const validKeys = new Set(Object.keys(periodPrices));
  const periods = (billingPeriodsOffered?.length
    ? [...new Set(billingPeriodsOffered)]
    : Object.keys(periodPrices).map((k) => parseInt(k, 10))
  )
    .filter((m) => !Number.isNaN(m) && validKeys.has(String(m)))
    .sort((a, b) => a - b);

  if (periods.length === 0) return null;

  return (
    <div className={`space-y-2 ${className}`}>
      <p className="text-[10px] font-semibold uppercase tracking-[0.14em] text-slate-500 dark:text-slate-400">
        Price by billing period
      </p>
      <ul className="space-y-1.5">
        {periods.map((m) => {
          const lk = String(m);
          const list = periodListPrices[lk];
          const sale = periodPrices[lk];
          if (list == null || sale == null) return null;
          const discounted = list > sale + 0.005;
          return (
            <li
              key={m}
              className="flex items-center justify-between gap-2 text-[11px] sm:text-xs"
            >
              <span className="shrink-0 font-medium text-slate-600 dark:text-slate-300">
                {m} month{m === 1 ? '' : 's'}
              </span>
              <div className="min-w-0 flex flex-col items-end gap-0.5 text-right tabular-nums sm:flex-row sm:flex-wrap sm:items-center sm:gap-x-2">
                {discounted ? (
                  <>
                    <span className="text-slate-400 line-through dark:text-slate-500">
                      ${list.toFixed(2)}/mo = ${(list * m).toFixed(2)}
                    </span>
                    <span className="font-semibold text-emerald-600 dark:text-emerald-400">
                      ${sale.toFixed(2)}/mo = ${(sale * m).toFixed(2)}
                    </span>
                  </>
                ) : (
                  <span className="font-medium text-slate-700 dark:text-slate-200">
                    ${sale.toFixed(2)}/mo = ${(sale * m).toFixed(2)}
                  </span>
                )}
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
