import { FEATURES_CATALOG, FEATURE_LIMIT_UNITS } from './AdminPackages';

export interface BuilderLineSnap {
  feature_key: string;
  label?: string;
  line_price?: number;
  sell_price?: number;
  price_unit?: string;
  data_limit?: number | null;
}

export interface CurrentUsageRow {
  month: string;
  calls_used: number;
  calls_limit: number;
  calls_remaining: number;
  documents_used: number;
  documents_limit: number;
  documents_remaining: number;
  tokens_used: number;
}

export function catalogLabel(key: string): string {
  return FEATURES_CATALOG.find((f) => f.key === key)?.label || key;
}

export function usedForLimitUnit(unit: string, cu: CurrentUsageRow): number | null {
  const u = unit.toLowerCase();
  if (u === 'calls' || u === 'call') return cu.calls_used;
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
): { limit: string; used: string; remaining: string; limitNum: number; usedNum: number | null; remainingNum: number | null } {
  const fl = featureLimits[featureKey];
  const line = purchasedLines.find((li) => li.feature_key === featureKey);
  const defaultUnit = FEATURE_LIMIT_UNITS[featureKey] || '';

  let limit = '—';
  let limitNum = 0;
  if (fl && fl.value > 0) {
    limit = `${fl.value.toLocaleString()} ${fl.unit}`;
    limitNum = fl.value;
  } else if (line?.data_limit != null && line.data_limit > 0) {
    limit = defaultUnit ? `${line.data_limit.toLocaleString()} ${defaultUnit}` : String(line.data_limit);
    limitNum = line.data_limit;
  }

  if (limitNum <= 0 && planCap && planCap.max_calls_per_month > 0) {
    if (featureKey === 'outbound_calling' || featureKey === 'inbound_calling') {
      limitNum = planCap.max_calls_per_month;
      limit = `${limitNum.toLocaleString()} calls`;
    }
  }

  const unitForUsage = (fl?.unit || defaultUnit || (limitNum > 0 && (featureKey === 'outbound_calling' || featureKey === 'inbound_calling') ? 'calls' : '') || '').trim();
  const n = usedForLimitUnit(unitForUsage, cu);
  const used =
    n != null
      ? `${n.toLocaleString()}${unitForUsage ? ` ${unitForUsage}` : ''}`
      : '—';

  let remaining = '—';
  let remainingNum: number | null = null;
  if (limitNum > 0 && n != null) {
    remainingNum = Math.max(limitNum - n, 0);
    remaining = `${remainingNum.toLocaleString()}${unitForUsage ? ` ${unitForUsage}` : ''}`;
  }

  return { limit, used, remaining, limitNum, usedNum: n, remainingNum };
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
