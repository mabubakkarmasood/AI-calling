import { useMemo } from 'react';
import {
  catalogLabel,
  computeUsageLogPackagePoolMoney,
  formatUsdFromCents,
  limitUsedMetrics,
  usageLogFeatureMeterNote,
  usageLogMultiplyExplanation,
  usageLogRowTotalBalanceUsd,
  utilizationPercent,
  type BuilderLineSnap,
  type CurrentUsageRow,
  type FeatureModuleRateSnap,
  type UsageLogPurchaseSummaryStrip,
  usageLogPurchaseSummaryHasVisibleField,
} from './adminPlanUsageHelpers';

const th =
  'px-2.5 py-2.5 text-left text-[10px] font-semibold uppercase tracking-wide text-gray-700 dark:text-gray-200 border border-gray-300 dark:border-gray-600 bg-slate-100 dark:bg-slate-900/95';
const td =
  'px-2.5 py-2.5 text-[13px] border border-gray-300 dark:border-gray-600 align-middle text-gray-900 dark:text-gray-100';
const tdMono = `${td} font-mono tabular-nums text-[12px]`;
const rowEven = 'bg-white dark:bg-gray-800/30';
const rowOdd = 'bg-slate-50/90 dark:bg-gray-800/55';

function fmtMoney(v: unknown, decimals: number): string {
  if (v == null || v === '') return '—';
  const n = Number(v);
  if (Number.isNaN(n)) return '—';
  return n.toFixed(decimals);
}

function catalogCols(rate: FeatureModuleRateSnap | undefined): { unit: string; base: string } {
  if (!rate || typeof rate !== 'object') {
    return { unit: '—', base: '—' };
  }
  return {
    unit: (rate.price_unit || '').trim() || '—',
    base: rate.base_price_usd != null ? `$${fmtMoney(rate.base_price_usd, 2)}` : '—',
  };
}

function packageCols(line: BuilderLineSnap | undefined): { sell: string; unit: string } {
  if (!line) {
    return { sell: '—', unit: '—' };
  }
  const sell =
    line.sell_price != null && !Number.isNaN(Number(line.sell_price))
      ? `$${fmtMoney(line.sell_price, 2)}`
      : '—';
  const unit = (line.price_unit || '').toString().trim() || '—';
  return { sell, unit };
}

function UtilCell({ pct }: { pct: number | null }) {
  if (pct == null) {
    return <span className="text-gray-400">—</span>;
  }
  const w = Math.min(100, Math.max(0, pct));
  return (
    <div className="space-y-1 w-full min-w-0">
      <div className="text-[11px] font-mono font-semibold tabular-nums text-gray-800 dark:text-gray-100">
        {pct.toFixed(0)}%
      </div>
      <div className="h-2.5 w-full min-w-[4rem] rounded-sm bg-gray-200 dark:bg-gray-600 ring-1 ring-inset ring-gray-400/40 dark:ring-gray-500/50 overflow-hidden">
        <div
          className="h-full rounded-sm bg-gradient-to-r from-emerald-500 to-teal-500"
          style={{ width: `${w}%` }}
        />
      </div>
    </div>
  );
}

export interface UsageLogFeatureSpreadsheetProps {
  features: string[];
  featureLimits: Record<string, { value: number; unit: string }>;
  purchasedLinesMerged: BuilderLineSnap[];
  current_usage: CurrentUsageRow;
  planCap: { max_calls_per_month: number; max_documents: number };
  ratesByFeature: Record<string, FeatureModuleRateSnap>;
  billingMonth: string;
  invoiceAmountUsd?: number | null;
  invoiceCurrency?: string;
  /** Second footer row: promo, after-promo $/mo, billing period, coupon, total (from frozen snapshot). */
  purchaseSummary?: UsageLogPurchaseSummaryStrip | null;
  /** Backend mirror of pool $ math (preferred when present). */
  packagePoolFromApi?: {
    pool_cents: number;
    by_feature: Record<string, { used_cents: number | null; remaining_cents: number | null }>;
  } | null;
}

function normalizePoolFromApi(
  api: UsageLogFeatureSpreadsheetProps['packagePoolFromApi'],
): { poolCents: number; byFeature: Record<string, { usedCents: number | null; remainingCents: number | null }> } | null {
  if (!api || typeof api.pool_cents !== 'number') return null;
  const byFeature: Record<string, { usedCents: number | null; remainingCents: number | null }> = {};
  const raw = api.by_feature && typeof api.by_feature === 'object' ? api.by_feature : {};
  for (const k of Object.keys(raw)) {
    const row = raw[k];
    byFeature[k] = {
      usedCents: row?.used_cents != null ? Number(row.used_cents) : null,
      remainingCents: row?.remaining_cents != null ? Number(row.remaining_cents) : null,
    };
  }
  return { poolCents: api.pool_cents, byFeature };
}

function sumPackageSellForFeatures(featureKeys: string[], merged: BuilderLineSnap[]): number {
  const set = new Set(featureKeys);
  let s = 0;
  for (const li of merged) {
    const fk = li.feature_key;
    if (!fk || !set.has(fk)) continue;
    const sp = li.sell_price;
    if (sp != null && !Number.isNaN(Number(sp))) s += Number(sp);
  }
  return Math.round(s * 100) / 100;
}

function entitlementPeriodLabel(cu: CurrentUsageRow): string | null {
  const start = cu.period_started_at?.trim();
  const end = cu.period_ends_at?.trim();
  if (!start && !end) return null;
  const fmt = (raw: string) => {
    const d = new Date(raw);
    if (Number.isNaN(d.getTime())) return raw.slice(0, 10);
    return d.toLocaleDateString(undefined, { year: 'numeric', month: 'short', day: 'numeric' });
  };
  if (start && end) return `Entitlement period ${fmt(start)} – ${fmt(end)}`;
  if (start) return `Entitlement from ${fmt(start)}`;
  return `Entitlement until ${fmt(end!)}`;
}

export function UsageLogFeatureSpreadsheet({
  features,
  featureLimits,
  purchasedLinesMerged,
  current_usage,
  planCap,
  ratesByFeature,
  billingMonth,
  invoiceAmountUsd,
  invoiceCurrency = 'USD',
  purchaseSummary = null,
  packagePoolFromApi = null,
}: UsageLogFeatureSpreadsheetProps) {
  const packageMoney = useMemo(() => {
    const fromApi = normalizePoolFromApi(packagePoolFromApi);
    if (fromApi) return fromApi;
    return computeUsageLogPackagePoolMoney(
      features,
      featureLimits,
      purchasedLinesMerged,
      current_usage,
      planCap,
      ratesByFeature as Record<string, FeatureModuleRateSnap | undefined>,
    );
  }, [
    packagePoolFromApi,
    features,
    featureLimits,
    purchasedLinesMerged,
    current_usage,
    planCap,
    ratesByFeature,
  ]);

  const rows = features.map((f) => {
    const metrics = limitUsedMetrics(f, featureLimits, purchasedLinesMerged, current_usage, planCap);
    const line = purchasedLinesMerged.find((li) => li.feature_key === f);
    const rate = ratesByFeature[f];
    const cat = catalogCols(rate);
    const pkg = packageCols(line);
    const pct = utilizationPercent(metrics);
    const money = packageMoney.byFeature[f] || { usedCents: null, remainingCents: null };
    const multiplyLabel = usageLogMultiplyExplanation(
      metrics,
      line,
      pkg.unit,
      money.usedCents,
      money.remainingCents,
      rate,
    );
    const meterNote = usageLogFeatureMeterNote(f, pkg.unit);
    const balanceUsd = usageLogRowTotalBalanceUsd(line, money.usedCents, money.remainingCents);
    return {
      f,
      metrics,
      cat,
      pkg,
      pct,
      usedCents: money.usedCents,
      remainingCents: money.remainingCents,
      multiplyLabel,
      balanceUsd,
      meterNote,
    };
  });

  const sumSell = sumPackageSellForFeatures(features, purchasedLinesMerged);
  const utilRows = rows.filter((r) => utilizationPercent(r.metrics) != null);
  const avgUtil =
    utilRows.length > 0
      ? Math.round(
          (utilRows.reduce((a, r) => a + (utilizationPercent(r.metrics) ?? 0), 0) / utilRows.length) * 10,
        ) / 10
      : null;

  const sumUsedCents = rows.reduce((acc, r) => acc + (r.usedCents != null ? r.usedCents : 0), 0);
  const sumRemainingCents = rows.reduce((acc, r) => acc + (r.remainingCents != null ? r.remainingCents : 0), 0);
  const sumBalanceUsd = rows.reduce(
    (acc, r) => (r.balanceUsd != null && Number.isFinite(r.balanceUsd) ? acc + r.balanceUsd : acc),
    0,
  );
  const anyUsed = rows.some((r) => r.usedCents != null);
  const anyRem = rows.some((r) => r.remainingCents != null);
  const anyBalance = rows.some((r) => r.balanceUsd != null && Number.isFinite(r.balanceUsd));

  const entitlementLabel = entitlementPeriodLabel(current_usage);

  return (
    <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden ring-1 ring-black/[0.03] dark:ring-white/[0.04]">
      <div className="border-b border-gray-200 dark:border-gray-700/80 px-5 py-4 bg-gradient-to-r from-white to-slate-50/80 dark:from-gray-800/80 dark:to-gray-900/40">
        <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Per-feature usage & pricing</h3>
        <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
          Billing month {billingMonth}
          {entitlementLabel ? ` · ${entitlementLabel}` : null}
        </p>
      </div>

      <div className="w-full overflow-x-auto">
        <table className="w-full border-collapse text-sm table-fixed min-w-0">
          <colgroup>
            <col style={{ width: '3%' }} />
            <col style={{ width: '15%' }} />
            <col style={{ width: '7%' }} />
            <col style={{ width: '7%' }} />
            <col style={{ width: '7%' }} />
            <col style={{ width: '7%' }} />
            <col style={{ width: '7%' }} />
            <col style={{ width: '7%' }} />
            <col style={{ width: '8%' }} />
            <col style={{ width: '12%' }} />
            <col style={{ width: '8%' }} />
            <col style={{ width: '9%' }} />
            <col style={{ width: '9%' }} />
          </colgroup>
          <thead>
            <tr>
              <th className={`${th} text-center`}>#</th>
              <th className={th}>Feature</th>
              <th
                className={`${th} normal-case`}
                title="How this feature is billed in the module catalog (e.g. per minute, per call, flat)."
              >
                Module unit
              </th>
              <th
                className={`${th} text-right normal-case`}
                title="Base price in USD from the frozen module snapshot (payment or plan apply)."
              >
                Frozen module base price
              </th>
              <th className={`${th} text-right`}>Pkg sell</th>
              <th className={th}>Pkg unit</th>
              <th className={th}>Limit</th>
              <th className={th}>Used</th>
              <th className={th}>Utilization</th>
              <th
                className={`${th} normal-case`}
                title="How used amount maps to dollars (used × implied $/unit, or flat % of limit), aligned with Total amount used when estimated."
              >
                Multiply
              </th>
              <th
                className={`${th} text-right normal-case`}
                title="Per-feature balance envelope: package sell for this line when set, otherwise estimated pool slice (used + remaining $)."
              >
                Total balance
              </th>
              <th
                className={`${th} text-right normal-case`}
                title="Share of Σ pkg sell (capped rows): pool split by line sell (else frozen module base), then × (used ÷ limit)."
              >
                Total amount used
              </th>
              <th
                className={`${th} text-right normal-case`}
                title="Same feature slice × (remaining ÷ limit). Rows with $0 pkg sell are outside the pool."
              >
                Remaining amount
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ f, metrics, cat, pkg, pct, usedCents, remainingCents, multiplyLabel, balanceUsd, meterNote }, i) => {
              const limitEmpty = metrics.limit === '—';
              const usedEmpty = metrics.used === '—';
              const stripe = i % 2 === 0 ? rowEven : rowOdd;
              return (
                <tr key={`${f}-${i}`} className={`${stripe} hover:bg-amber-50/50 dark:hover:bg-amber-950/25 transition-colors`}>
                  <td className={`${tdMono} text-center text-gray-500`}>{i + 1}</td>
                  <td className={`${td} font-medium break-words hyphens-auto`}>
                    <span>{catalogLabel(f)}</span>
                    {meterNote ? (
                      <p className="mt-0.5 text-[10px] font-normal leading-snug text-gray-500 dark:text-gray-400">
                        {meterNote}
                      </p>
                    ) : null}
                  </td>
                  <td className={`${tdMono} text-[11px] break-all`}>{cat.unit}</td>
                  <td className={`${tdMono} text-right`}>{cat.base}</td>
                  <td className={`${tdMono} text-right text-amber-900 dark:text-amber-200`}>{pkg.sell}</td>
                  <td className={`${tdMono} text-[11px] break-all`}>{pkg.unit}</td>
                  <td className={tdMono}>
                    {limitEmpty ? (
                      <span className="text-gray-400 italic text-[11px]">Not set</span>
                    ) : (
                      <span className="break-words">{metrics.limit}</span>
                    )}
                  </td>
                  <td className={tdMono}>
                    {usedEmpty ? <span className="text-gray-400">—</span> : <span className="break-words">{metrics.used}</span>}
                  </td>
                  <td className={`${td} min-w-0`}>
                    <UtilCell pct={pct} />
                  </td>
                  <td className={`${td} text-[11px] leading-snug break-words hyphens-auto min-w-[7rem]`}>
                    {multiplyLabel === '—' ? <span className="text-gray-400">—</span> : multiplyLabel}
                  </td>
                  <td className={`${tdMono} text-right`}>
                    {balanceUsd != null && Number.isFinite(balanceUsd) ? (
                      balanceUsd.toLocaleString(undefined, { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 2 })
                    ) : (
                      <span className="text-gray-400">—</span>
                    )}
                  </td>
                  <td className={`${tdMono} text-right`}>
                    {usedCents != null ? formatUsdFromCents(usedCents) : <span className="text-gray-400">—</span>}
                  </td>
                  <td className={`${tdMono} text-right`}>
                    {remainingCents != null ? formatUsdFromCents(remainingCents) : <span className="text-gray-400">—</span>}
                  </td>
                </tr>
              );
            })}
          </tbody>
          <tfoot>
            <tr className="bg-gradient-to-r from-slate-200/95 via-slate-100 to-slate-100 dark:from-slate-800 dark:via-slate-800 dark:to-slate-900 border-t-2 border-slate-400 dark:border-slate-500">
              <td colSpan={2} className={`${td} font-semibold text-gray-900 dark:text-gray-50 py-3`}>
                Summary
              </td>
              <td colSpan={2} className={`${td} py-3 text-xs text-gray-700 dark:text-gray-200`}>
                {features.length} feature{features.length === 1 ? '' : 's'} in plan
              </td>
              <td colSpan={2} className={`${tdMono} py-3 font-semibold text-gray-900 dark:text-white`}>
                Σ pkg sell{' '}
                {sumSell > 0 ? (
                  <span className="text-emerald-800 dark:text-emerald-300">${sumSell.toFixed(2)}</span>
                ) : (
                  <span className="text-gray-400 font-normal">—</span>
                )}
              </td>
              <td className={`${td} py-3 text-xs text-gray-500`}>—</td>
              <td className={`${tdMono} py-3 font-semibold`}>
                {invoiceAmountUsd != null && invoiceAmountUsd !== undefined ? (
                  <span className="text-emerald-800 dark:text-emerald-300" title="Recorded invoice / checkout amount">
                    {invoiceCurrency} {Number(invoiceAmountUsd).toFixed(2)}
                  </span>
                ) : (
                  <span className="text-gray-400 font-normal text-[11px]">No invoice $</span>
                )}
              </td>
              <td className={`${td} py-3 min-w-0`}>
                <div className="text-[10px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300">
                  Avg limit use
                </div>
                {avgUtil != null ? (
                  <div className="mt-1 font-mono text-sm font-semibold text-gray-900 dark:text-white">{avgUtil.toFixed(0)}%</div>
                ) : (
                  <div className="mt-1 text-gray-400 font-mono text-sm">—</div>
                )}
              </td>
              <td className={`${td} py-3 text-xs text-gray-400`}>—</td>
              <td className={`${tdMono} py-3 text-right align-top`}>
                <div className="text-[10px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300">
                  Σ total balance
                </div>
                {anyBalance ? (
                  <div className="mt-1 font-mono text-sm font-semibold text-gray-900 dark:text-white">
                    {sumBalanceUsd.toLocaleString(undefined, {
                      style: 'currency',
                      currency: 'USD',
                      minimumFractionDigits: 2,
                      maximumFractionDigits: 2,
                    })}
                  </div>
                ) : (
                  <div className="mt-1 text-gray-400 font-mono text-sm">—</div>
                )}
              </td>
              <td className={`${tdMono} py-3 text-right align-top`}>
                <div className="text-[10px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300">
                  Σ used (est.)
                </div>
                {anyUsed ? (
                  <div className="mt-1 font-mono text-sm font-semibold text-gray-900 dark:text-white">{formatUsdFromCents(sumUsedCents)}</div>
                ) : (
                  <div className="mt-1 text-gray-400 font-mono text-sm">—</div>
                )}
              </td>
              <td className={`${tdMono} py-3 text-right align-top`}>
                <div className="text-[10px] font-semibold uppercase tracking-wide text-gray-600 dark:text-gray-300">
                  Σ remaining (est.)
                </div>
                {anyRem ? (
                  <div className="mt-1 font-mono text-sm font-semibold text-gray-900 dark:text-white">
                    {formatUsdFromCents(sumRemainingCents)}
                  </div>
                ) : (
                  <div className="mt-1 text-gray-400 font-mono text-sm">—</div>
                )}
              </td>
            </tr>
            {purchaseSummary && usageLogPurchaseSummaryHasVisibleField(purchaseSummary) ? (
              <tr className="bg-slate-100/90 dark:bg-slate-900/50 border-t border-slate-300 dark:border-slate-600">
                <td colSpan={13} className={`${td} py-3 px-3`}>
                  <div className="ml-auto flex w-fit max-w-full flex-col sm:max-w-md">
                    <div className="text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 mb-2 text-right">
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
                        {purchaseSummary.invoiceTotalUsd != null &&
                        Number.isFinite(purchaseSummary.invoiceTotalUsd)
                          ? `${purchaseSummary.currency} ${purchaseSummary.invoiceTotalUsd.toFixed(2)} (invoice)`
                          : purchaseSummary.periodTotalUsd != null && Number.isFinite(purchaseSummary.periodTotalUsd)
                            ? `${purchaseSummary.currency} ${purchaseSummary.periodTotalUsd.toFixed(2)} (eff.×period)`
                            : '\u00A0'}
                      </span>
                    </div>
                  </div>
                  </div>
                </td>
              </tr>
            ) : null}
          </tfoot>
        </table>
      </div>
    </div>
  );
}
