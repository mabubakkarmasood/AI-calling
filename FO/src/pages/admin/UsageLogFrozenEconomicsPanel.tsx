import type { UsageLogPurchaseSummaryStrip } from './adminPlanUsageHelpers';
import { formatUsdFromCents, usageLogPurchaseSummaryHasVisibleField } from './adminPlanUsageHelpers';

export interface UsageLogFrozenEconomicsPanelProps {
  purchaseSummary: UsageLogPurchaseSummaryStrip | null;
  sumUsedCentsEst: number | null | undefined;
  sumRemainingCentsEst: number | null | undefined;
}

/**
 * Purchase summary (frozen plan snapshot) + Σ used / Σ remaining (est.) — same labels and layout
 * as the footer of Admin → Usage log feature spreadsheet.
 */
export function UsageLogFrozenEconomicsPanel({
  purchaseSummary,
  sumUsedCentsEst,
  sumRemainingCentsEst,
}: UsageLogFrozenEconomicsPanelProps) {
  const anyUsed = sumUsedCentsEst != null && Number.isFinite(Number(sumUsedCentsEst));
  const anyRem = sumRemainingCentsEst != null && Number.isFinite(Number(sumRemainingCentsEst));
  const showPurchase = purchaseSummary && usageLogPurchaseSummaryHasVisibleField(purchaseSummary);

  if (!showPurchase && !anyUsed && !anyRem) {
    return null;
  }

  return (
    <div className="mt-5 pt-5 border-t border-gray-200 dark:border-gray-600 space-y-4">
      {(anyUsed || anyRem) && (
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <div className="rounded-lg border border-gray-200 dark:border-gray-600 bg-slate-50/80 dark:bg-slate-900/40 px-4 py-3">
            <div className="text-[10px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300">
              Σ used (est.)
            </div>
            {anyUsed ? (
              <div className="mt-1 font-mono text-sm font-semibold text-gray-900 dark:text-white">
                {formatUsdFromCents(Number(sumUsedCentsEst))}
              </div>
            ) : (
              <div className="mt-1 text-gray-400 font-mono text-sm">—</div>
            )}
          </div>
          <div className="rounded-lg border border-gray-200 dark:border-gray-600 bg-slate-50/80 dark:bg-slate-900/40 px-4 py-3">
            <div className="text-[10px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300">
              Σ remaining (est.)
            </div>
            {anyRem ? (
              <div className="mt-1 font-mono text-sm font-semibold text-gray-900 dark:text-white">
                {formatUsdFromCents(Number(sumRemainingCentsEst))}
              </div>
            ) : (
              <div className="mt-1 text-gray-400 font-mono text-sm">—</div>
            )}
          </div>
        </div>
      )}

      {showPurchase && purchaseSummary ? (
        <div className="rounded-lg border border-gray-200 dark:border-gray-600 bg-slate-50/90 dark:bg-slate-900/35 p-4">
          <div className="text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 mb-3">
            Purchase summary (frozen plan snapshot)
          </div>
          <div className="flex flex-col divide-y divide-gray-200/90 dark:divide-gray-700/70 text-[12px]">
            <div className="flex flex-row flex-wrap items-baseline gap-x-3 py-2.5 first:pt-0">
              <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 w-[11rem] shrink-0">
                Promo
              </span>
              <span className="font-medium text-gray-900 dark:text-gray-100 break-words min-w-0">
                {purchaseSummary.promoLabel?.trim() ? purchaseSummary.promoLabel : '\u00A0'}
              </span>
            </div>
            <div className="flex flex-row flex-wrap items-baseline gap-x-3 py-2.5">
              <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 w-[11rem] shrink-0">
                After promo $/mo
              </span>
              <span className="font-mono tabular-nums font-medium text-gray-900 dark:text-gray-100 min-w-0">
                {purchaseSummary.priceAfterPromoMonthly != null &&
                Number.isFinite(purchaseSummary.priceAfterPromoMonthly)
                  ? `$${purchaseSummary.priceAfterPromoMonthly.toFixed(2)}`
                  : '\u00A0'}
              </span>
            </div>
            <div className="flex flex-row flex-wrap items-baseline gap-x-3 py-2.5">
              <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 w-[11rem] shrink-0">
                Billing period
              </span>
              <span className="font-medium text-gray-900 dark:text-gray-100 min-w-0">
                {purchaseSummary.billingPeriodMonths != null && purchaseSummary.billingPeriodMonths >= 1
                  ? `${purchaseSummary.billingPeriodMonths} mo`
                  : '\u00A0'}
              </span>
            </div>
            <div className="flex flex-row flex-wrap items-baseline gap-x-3 py-2.5">
              <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 w-[11rem] shrink-0">
                Coupon
              </span>
              <span className="font-mono text-[11px] font-medium text-gray-900 dark:text-gray-100 break-all min-w-0">
                {purchaseSummary.couponLabel?.trim() ? purchaseSummary.couponLabel : '\u00A0'}
              </span>
            </div>
            <div className="flex flex-row flex-wrap items-baseline gap-x-3 py-2.5 last:pb-0">
              <span className="text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 w-[11rem] shrink-0">
                Total
              </span>
              <span className="font-mono tabular-nums font-semibold text-emerald-800 dark:text-emerald-300 min-w-0">
                {purchaseSummary.invoiceTotalUsd != null && Number.isFinite(purchaseSummary.invoiceTotalUsd)
                  ? `${purchaseSummary.currency} ${purchaseSummary.invoiceTotalUsd.toFixed(2)} (invoice)`
                  : purchaseSummary.periodTotalUsd != null && Number.isFinite(purchaseSummary.periodTotalUsd)
                    ? `${purchaseSummary.currency} ${purchaseSummary.periodTotalUsd.toFixed(2)} (eff.×period)`
                    : '\u00A0'}
              </span>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
