/** Common color names → hex for website swatches when color_hex is not set. */
const COLOR_NAME_PRESETS: Record<string, string> = {
  red: '#DC2626',
  navy: '#1E3A5F',
  blue: '#2563EB',
  black: '#171717',
  white: '#F5F5F5',
  green: '#16A34A',
  beige: '#D4B896',
  nude: '#E3BC9A',
  pink: '#EC4899',
  grey: '#6B7280',
  gray: '#6B7280',
  brown: '#92400E',
  yellow: '#EAB308',
  orange: '#EA580C',
  purple: '#9333EA',
  gold: '#CA8A04',
  silver: '#9CA3AF',
  maroon: '#7F1D1D',
  teal: '#0D9488',
  ivory: '#FFFFF0',
};

export function resolveProductColorHex(
  color?: string | null,
  colorHex?: string | null,
): string | null {
  const hex = (colorHex || '').trim();
  if (/^#[0-9A-Fa-f]{6}$/.test(hex)) return hex.toUpperCase();
  const name = (color || '').trim().toLowerCase();
  if (!name) return null;
  if (COLOR_NAME_PRESETS[name]) return COLOR_NAME_PRESETS[name];
  for (const [key, value] of Object.entries(COLOR_NAME_PRESETS)) {
    if (name.includes(key) || key.includes(name)) return value;
  }
  return null;
}

export function formatVariantSizeText(
  size?: string | null,
  cupSize?: string | null,
): string | null {
  const parts = [size?.trim(), cupSize?.trim()].filter(Boolean) as string[];
  return parts.length ? parts.join(' · ') : null;
}
