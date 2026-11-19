const API_BASE = import.meta.env.VITE_API_URL || '/api';

export type WebsitePricingPackage = {
  id: string;
  slug: string;
  name: string;
  description: string;
  monthly_amount: number;
  yearly_amount: number;
  is_custom_price: boolean;
  featured: boolean;
  features: string[];
  cta: string;
  href: string;
};

export function formatWebsitePrice(amount: number, isCustom?: boolean): string {
  if (isCustom || amount <= 0) return 'Custom';
  const rounded = Math.round(amount);
  return `$${rounded.toLocaleString()}`;
}

export class WebsitePricingFetchError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = 'WebsitePricingFetchError';
    this.status = status;
  }
}

export async function fetchWebsitePricingPackages(): Promise<WebsitePricingPackage[]> {
  const res = await fetch(`${API_BASE}/public/pricing/packages`);
  if (!res.ok) {
    throw new WebsitePricingFetchError('Could not load website packages', res.status);
  }
  const data = (await res.json()) as { packages?: WebsitePricingPackage[] };
  return data.packages || [];
}
