const API_BASE = import.meta.env.VITE_API_URL || '/api';

export type PricingComparePlanColumn = {
  slug: string;
  name: string;
};

export type PricingCompareRow = {
  feature_key: string;
  category: string;
  label: string;
  description?: string | null;
  plans: Record<string, boolean>;
};

export type PricingComparePayload = {
  plans: PricingComparePlanColumn[];
  rows: PricingCompareRow[];
  categories: string[];
};

export async function fetchPricingCompare(): Promise<PricingComparePayload> {
  const res = await fetch(`${API_BASE}/public/pricing/compare`);
  if (!res.ok) {
    throw new Error('Could not load plan comparison');
  }
  const data = (await res.json()) as PricingComparePayload;
  return {
    plans: data.plans || [],
    rows: data.rows || [],
    categories: data.categories || [],
  };
}
