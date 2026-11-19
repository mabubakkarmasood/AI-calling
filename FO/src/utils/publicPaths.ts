/** Paths where a 401 should not force a full-page redirect to /login (marketing + auth pages). */
const MARKETING_EXACT = new Set([
  '/',
  '/about',
  '/contact',
  '/demo',
  '/connect/integrations',
  '/login',
  '/register',
  '/forgot-password',
]);

const MARKETING_PREFIXES = ['/features/', '/embed/', '/demo/', '/v5/'];

export function isPublicMarketingPath(pathname: string): boolean {
  if (MARKETING_EXACT.has(pathname)) return true;
  return MARKETING_PREFIXES.some((prefix) => pathname.startsWith(prefix));
}
