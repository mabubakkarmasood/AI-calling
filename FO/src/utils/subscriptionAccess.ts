import type { User } from '../types';

/** Full app access: paid plan or explicit full-platform (internal / allowlisted) user */
export function hasMainAppAccess(user: User | null | undefined): boolean {
  if (!user) return false;
  if (user.full_platform_access) return true;
  const plan = user.subscription_plan ?? 'free';
  return plan !== 'free';
}
