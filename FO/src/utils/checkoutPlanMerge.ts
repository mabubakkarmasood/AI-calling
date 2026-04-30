import type { Tenant, User } from '../types';

/**
 * SECURITY NOTE
 * -----------------------------------------------------------------------------
 * This module used to merge the ``?plan=…`` query string from /checkout/success
 * into the cached User so that the React app could enter the dashboard *before*
 * the Stripe webhook confirmed the payment. That allowed a bypass: anyone could
 * paste an old Stripe ``session_id`` (or none at all) and gain access without
 * paying.
 *
 * The fix is to never trust the URL or sessionStorage for plan information.
 * /checkout/success now calls ``POST /billing/verify-checkout-session`` which
 * authoritatively asks Stripe whether the session is paid and belongs to the
 * caller. Only the server's response (and the regular ``/auth/me`` payload)
 * are allowed to upgrade the cached user.
 *
 * The helpers below remain only as no-ops so existing imports keep compiling.
 */

export const POST_CHECKOUT_PLAN_KEY = 'post_checkout_plan_slug';

/** No-op: always returns the server-provided user as-is. */
export function mergeUserAfterHostedCheckout(me: User, _planSlug: string | null | undefined): User {
  return me;
}

export function clearPendingCheckoutPlanSlug(): void {
  try {
    sessionStorage.removeItem(POST_CHECKOUT_PLAN_KEY);
  } catch {
    /* private mode */
  }
}

/** No-op: never persist a slug to sessionStorage; verify-checkout-session is the source of truth. */
export function setPendingCheckoutPlanSlug(_slug: string): void {
  /* intentionally no-op; see SECURITY NOTE above */
}

/** Case-insensitive match for catalog plan slugs (e.g. `st` vs `ST`). */
export function planSlugsEqual(a: string | null | undefined, b: string | null | undefined): boolean {
  const x = (a ?? '').trim().toLowerCase();
  const y = (b ?? '').trim().toLowerCase();
  return x.length > 0 && x === y;
}

/**
 * Display-only resolver: tenant row first, then auth's subscription_plan, then snapshot.
 * Never falls back to URL params or sessionStorage to avoid the historical bypass.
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

  const snap = tenant?.subscription_plan_snapshot;
  if (snap && typeof snap === 'object') {
    const slug = String((snap as { plan_slug?: string }).plan_slug ?? '').trim();
    if (slug && slug.toLowerCase() !== 'free') {
      return slug;
    }
  }

  return tenantRaw || 'free';
}
