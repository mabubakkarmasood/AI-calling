import type { Tenant, User } from '../types';

/** Survives redirect to `/` so Layout's getMe() can apply the same merge as CheckoutSuccess. */
export const POST_CHECKOUT_PLAN_KEY = 'post_checkout_plan_slug';

/**
 * Stripe webhook may lag behind GET /auth/me. If the server still has subscription_plan "free"
 * but we know the hosted-checkout intent (URL param or sessionStorage), keep that plan on the user.
 */
export function mergeUserAfterHostedCheckout(me: User, planSlug: string | null | undefined): User {
  const server = (me.subscription_plan ?? 'free').toLowerCase();
  if (server && server !== 'free') {
    return me;
  }
  const intent = (planSlug ?? '').trim().toLowerCase();
  if (intent && intent !== 'free') {
    return { ...me, subscription_plan: (planSlug || '').trim() };
  }
  return me;
}

export function clearPendingCheckoutPlanSlug(): void {
  try {
    sessionStorage.removeItem(POST_CHECKOUT_PLAN_KEY);
  } catch {
    /* private mode */
  }
}

export function setPendingCheckoutPlanSlug(slug: string): void {
  try {
    if (slug.trim()) sessionStorage.setItem(POST_CHECKOUT_PLAN_KEY, slug.trim());
  } catch {
    /* ignore */
  }
}

/** Case-insensitive match for catalog plan slugs (e.g. `st` vs `ST`). */
export function planSlugsEqual(a: string | null | undefined, b: string | null | undefined): boolean {
  const x = (a ?? '').trim().toLowerCase();
  const y = (b ?? '').trim().toLowerCase();
  return x.length > 0 && x === y;
}

/**
 * Best-effort plan slug for UI: tenant row, then auth (may be merged ahead of webhook), then
 * pending checkout slug, then subscription snapshot — so Billing / Dashboard show "current" not "upgrade"
 * when the customer already paid but DB briefly still says `free`.
 */
export function resolveEffectiveSubscriptionPlanSlug(
  tenant: Tenant | null | undefined,
  authSubscriptionPlan?: string | null,
): string {
  const tenantRaw = (tenant?.subscription_plan ?? '').trim();
  if (tenantRaw && tenantRaw.toLowerCase() !== 'free') {
    return tenantRaw;
  }

  const authRaw = (authSubscriptionPlan ?? '').trim();
  if (authRaw && authRaw.toLowerCase() !== 'free') {
    return authRaw;
  }

  let pending: string | null = null;
  try {
    pending = typeof sessionStorage !== 'undefined' ? sessionStorage.getItem(POST_CHECKOUT_PLAN_KEY) : null;
  } catch {
    pending = null;
  }
  const merged = mergeUserAfterHostedCheckout({ subscription_plan: 'free' } as User, pending);
  const fromPending = (merged.subscription_plan ?? '').trim();
  if (fromPending && fromPending.toLowerCase() !== 'free') {
    return fromPending;
  }

  const snap = tenant?.subscription_plan_snapshot;
  if (snap && typeof snap === 'object') {
    const slug = String((snap as { plan_slug?: string }).plan_slug ?? '').trim();
    if (slug && slug.toLowerCase() !== 'free') {
      return slug;
    }
  }

  return tenantRaw || 'free';
}
