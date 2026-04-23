import { useEffect, useMemo, useState } from 'react';
import { adminApi } from '../services/api';

interface AdminPlan {
  slug: string;
  name: string;
}

function formatPlanSlug(slug: string) {
  return slug
    .replace(/[_-]+/g, ' ')
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function useAdminPlanNames() {
  const [plans, setPlans] = useState<AdminPlan[]>([]);

  useEffect(() => {
    adminApi.getPlans()
      .then(({ data }) => {
        const safe = Array.isArray(data) ? data : [];
        setPlans(safe.map((p: any) => ({ slug: p.slug, name: p.name })));
      })
      .catch(() => setPlans([]));
  }, []);

  const planNameMap = useMemo(() => {
    const m: Record<string, string> = {};
    for (const p of plans) m[p.slug] = p.name;
    return m;
  }, [plans]);

  const getPlanName = (slug?: string | null) => {
    const s = slug == null ? '' : String(slug).trim();
    if (!s) return '—';
    if (planNameMap[s]) return planNameMap[s];
    // Catalog no longer has a `free` row but DB still defaults tenants to slug `free` — don't label as a "Free" tier.
    if (s === 'free' && Object.keys(planNameMap).length > 0 && planNameMap.free == null) {
      return '—';
    }
    return formatPlanSlug(s);
  };

  return { plans, planNameMap, getPlanName };
}
