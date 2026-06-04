import { billingApi } from '../services/api';

/** Shape of each entry in GET /billing/plans `plans` map. */
export type BillingPlanSummary = {
  features?: string[];
  name?: string;
  price_monthly?: number;
  billing_period_months?: number;
  [key: string]: unknown;
};

export type PlansPayload = { plans?: Record<string, BillingPlanSummary> };

let cached: { data: PlansPayload; at: number } | null = null;
let inflight: Promise<{ data: PlansPayload }> | null = null;
/** Brief negative cache after 429 to avoid retry storms */
let rateLimitedUntil = 0;

const TTL_MS = 120_000;
const RATE_LIMIT_BACKOFF_MS = 15_000;

/** Shared cache for GET /billing/plans — avoids 429 storms when many components mount. */
export function fetchBillingPlansCached(force = false) {
  const now = Date.now();
  if (!force && now < rateLimitedUntil) {
    if (cached) return Promise.resolve({ data: cached.data });
    return Promise.reject(
      Object.assign(new Error('Plans rate limited'), { response: { status: 429 } }),
    );
  }
  if (!force && cached && now - cached.at < TTL_MS) {
    return Promise.resolve({ data: cached.data });
  }
  if (!force && inflight) return inflight;
  inflight = billingApi
    .getPlans()
    .then((res) => {
      const data = (res.data || { plans: {} }) as PlansPayload;
      cached = { data, at: Date.now() };
      rateLimitedUntil = 0;
      return { data };
    })
    .catch((err) => {
      const status = (err as { response?: { status?: number } })?.response?.status;
      if (status === 429) {
        rateLimitedUntil = Date.now() + RATE_LIMIT_BACKOFF_MS;
      }
      throw err;
    })
    .finally(() => {
      inflight = null;
    });
  return inflight;
}

export function clearBillingPlansCache() {
  cached = null;
  inflight = null;
  rateLimitedUntil = 0;
}

/** Resolve plan slug from catalog (exact, then case-insensitive). */
export function findPlanSlugInCatalog(
  plans: Record<string, BillingPlanSummary>,
  slug: string,
): string | null {
  if (!slug) return null;
  if (plans[slug]) return slug;
  const lower = slug.toLowerCase();
  const key = Object.keys(plans).find((k) => k.toLowerCase() === lower);
  return key ?? null;
}
