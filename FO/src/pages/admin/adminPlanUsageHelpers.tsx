import { FEATURES_CATALOG, FEATURE_LIMIT_UNITS } from './AdminPackages';
import {
  formatDurationSeconds,
  formatMinuteLimitLabel,
  isMinuteMeteredLimitUnit,
} from '../../utils/voiceUsageDisplay';

export interface BuilderLineSnap {
  feature_key: string;
  label?: string;
  line_price?: number;
  sell_price?: number;
  price_unit?: string;
  data_limit?: number | null;
  data_limit_unit?: string | null;
}

const AGGREGATE_ONLY_FEATURE_KEYS = new Set([
  'outbound_calling',
  'inbound_calling',
  'knowledge_base_calling',
  'knowledge_base_chat',
  'knowledge_base_ecommerce',
]);

export interface CurrentUsageRow {
  month: string;
  calls_used: number;
  calls_limit: number;
  calls_remaining: number;
  documents_used: number;
  documents_limit: number;
  documents_remaining: number;
  tokens_used: number;
  /** Per-feature meters for the active entitlement period (from registry). */
  features?: Record<string, number>;
  entitlement_id?: string | null;
  period_started_at?: string | null;
  period_ends_at?: string | null;
  usage_frozen?: boolean;
  package_status?: 'active' | 'suspended' | string;
}

export function catalogLabel(key: string): string {
  return FEATURES_CATALOG.find((f) => f.key === key)?.label || key;
}

export function usedForLimitUnit(unit: string, cu: CurrentUsageRow, featureKey?: string): number | null {
  const feats = cu.features;
  const u = (unit || '').toLowerCase();

  if (u === 'minutes' || u === 'minute' || u === 'min') {
    if (featureKey === 'outbound_calling' && feats && Object.prototype.hasOwnProperty.call(feats, 'outbound_calling')) {
      const v = feats.outbound_calling;
      if (typeof v === 'number' && !Number.isNaN(v)) return v;
    }
    if (featureKey === 'inbound_calling' && feats && Object.prototype.hasOwnProperty.call(feats, 'inbound_calling')) {
      const v = feats.inbound_calling;
      if (typeof v === 'number' && !Number.isNaN(v)) return v;
    }
  }

  if (featureKey === 'outbound_calling') {
    if (feats && Object.prototype.hasOwnProperty.call(feats, 'outbound_calling')) {
      const v = feats.outbound_calling;
      if (typeof v === 'number' && !Number.isNaN(v)) return v;
    }
    return cu.calls_used;
  }
  if (featureKey === 'inbound_calling') {
    if (feats && Object.prototype.hasOwnProperty.call(feats, 'inbound_calling')) {
      const v = feats.inbound_calling;
      if (typeof v === 'number' && !Number.isNaN(v)) return v;
    }
    return 0;
  }
  if (featureKey === 'ivr_mode') {
    if (feats && Object.prototype.hasOwnProperty.call(feats, 'ivr_mode')) {
      const v = feats.ivr_mode;
      if (typeof v === 'number' && !Number.isNaN(v)) return v;
    }
    return 0;
  }
  if (featureKey === 'knowledge_base_calling' || featureKey === 'knowledge_base_chat' || featureKey === 'knowledge_base_ecommerce') {
    const u = (unit || '').toLowerCase();
    if (u === 'tokens' || u === 'token') {
      return cu.tokens_used;
    }
    return cu.documents_used;
  }

  if (featureKey && feats && !AGGREGATE_ONLY_FEATURE_KEYS.has(featureKey) && Object.prototype.hasOwnProperty.call(feats, featureKey)) {
    const v = feats[featureKey];
    if (typeof v === 'number' && !Number.isNaN(v)) return v;
  }

  if (u === 'calls' || u === 'call') {
    if (featureKey === 'inbound_calling' || featureKey === 'ivr_mode') {
      return 0;
    }
    return cu.calls_used;
  }
  if (u === 'tokens' || u === 'token') return cu.tokens_used;
  if (u === 'imports' || u === 'documents' || u === 'document' || u === 'docs') return cu.documents_used;
  return null;
}

export function mergeBuilderLinesForDisplay(purchased: BuilderLineSnap[], live: BuilderLineSnap[]): BuilderLineSnap[] {
  const liveBy = new Map<string, BuilderLineSnap>(
    live.filter((l) => l.feature_key).map((l) => [l.feature_key!, { ...l }]),
  );
  const keys = new Set<string>([
    ...(purchased.map((p) => p.feature_key).filter(Boolean) as string[]),
    ...liveBy.keys(),
  ]);
  const out: BuilderLineSnap[] = [];
  for (const fk of keys) {
    const L = { ...(liveBy.get(fk) || {}) } as BuilderLineSnap;
    const P = purchased.find((p) => p.feature_key === fk) || {};
    const m = { ...L, ...P } as BuilderLineSnap;
    if ((m.data_limit == null || m.data_limit === 0) && L.data_limit) {
      m.data_limit = L.data_limit;
    }
    out.push(m);
  }
  return out;
}

export function limitUsedMetrics(
  featureKey: string,
  featureLimits: Record<string, { value: number; unit: string }>,
  purchasedLines: BuilderLineSnap[],
  cu: CurrentUsageRow,
  planCap?: { max_calls_per_month: number; max_documents: number },
): {
  limit: string;
  used: string;
  remaining: string;
  limitNum: number;
  usedNum: number | null;
  remainingNum: number | null;
  /** Compare used vs cap in seconds when minute-metered voice. */
  limitCapacity: number;
  isMinuteVoice: boolean;
} {
  const fl = featureLimits[featureKey];
  const line = purchasedLines.find((li) => li.feature_key === featureKey);
  const defaultUnit = FEATURE_LIMIT_UNITS[featureKey] || '';

  let limit = '—';
  let limitNum = 0;
  if (fl && fl.value > 0) {
    limitNum = fl.value;
    if (isMinuteMeteredLimitUnit(fl.unit, line?.price_unit)) {
      limit = formatMinuteLimitLabel(limitNum);
    } else {
      limit = `${fl.value.toLocaleString()} ${fl.unit}`;
    }
  } else if (line?.data_limit != null && line.data_limit > 0) {
    limitNum = line.data_limit;
    if (isMinuteMeteredLimitUnit(line.data_limit_unit || '', line.price_unit)) {
      limit = formatMinuteLimitLabel(limitNum);
    } else {
      limit = defaultUnit ? `${line.data_limit.toLocaleString()} ${defaultUnit}` : String(line.data_limit);
    }
  }

  const isMinuteVoice =
    (featureKey === 'outbound_calling' || featureKey === 'inbound_calling') &&
    limitNum > 0 &&
    isMinuteMeteredLimitUnit(fl?.unit || line?.data_limit_unit || defaultUnit, line?.price_unit);

  if (limitNum <= 0 && planCap && planCap.max_calls_per_month > 0) {
    if (featureKey === 'outbound_calling' || featureKey === 'inbound_calling') {
      if (!isMinuteVoice) {
        limitNum = planCap.max_calls_per_month;
        limit = `${limitNum.toLocaleString()} calls`;
      }
    }
  }

  let kbDocLimitFromPlanCap = false;
  if (limitNum <= 0 && planCap && planCap.max_documents > 0) {
    if (featureKey === 'knowledge_base_calling' || featureKey === 'knowledge_base_chat' || featureKey === 'knowledge_base_ecommerce') {
      limitNum = planCap.max_documents;
      limit = `${limitNum.toLocaleString()} documents`;
      kbDocLimitFromPlanCap = true;
    }
  }

  let unitForUsage = (
    fl?.unit ||
    line?.data_limit_unit ||
    defaultUnit ||
    (limitNum > 0 && (featureKey === 'outbound_calling' || featureKey === 'inbound_calling') ? 'calls' : '') ||
    ''
  ).trim();
  if (isMinuteVoice) {
    unitForUsage = 'minutes';
  }
  if (kbDocLimitFromPlanCap) {
    unitForUsage = 'documents';
  }
  const n = usedForLimitUnit(unitForUsage, cu, featureKey);

  const limitCapacity = isMinuteVoice && limitNum > 0 ? limitNum * 60 : limitNum;

  let used = '—';
  let remaining = '—';
  let remainingNum: number | null = null;
  if (n != null) {
    if (isMinuteVoice) {
      used = formatDurationSeconds(n);
      if (limitCapacity > 0) {
        remainingNum = Math.max(limitCapacity - n, 0);
        remaining = formatDurationSeconds(remainingNum);
      }
    } else {
      used = `${n.toLocaleString()}${unitForUsage ? ` ${unitForUsage}` : ''}`;
      if (limitNum > 0) {
        remainingNum = Math.max(limitNum - n, 0);
        remaining = `${remainingNum.toLocaleString()}${unitForUsage ? ` ${unitForUsage}` : ''}`;
      }
    }
  }

  return {
    limit,
    used,
    remaining,
    limitNum,
    usedNum: n,
    remainingNum,
    limitCapacity,
    isMinuteVoice,
  };
}

export type LimitUsedMetricsResult = ReturnType<typeof limitUsedMetrics>;

/** Denominator for % and progress bars — seconds when minute-metered voice. */
export function utilizationCapacity(metrics: LimitUsedMetricsResult): number {
  if (metrics.limitCapacity > 0) return metrics.limitCapacity;
  return metrics.limitNum;
}

/** Utilization 0–100 for bars and usage-log cells. */
export function utilizationPercent(metrics: LimitUsedMetricsResult): number | null {
  const cap = utilizationCapacity(metrics);
  if (cap <= 0 || metrics.usedNum == null) return null;
  return Math.min(100, Math.round((metrics.usedNum / cap) * 1000) / 10);
}

/** Values for FeatureLimitBar — same units on both axes. */
export function limitBarValues(metrics: LimitUsedMetricsResult): { used: number; limit: number } | null {
  const cap = utilizationCapacity(metrics);
  if (cap <= 0 || metrics.usedNum == null) return null;
  return { used: metrics.usedNum, limit: cap };
}

export function catalogDescription(key: string): string | null {
  const d = FEATURES_CATALOG.find((f) => f.key === key)?.description;
  return d?.trim() ? d : null;
}

/** Metering note for usage-log rows (e.g. follow-up campaigns vs outbound minutes). */
export function usageLogFeatureMeterNote(featureKey: string, pkgUnitRaw: string): string | null {
  const pkgU = (pkgUnitRaw || '').toLowerCase();
  if (featureKey === 'follow_up_calls') {
    return 'Counts follow-up outbound calls placed (Lead Follow-Up board or follow-up campaigns), not campaign records created.';
  }
  if (
    (featureKey === 'outbound_calling' || featureKey === 'inbound_calling') &&
    (pkgU === 'per_minute' || pkgU.includes('minute'))
  ) {
    return 'Per-minute voice: usage is billable seconds (short calls may use a minimum block, e.g. 60 sec).';
  }
  return null;
}

export function packageIdFromDetail(
  purchased: { snapshot: Record<string, unknown> | null } | undefined,
  planId: string | null | undefined,
): string {
  const snap = purchased?.snapshot;
  if (snap && typeof snap === 'object' && snap !== null && 'plan_id' in snap) {
    const pid = (snap as { plan_id?: unknown }).plan_id;
    if (pid != null && String(pid).trim() !== '') return String(pid);
  }
  return planId != null && String(planId).trim() !== '' ? String(planId) : '';
}

export type FeatureModuleRateSnap = {
  price_unit?: string;
  base_price_usd?: number;
  individual_price_usd?: number;
};

export function formatUsdFromCents(cents: number): string {
  return (cents / 100).toLocaleString(undefined, { style: 'currency', currency: 'USD' });
}

/**
 * Usage log only: split **Σ pkg sell (capped rows)** across features by weight (pkg sell, else frozen module base),
 * then prorate each slice by **used ÷ limit** and **remaining ÷ limit**. Does not use module meter.
 * Rows without tracked usage keep null $ amounts.
 */
export function computeUsageLogPackagePoolMoney(
  features: string[],
  featureLimits: Record<string, { value: number; unit: string }>,
  purchasedLines: BuilderLineSnap[],
  cu: CurrentUsageRow,
  planCap: { max_calls_per_month: number; max_documents: number },
  ratesByFeature: Record<string, FeatureModuleRateSnap | undefined>,
): { poolCents: number; byFeature: Record<string, { usedCents: number | null; remainingCents: number | null }> } {
  const byFeature: Record<string, { usedCents: number | null; remainingCents: number | null }> = {};
  for (const f of features) {
    byFeature[f] = { usedCents: null, remainingCents: null };
  }

  type El = {
    fk: string;
    limitNum: number;
    limitCapacity: number;
    usedNum: number | null;
    remainingNum: number | null;
    line: BuilderLineSnap | undefined;
    rate: FeatureModuleRateSnap | undefined;
  };
  const eligible: El[] = [];
  for (const f of features) {
    const metrics = limitUsedMetrics(f, featureLimits, purchasedLines, cu, planCap);
    const line = purchasedLines.find((li) => li.feature_key === f);
    const rate = ratesByFeature[f];
    if (metrics.limitNum > 0) {
      eligible.push({
        fk: f,
        limitNum: metrics.limitNum,
        limitCapacity: metrics.limitCapacity,
        usedNum: metrics.usedNum,
        remainingNum: metrics.remainingNum,
        line,
        rate,
      });
    }
  }

  let poolDollars = 0;
  for (const e of eligible) {
    const sp = e.line?.sell_price;
    if (sp != null && Number.isFinite(Number(sp)) && Number(sp) > 0) {
      poolDollars += Number(sp);
    }
  }
  const poolCents = Math.max(0, Math.round(poolDollars * 100));
  if (eligible.length === 0 || poolCents <= 0) {
    return { poolCents, byFeature };
  }

  const weights = eligible.map((e) => {
    const sp = e.line?.sell_price;
    if (sp != null && Number.isFinite(Number(sp)) && Number(sp) > 0) return Number(sp);
    const b = Number(e.rate?.base_price_usd ?? 0);
    if (Number.isFinite(b) && b > 0) return b;
    return 1e-6;
  });
  const sumW = weights.reduce((a, w) => a + w, 0);
  const allocs: number[] = [];
  let sumAlloc = 0;
  for (let i = 0; i < eligible.length; i++) {
    const c = Math.round((poolCents * weights[i]) / sumW);
    allocs.push(c);
    sumAlloc += c;
  }
  const drift = poolCents - sumAlloc;
  if (drift !== 0 && allocs.length > 0) {
    allocs[allocs.length - 1] += drift;
  }

  for (let i = 0; i < eligible.length; i++) {
    const e = eligible[i];
    const alloc = Math.max(0, allocs[i] || 0);
    const L = e.limitCapacity > 0 ? e.limitCapacity : e.limitNum;
    if (e.usedNum == null || e.remainingNum == null || !Number.isFinite(e.usedNum) || !Number.isFinite(e.remainingNum)) {
      byFeature[e.fk] = { usedCents: null, remainingCents: null };
      continue;
    }
    const u = Math.min(Math.max(0, e.usedNum), L);
    const r = Math.min(Math.max(0, e.remainingNum), L);
    const usedCents = Math.max(0, Math.round((alloc * u) / L));
    const remainingCents = Math.max(0, Math.round((alloc * r) / L));
    byFeature[e.fk] = { usedCents, remainingCents };
  }

  return { poolCents, byFeature };
}

const _fmtUsdCompact = (n: number): string =>
  n.toLocaleString(undefined, { style: 'currency', currency: 'USD', minimumFractionDigits: 2, maximumFractionDigits: 4 });

/** Used column text after the leading count (e.g. "28 calls" → "calls"). */
function _usedUnitSuffix(usedDisplay: string): string {
  const s = (usedDisplay || '').trim();
  if (!s || s === '—') return 'units';
  return s.replace(/^\d[\d,.]*\s*/u, '').trim() || 'units';
}

/**
 * Human-readable "multiply" line for usage log: used × implied $/unit ≈ amount used,
 * with fallbacks aligned to pkg sell ÷ limit and flat-pool wording.
 */
export function usageLogMultiplyExplanation(
  metrics: LimitUsedMetricsResult,
  line: BuilderLineSnap | undefined,
  pkgUnitRaw: string,
  usedCents: number | null,
  remainingCents: number | null,
  rate?: FeatureModuleRateSnap,
): string {
  const pkgU = (pkgUnitRaw || '').toLowerCase();
  const flatPkg = pkgU.includes('flat') || pkgU.includes('per_package');

  const cap = utilizationCapacity(metrics);
  if (cap <= 0 && metrics.limitNum <= 0) return '—';

  const u = metrics.usedNum;
  if (u == null) return '—';

  const usedUsd =
    usedCents != null && Number.isFinite(usedCents) ? Math.round(usedCents) / 100 : null;
  const sliceUsd =
    usedCents != null && remainingCents != null && Number.isFinite(usedCents) && Number.isFinite(remainingCents)
      ? Math.round(usedCents + remainingCents) / 100
      : null;

  if (metrics.isMinuteVoice && metrics.limitNum > 0) {
    const minutesUsed = u / 60;
    let ratePerMin: number | null = null;
    const meter = Number(rate?.individual_price_usd ?? 0);
    if (Number.isFinite(meter) && meter > 0) {
      ratePerMin = meter;
    } else if (u > 0 && usedUsd != null && usedUsd > 0) {
      ratePerMin = usedUsd / minutesUsed;
    } else if (sliceUsd != null && sliceUsd > 0) {
      ratePerMin = sliceUsd / metrics.limitNum;
    } else {
      const sp = line?.sell_price;
      if (sp != null && Number.isFinite(Number(sp)) && Number(sp) > 0) {
        ratePerMin = Number(sp) / metrics.limitNum;
      }
    }
    if (ratePerMin != null && ratePerMin > 0) {
      const tot =
        usedUsd != null && usedUsd >= 0
          ? _fmtUsdCompact(usedUsd)
          : _fmtUsdCompact(minutesUsed * ratePerMin);
      const qtyLabel = metrics.used && metrics.used !== '—' ? metrics.used : formatDurationSeconds(u);
      return `${qtyLabel} × ${_fmtUsdCompact(ratePerMin)}/min ≈ ${tot}`;
    }
  }

  let rateUsd: number | null = null;
  if (u > 0 && usedUsd != null && usedUsd > 0) {
    rateUsd = usedUsd / u;
  } else if (sliceUsd != null && sliceUsd > 0 && cap > 0) {
    rateUsd = sliceUsd / cap;
  } else {
    const sp = line?.sell_price;
    if (sp != null && Number.isFinite(Number(sp)) && Number(sp) > 0 && cap > 0) {
      rateUsd = Number(sp) / cap;
    }
  }

  const unitHint = _usedUnitSuffix(metrics.used);

  if (flatPkg && line?.sell_price != null && Number.isFinite(Number(line.sell_price)) && Number(line.sell_price) > 0) {
    const sp = Number(line.sell_price);
    if (u > 0 && cap > 0 && usedUsd != null) {
      const frac = Math.min(1, u / cap);
      return `Flat ${_fmtUsdCompact(sp)} × ${(frac * 100).toFixed(0)}% of limit used → ${_fmtUsdCompact(usedUsd)}`;
    }
    return `Flat ${_fmtUsdCompact(sp)} (0 used)`;
  }

  if (u === 0) {
    if (rateUsd != null && rateUsd > 0) {
      return `0 × ${_fmtUsdCompact(rateUsd)} / ${unitHint} (est. at full limit)`;
    }
    return '0 used (no est. rate)';
  }

  if (rateUsd != null && rateUsd > 0) {
    const tot =
      usedUsd != null && usedUsd >= 0 ? _fmtUsdCompact(usedUsd) : '—';
    return `${u.toLocaleString()} × ${_fmtUsdCompact(rateUsd)} ≈ ${tot}`;
  }

  return `${u.toLocaleString()} ${unitHint} (no $ est.)`;
}

/**
 * Per-feature balance envelope: prefer line pkg sell; else pool slice (used+remaining $ est.).
 */
export function usageLogRowTotalBalanceUsd(
  line: BuilderLineSnap | undefined,
  usedCents: number | null,
  remainingCents: number | null,
): number | null {
  const sp = line?.sell_price;
  if (sp != null && Number.isFinite(Number(sp)) && Number(sp) > 0) {
    return Number(sp);
  }
  if (usedCents != null && remainingCents != null && Number.isFinite(usedCents) && Number.isFinite(remainingCents)) {
    return Math.round(usedCents + remainingCents) / 100;
  }
  if (remainingCents != null && Number.isFinite(remainingCents)) {
    return Math.round(remainingCents) / 100;
  }
  return null;
}

/** Additive full-row snapshot from backend (usage_log_orders.feature_module_catalog_snapshot). */
export type FeatureModuleCatalogSnapshot = {
  snapshot_version?: number;
  features?: Record<string, Record<string, unknown>>;
};

/** Prefer full catalog snapshot for module unit / base / meter columns when present (matches backend thin_rates_from_catalog_snapshot). */
export function ratesFromModuleCatalogSnapshot(
  snap: FeatureModuleCatalogSnapshot | null | undefined,
): Record<string, FeatureModuleRateSnap> | null {
  const feats = snap?.features;
  if (!feats || typeof feats !== 'object') return null;
  const out: Record<string, FeatureModuleRateSnap> = {};
  for (const [k, row] of Object.entries(feats)) {
    if (!row || typeof row !== 'object') continue;
    const o = row as Record<string, unknown>;
    const key = String(k).trim();
    if (!key) continue;
    out[key] = {
      price_unit: String(o.price_unit ?? 'flat'),
      base_price_usd: Number(o.base_price_usd ?? 0),
      individual_price_usd: Number(o.individual_price_usd ?? 0),
    };
  }
  return Object.keys(out).length ? out : null;
}

/** Footer strip on usage-log feature spreadsheet (from frozen plan snapshot + optional invoice). */
export type UsageLogPurchaseSummaryStrip = {
  promoLabel: string | null;
  priceAfterPromoMonthly: number | null;
  billingPeriodMonths: number | null;
  couponLabel: string | null;
  periodTotalUsd: number | null;
  invoiceTotalUsd: number | null;
  currency: string;
};

function _numFromUnknown(v: unknown): number | null {
  if (v == null || v === '') return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

export function buildUsageLogPurchaseSummaryStrip(
  snap: Record<string, unknown> | null | undefined,
  pricing:
    | {
        list_price_monthly?: number | null;
        effective_price_monthly?: number | null;
        billing_period_months?: number | null;
        currency?: string | null;
      }
    | null
    | undefined,
  invoiceAmountUsd?: number | null,
  invoiceCurrency?: string | null,
): UsageLogPurchaseSummaryStrip {
  const s = snap && typeof snap === 'object' ? snap : {};
  const pr = pricing && typeof pricing === 'object' ? pricing : {};

  const listM = _numFromUnknown(pr.list_price_monthly ?? s.list_price_monthly);
  const effM = _numFromUnknown(pr.effective_price_monthly ?? s.price_monthly);

  const bpmRaw = pr.billing_period_months ?? s.billing_period_months;
  let billingPeriodMonths: number | null =
    typeof bpmRaw === 'number' && Number.isFinite(bpmRaw) ? Math.trunc(bpmRaw) : _numFromUnknown(bpmRaw);
  if (billingPeriodMonths != null && billingPeriodMonths < 1) billingPeriodMonths = null;

  const promoName = String(s.checkout_package_promotion_name ?? '').trim();
  const promoId = String(s.checkout_package_promotion_id ?? '').trim();
  const promoLabel = promoName || null;

  const couponId = String(s.checkout_coupon_id ?? '').trim();
  const couponCode = String(s.checkout_coupon_code ?? '').trim();
  const couponLabel = couponId ? (couponCode.trim() || couponId) : null;

  const hasPromoMeta = !!(promoName || promoId);
  const hasCoupon = !!couponId;
  const hasDiscount = listM != null && effM != null && effM < listM - 1e-6;
  const priceAfterPromoMonthly = hasPromoMeta || hasCoupon || hasDiscount ? effM ?? null : null;

  const periodTotalUsd =
    effM != null && billingPeriodMonths != null ? Math.round(effM * billingPeriodMonths * 100) / 100 : null;

  const inv =
    invoiceAmountUsd != null && invoiceAmountUsd !== undefined && Number.isFinite(Number(invoiceAmountUsd))
      ? Number(invoiceAmountUsd)
      : null;

  const cur = String(invoiceCurrency || pr.currency || 'USD')
    .trim()
    .toUpperCase() || 'USD';

  return {
    promoLabel,
    priceAfterPromoMonthly,
    billingPeriodMonths,
    couponLabel,
    periodTotalUsd,
    invoiceTotalUsd: inv,
    currency: cur,
  };
}

export function usageLogPurchaseSummaryHasVisibleField(p: UsageLogPurchaseSummaryStrip | null | undefined): boolean {
  if (!p) return false;
  return !!(
    (p.promoLabel && p.promoLabel.trim()) ||
    (p.priceAfterPromoMonthly != null && Number.isFinite(p.priceAfterPromoMonthly)) ||
    (p.billingPeriodMonths != null && p.billingPeriodMonths >= 1) ||
    (p.couponLabel && p.couponLabel.trim()) ||
    (p.invoiceTotalUsd != null && Number.isFinite(p.invoiceTotalUsd)) ||
    (p.periodTotalUsd != null && Number.isFinite(p.periodTotalUsd))
  );
}

/** One-line label for admin Feature module property (catalog metering). */
export function formatFeatureModuleRateShort(v: FeatureModuleRateSnap | undefined): string | null {
  if (!v || typeof v !== 'object') return null;
  const unit = String(v.price_unit || 'flat').toLowerCase().trim();
  const base = Number(v.base_price_usd ?? 0);
  const meter = Number(v.individual_price_usd ?? 0);
  if (unit === 'per_minute' || unit.includes('minute'))
    return `Catalog: $${meter.toFixed(4)}/min · base $${base.toFixed(2)}`;
  if (unit === 'per_call' || unit.includes('call'))
    return `Catalog: $${meter.toFixed(4)}/call · base $${base.toFixed(2)}`;
  if (unit === 'flat' || unit === 'per_package' || unit === '')
    return base > 0 || meter > 0 ? `Catalog: flat · base $${base.toFixed(2)}` : null;
  return `Catalog: ${unit} · base $${base.toFixed(2)} · meter $${meter.toFixed(4)}`;
}

/** Optional sell/list from merged package builder line for this feature. */
export function formatBuilderLinePrice(line: BuilderLineSnap | undefined): string | null {
  if (!line) return null;
  const parts: string[] = [];
  if (line.sell_price != null && !Number.isNaN(Number(line.sell_price)))
    parts.push(`Package sell $${Number(line.sell_price).toFixed(2)}`);
  if (line.line_price != null && !Number.isNaN(Number(line.line_price)))
    parts.push(`list $${Number(line.line_price).toFixed(2)}`);
  if (line.price_unit) parts.push(String(line.price_unit));
  return parts.length ? parts.join(' · ') : null;
}

/** Usage bar: visible track + gradient fill (same idea as dashboard gauges). */
export function FeatureLimitBar({ used, limit }: { used: number; limit: number }) {
  if (limit <= 0) return null;
  const over = used > limit;
  const pct = Math.min(100, (used / Math.max(limit, 1)) * 100);
  return (
    <div className="w-full mt-2 space-y-1">
      <div className="flex justify-between text-[10px] tabular-nums text-gray-500 dark:text-gray-400">
        <span>{pct.toFixed(0)}% of limit</span>
        <span className={over ? 'text-red-500 font-medium' : 'text-emerald-600 dark:text-emerald-400'}>
          {over ? 'Over limit' : 'Within limit'}
        </span>
      </div>
      <div className="h-2.5 w-full rounded-full bg-gray-200/90 dark:bg-gray-700/90 shadow-inner overflow-hidden ring-1 ring-inset ring-gray-300/40 dark:ring-gray-600/50">
        <div
          className={`h-full rounded-full transition-all duration-500 ease-out shadow-sm ${
            over
              ? 'bg-gradient-to-r from-red-500 to-orange-500'
              : 'bg-gradient-to-r from-emerald-400 via-emerald-500 to-teal-500'
          }`}
          style={{ width: `${Math.min(100, pct)}%` }}
        />
      </div>
    </div>
  );
}
