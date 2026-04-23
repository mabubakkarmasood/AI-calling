import isoCountries, { type LocaleData } from 'i18n-iso-countries';
import enLocale from 'i18n-iso-countries/langs/en.json';

let _registered = false;

/** ISO 3166-1 alpha-2 + English display name, sorted A→Z for dropdowns. */
export function getCountryOptions(): { code: string; name: string }[] {
  if (!_registered) {
    isoCountries.registerLocale(enLocale as LocaleData);
    _registered = true;
  }
  const names = isoCountries.getNames('en', { select: 'official' }) as Record<string, string>;
  return Object.entries(names)
    .map(([code, name]) => ({ code, name }))
    .sort((a, b) => a.name.localeCompare(b.name));
}

/** Resolve ISO 3166-1 alpha-2 to English official name (e.g. for read-only admin views). */
export function getCountryDisplayName(code: string | null | undefined): string {
  if (!code || typeof code !== 'string') return '';
  const c = code.trim().toUpperCase();
  if (c.length !== 2) return code.trim();
  if (!_registered) {
    isoCountries.registerLocale(enLocale as LocaleData);
    _registered = true;
  }
  return isoCountries.getName(c, 'en', { select: 'official' }) || c;
}
