import type { User } from '../types';

/** Full app access: active paid plan only (not after cancellation revoke). */
export function hasMainAppAccess(user: User | null | undefined): boolean {
  if (!user) return false;
  if (user.full_platform_access) return true;
  if (user.subscription_access_revoked) return false;
  const plan = (user.subscription_plan ?? 'free').trim().toLowerCase();
  return plan !== '' && plan !== 'free';
}

/** Must pick a package (new signup or post-cancellation revoke). */
export function requiresPackageSelection(user: User | null | undefined): boolean {
  if (!user) return true;
  if (user.full_platform_access) return false;
  if (user.requires_plan_selection) return true;
  if (user.subscription_access_revoked) return true;
  const plan = (user.subscription_plan ?? 'free').trim().toLowerCase();
  return plan === '' || plan === 'free';
}
