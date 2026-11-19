import { getCountries, getCountryCallingCode, type CountryCode } from 'libphonenumber-js';
import { getCountryDisplayName } from './countryOptions';

export type PhoneCountryOption = {
  iso: CountryCode;
  dialCode: string;
  label: string;
};

let _cache: PhoneCountryOption[] | null = null;

/** All countries with E.164 calling codes, sorted by name (no flag emoji — works on all OS/fonts). */
export function getPhoneCountryOptions(): PhoneCountryOption[] {
  if (_cache) return _cache;
  _cache = getCountries()
    .map((iso) => {
      const dialCode = getCountryCallingCode(iso);
      const name = getCountryDisplayName(iso) || iso;
      return {
        iso,
        dialCode,
        label: `${name} (+${dialCode})`,
      };
    })
    .sort((a, b) => a.label.localeCompare(b.label));
  return _cache;
}

export function dialCodeForCountry(iso: string | undefined): string {
  const code = (iso || 'US').trim().toUpperCase() as CountryCode;
  try {
    return getCountryCallingCode(code);
  } catch {
    return '1';
  }
}
