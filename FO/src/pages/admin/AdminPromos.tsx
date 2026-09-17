import { useEffect, useState, useMemo } from 'react';
import { Link } from 'react-router-dom';
import { Plus, Trash2, Search, Filter, Tag, Pencil, X, Check } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';
import { FEATURES_CATALOG, parseOfferedPeriodsFromApi, FALLBACK_OFFERABLE_BILLING_KEYS } from './AdminPackages';

interface Promo {
  id: string;
  /** Admin display name; customers still enter `code` at checkout. */
  name?: string | null;
  code: string;
  discount_type: string;
  discount_value: number;
  usage_limit: number | null;
  used_count: number;
  valid_from: string | null;
  valid_until: string | null;
  is_active: boolean;
  apply_all_packages?: boolean;
  plan_id?: string | null;
  restricted_plan_name?: string | null;
  apply_all_billing_periods?: boolean;
  allowed_billing_period_months?: number[];
}

function isoToDatetimeLocal(iso: string | null): string {
  if (!iso) return '';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** datetime-local is browser-local; send UTC ISO to the API so validity windows match server time. */
function localDatetimeInputToUtcIso(local: string): string | undefined {
  const s = local.trim();
  if (!s) return undefined;
  const d = new Date(s);
  if (Number.isNaN(d.getTime())) return undefined;
  return d.toISOString();
}

interface PackagePromo {
  id: string;
  name: string;
  description: string | null;
  plan_id: string;
  plan_slug: string | null;
  plan_name: string | null;
  starts_at: string | null;
  ends_at: string | null;
  is_active: boolean;
  status: 'inactive' | 'upcoming' | 'active' | 'expired';
  discount_mode?: string | null;
  discount_amount_monthly?: number | null;
  discount_percent_monthly: number | null;
  discount_percent_annually: number | null;
  promo_price_monthly: number | null;
  promo_price_annually: number | null;
  max_redemptions: number | null;
  used_count: number;
  redemptions_used: number;
  redemptions_remaining: number | null;
  computed_sale_monthly?: number | null;
  computed_sale_annually?: number | null;
  plan_list_price_monthly?: number | null;
  plan_list_price_annually?: number | null;
  /** List $/mo per billing length (1,3,9,12) from package */
  plan_period_prices?: Record<string, number> | null;
  /** Promo $/mo per billing length after discount */
  promo_period_prices?: Record<string, number> | null;
  /** Keys "1","3","9","12" → percent or amount off per billing length */
  period_discounts?: Record<string, { mode: string; value: number }> | null;
}

interface PlanOption {
  id: string;
  slug: string;
  name: string;
  price_monthly: number;
  billing_period_months?: number;
  /** Resolved per-period list monthly prices (keys "1","3","9","12") */
  period_prices?: Record<string, number>;
  features: string[];
  billing_period_pricing?: Record<string, unknown> | null;
}

const PROMO_PERIOD_LABEL: Record<string, string> = {
  '1': '1 month',
  '3': '3 months',
  '9': '9 months',
  '12': '12 months',
};

function promoCatalogKeys(offerable: string[]): string[] {
  const base = offerable.length ? offerable : [...FALLBACK_OFFERABLE_BILLING_KEYS];
  return Array.from(new Set(base.map(String))).sort((a, b) => Number(a) - Number(b));
}

function periodLabel(k: string) {
  return PROMO_PERIOD_LABEL[k] || `${k} months`;
}

function previewPromoSalePerMonth(listMonthly: number, valueMode: 'percent' | 'amount', raw: number): number {
  const v = Number.isFinite(raw) ? raw : 0;
  if (valueMode === 'percent') {
    const pct = Math.min(100, Math.max(0, v));
    return listMonthly * (1 - pct / 100);
  }
  return Math.max(0, listMonthly - Math.max(0, v));
}

function emptyPeriodRules(keys: string[]): Record<string, { mode: 'percent' | 'amount'; value: string }> {
  const out: Record<string, { mode: 'percent' | 'amount'; value: string }> = {};
  keys.forEach((k) => {
    out[k] = { mode: 'percent', value: '' };
  });
  return out;
}

function offeredKeysForPromoRow(r: PackagePromo, planList: PlanOption[], bpOfferable: string[]): string[] {
  const pl = planList.find((x) => x.id === r.plan_id);
  if (!pl?.billing_period_pricing) return promoCatalogKeys(bpOfferable);
  const fromPkg = parseOfferedPeriodsFromApi(pl.billing_period_pricing as Record<string, unknown>, bpOfferable);
  return Array.from(new Set(fromPkg.map(String))).sort((a, b) => Number(a) - Number(b));
}

function formatRange(starts: string | null, ends: string | null) {
  if (!starts || !ends) return '';
  try {
    const a = new Date(starts);
    const b = new Date(ends);
    const opts: Intl.DateTimeFormatOptions = { dateStyle: 'short', timeStyle: 'short' };
    return `${a.toLocaleString(undefined, opts)} – ${b.toLocaleString(undefined, opts)}`;
  } catch {
    return '';
  }
}

function featureLabelsForPlan(featureKeys: string[]) {
  const catalog = new Set(FEATURES_CATALOG.map((f) => f.key));
  return featureKeys
    .filter((k) => catalog.has(k))
    .map((k) => FEATURES_CATALOG.find((f) => f.key === k)?.label || k);
}

function couponScopeSummary(p: Promo): string {
  const pkg = p.apply_all_packages !== false
    ? 'All packages'
    : (p.restricted_plan_name || 'Selected package');
  const bp = p.apply_all_billing_periods !== false
    ? 'all billing lengths'
    : (p.allowed_billing_period_months?.length
      ? `${p.allowed_billing_period_months.join(', ')} mo`
      : '—');
  return `${pkg} · ${bp}`;
}

/** Checkout coupon codes (entered on order summary). Separate from package promos on plan cards. */
function emptyCouponForm() {
  return {
    name: '',
    code: '',
    discount_type: 'percent',
    discount_value: 10,
    usage_limit: '' as string | number,
    valid_from: '',
    valid_until: '',
    apply_all_packages: true,
    plan_id: '',
    apply_all_billing_periods: true,
    allowed_billing_period_months: [] as number[],
  };
}

interface CouponPlanOption {
  id: string;
  slug: string;
  name: string;
  billing_period_pricing?: Record<string, unknown> | null;
}

export function CouponCodesTab() {
  const [promos, setPromos] = useState<Promo[]>([]);
  const [couponPlans, setCouponPlans] = useState<CouponPlanOption[]>([]);
  const [couponBpKeys, setCouponBpKeys] = useState<string[]>([...FALLBACK_OFFERABLE_BILLING_KEYS]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive' | 'expired'>('all');
  const [typeFilter, setTypeFilter] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState(emptyCouponForm);

  const couponSelectedPlan = useMemo(
    () => couponPlans.find((x) => x.id === form.plan_id),
    [couponPlans, form.plan_id],
  );
  const couponOfferedPeriodKeys = useMemo(() => {
    if (form.apply_all_packages) {
      return promoCatalogKeys(couponBpKeys);
    }
    if (!couponSelectedPlan?.billing_period_pricing) return promoCatalogKeys(couponBpKeys);
    const fromPkg = parseOfferedPeriodsFromApi(
      couponSelectedPlan.billing_period_pricing as Record<string, unknown>,
      couponBpKeys,
    );
    return Array.from(new Set(fromPkg.map(String))).sort((a, b) => Number(a) - Number(b));
  }, [form.apply_all_packages, couponSelectedPlan, couponBpKeys]);

  const load = () => {
    setLoading(true);
    Promise.all([adminApi.getPromos(), adminApi.getPlans(), adminApi.getBillingPeriods()])
      .then(([pr, pl, bp]) => {
        setPromos(pr.data || []);
        const bprows = Array.isArray(bp.data?.periods) ? bp.data.periods : [];
        const keys = bprows
          .filter((r: { is_active?: boolean }) => r.is_active !== false)
          .map((r: { months: number }) => String(r.months))
          .sort((a: string, b: string) => Number(a) - Number(b));
        if (keys.length) setCouponBpKeys(keys);
        setCouponPlans(
          (pl.data || []).map(
            (p: {
              id: string;
              slug: string;
              name: string;
              billing_period_pricing?: Record<string, unknown> | null;
            }) => ({
              id: p.id,
              slug: p.slug,
              name: p.name,
              billing_period_pricing: p.billing_period_pricing && typeof p.billing_period_pricing === 'object'
                ? p.billing_period_pricing
                : null,
            }),
          ),
        );
      })
      .catch(() => toast.error('Failed to load promos'))
      .finally(() => setLoading(false));
  };
  useEffect(() => { load(); }, []);

  const now = new Date();
  const filtered = promos.filter((p) => {
    if (search) {
      const q = search.toLowerCase();
      const inCode = p.code.toLowerCase().includes(q);
      const inName = (p.name || '').toLowerCase().includes(q);
      if (!inCode && !inName) return false;
    }
    if (typeFilter && p.discount_type !== typeFilter) return false;
    if (statusFilter === 'active' && !p.is_active) return false;
    if (statusFilter === 'inactive' && p.is_active) return false;
    if (statusFilter === 'expired') {
      const isExpired = p.valid_until && new Date(p.valid_until) < now;
      const isUsedUp = p.usage_limit && p.used_count >= p.usage_limit;
      if (!isExpired && !isUsedUp) return false;
    }
    return true;
  });

  const resetCouponForm = () => {
    setShowForm(false);
    setEditingId(null);
    setForm(emptyCouponForm());
  };

  const startEdit = (p: Promo) => {
    setEditingId(p.id);
    setShowForm(true);
    const ap = p.apply_all_packages !== false;
    const abp = p.apply_all_billing_periods !== false;
    const months = Array.isArray(p.allowed_billing_period_months) ? p.allowed_billing_period_months.map(Number) : [];
    setForm({
      name: p.name || '',
      code: p.code,
      discount_type: p.discount_type,
      discount_value: p.discount_value,
      usage_limit: p.usage_limit ?? '',
      valid_from: isoToDatetimeLocal(p.valid_from),
      valid_until: isoToDatetimeLocal(p.valid_until),
      apply_all_packages: ap,
      plan_id: p.plan_id || '',
      apply_all_billing_periods: abp,
      allowed_billing_period_months: months,
    });
  };

  const toggleCouponPeriodMonth = (k: string) => {
    const m = Number(k);
    if (!Number.isFinite(m)) return;
    setForm((prev) => {
      const set = new Set(prev.allowed_billing_period_months);
      if (set.has(m)) set.delete(m);
      else set.add(m);
      return { ...prev, allowed_billing_period_months: Array.from(set).sort((a, b) => a - b) };
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const code = form.code.trim();
    if (!code) {
      toast.error('Coupon code is required');
      return;
    }
    if (!form.apply_all_packages && !form.plan_id) {
      toast.error('Select a package, or turn on “All packages”.');
      return;
    }
    if (!form.apply_all_billing_periods && form.allowed_billing_period_months.length === 0) {
      toast.error('Select at least one billing length, or turn on “All billing periods”.');
      return;
    }
    const payload = {
      name: form.name.trim() || undefined,
      code: code.toUpperCase(),
      discount_type: form.discount_type,
      discount_value: form.discount_value,
      usage_limit: form.usage_limit ? +form.usage_limit : undefined,
      valid_from: localDatetimeInputToUtcIso(form.valid_from),
      valid_until: localDatetimeInputToUtcIso(form.valid_until),
      apply_all_packages: form.apply_all_packages,
      plan_id: form.apply_all_packages ? null : (form.plan_id || null),
      apply_all_billing_periods: form.apply_all_billing_periods,
      allowed_billing_period_months: form.apply_all_billing_periods ? null : form.allowed_billing_period_months,
    };
    try {
      if (editingId) {
        await adminApi.updatePromo(editingId, payload);
        toast.success('Coupon updated');
      } else {
        await adminApi.createPromo(payload);
        toast.success('Coupon code created');
      }
      resetCouponForm();
      load();
    } catch (err: unknown) {
      const d = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Failed');
    }
  };

  const handleToggleActive = async (p: Promo) => {
    try { await adminApi.updatePromo(p.id, { is_active: !p.is_active }); toast.success(p.is_active ? 'Deactivated' : 'Activated'); load(); } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed'); }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this coupon code?')) return;
    try { await adminApi.deletePromo(id); toast.success('Deleted'); load(); } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed'); }
  };

  if (loading) return <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <p className="text-sm text-gray-500 dark:text-gray-400">
          Coupon codes customers enter on the checkout order summary. Package card promos are managed under{' '}
          <Link to="/admin/promos" className="text-amber-700 dark:text-amber-400 font-medium hover:underline">
            Promotions
          </Link>
          .
        </p>
        <button
          type="button"
          onClick={() => {
            setEditingId(null);
            setForm(emptyCouponForm());
            setShowForm(true);
          }}
          className="btn-primary flex items-center gap-2"
        >
          <Plus className="w-4 h-4" /> New coupon code
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search codes..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 focus:border-amber-500 outline-none" />
        </div>
        <div className="flex items-center gap-1.5">
          <Filter className="w-4 h-4 text-gray-400" />
          <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)}
            className="px-3 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm outline-none">
            <option value="">All Types</option>
            <option value="percent">Percent</option>
            <option value="fixed">Fixed ($)</option>
          </select>
        </div>
        <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-0.5">
          {(['all', 'active', 'inactive', 'expired'] as const).map((s) => (
            <button key={s} onClick={() => setStatusFilter(s)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${statusFilter === s ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}>
              {s.charAt(0).toUpperCase() + s.slice(1)}
            </button>
          ))}
        </div>
      </div>

      {showForm && (
        <form onSubmit={handleSubmit} className="p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 space-y-4">
          <h2 className="font-semibold mb-2">{editingId ? 'Edit coupon code' : 'Create coupon code'}</h2>
          <p className="text-xs text-gray-500 dark:text-gray-400 -mt-1 mb-2">
            <strong>Name</strong> is for your reference in the admin list. <strong>Code</strong> is what customers type at checkout (stored uppercase).
          </p>
          <div className="space-y-4">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Name</label>
                <input
                  type="text"
                  placeholder="e.g. Spring launch discount"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="input-field w-full"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Coupon code</label>
                <input
                  type="text"
                  placeholder="e.g. SAVE20"
                  value={form.code}
                  onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })}
                  className="input-field w-full font-mono"
                  required
                />
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Type</label>
                <select
                  value={form.discount_type}
                  onChange={(e) => setForm({ ...form, discount_type: e.target.value })}
                  className="input-field w-full"
                >
              <option value="percent">Percent</option>
              <option value="fixed">Fixed ($)</option>
            </select>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Value</label>
                <input
                  type="number"
                  placeholder="10"
                  value={form.discount_value || ''}
                  onChange={(e) => setForm({ ...form, discount_value: +e.target.value })}
                  className="input-field w-full"
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Usage limit (optional)</label>
                <input
                  type="number"
                  placeholder="Unlimited if empty"
                  value={form.usage_limit || ''}
                  onChange={(e) => setForm({ ...form, usage_limit: e.target.value })}
                  className="input-field w-full"
                />
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Valid from</label>
                <input
                  type="datetime-local"
                  value={form.valid_from}
                  onChange={(e) => setForm({ ...form, valid_from: e.target.value })}
                  className="input-field w-full"
                />
                <p className="text-[10px] text-gray-400 mt-1">Your local time, stored as UTC. Leave empty for immediate start.</p>
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Valid until</label>
                <input
                  type="datetime-local"
                  value={form.valid_until}
                  onChange={(e) => setForm({ ...form, valid_until: e.target.value })}
                  className="input-field w-full"
                />
                <p className="text-[10px] text-gray-400 mt-1">Leave empty for no end date.</p>
              </div>
            </div>
          </div>

          <div className="rounded-xl border border-gray-200 dark:border-gray-700 p-4 space-y-4 bg-slate-50/60 dark:bg-gray-900/25">
            <p className="text-sm font-semibold text-gray-800 dark:text-gray-100">Scope — packages &amp; billing</p>
            <p className="text-xs text-gray-500 dark:text-gray-400 -mt-2">
              By default the coupon works everywhere. Turn off an option below to limit which checkout combinations accept this code.
            </p>

            <label className="flex items-start gap-3 cursor-pointer">
              <input
                type="checkbox"
                className="mt-1 rounded border-gray-300"
                checked={form.apply_all_packages}
                onChange={(e) => {
                  const v = e.target.checked;
                  setForm((prev) => ({
                    ...prev,
                    apply_all_packages: v,
                    plan_id: v ? '' : prev.plan_id,
                  }));
                }}
              />
              <span>
                <span className="text-sm font-medium text-gray-900 dark:text-white">All packages</span>
                <span className="block text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                  When checked, the code applies on any package. Uncheck to choose one package only.
                </span>
              </span>
            </label>
            {!form.apply_all_packages && (
              <div className="pl-7 sm:pl-8">
                <label className="block text-xs font-medium text-gray-500 mb-1">Package (required)</label>
                <select
                  value={form.plan_id}
                  onChange={(e) => setForm({ ...form, plan_id: e.target.value })}
                  className="input-field w-full max-w-lg"
                  required={!form.apply_all_packages}
                >
                  <option value="">Select package…</option>
                  {couponPlans.map((pl) => (
                    <option key={pl.id} value={pl.id}>{pl.name}</option>
                  ))}
                </select>
              </div>
            )}

            <label className="flex items-start gap-3 cursor-pointer">
              <input
                type="checkbox"
                className="mt-1 rounded border-gray-300"
                checked={form.apply_all_billing_periods}
                onChange={(e) => {
                  const v = e.target.checked;
                  setForm((prev) => ({
                    ...prev,
                    apply_all_billing_periods: v,
                    allowed_billing_period_months: v ? [] : prev.allowed_billing_period_months,
                  }));
                }}
              />
              <span>
                <span className="text-sm font-medium text-gray-900 dark:text-white">All billing periods</span>
                <span className="block text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                  When checked, any renewal length the customer can pick is allowed. Uncheck to allow only specific month lengths.
                </span>
              </span>
            </label>
            {!form.apply_all_billing_periods && (
              <div className="pl-7 sm:pl-8">
                <p className="text-xs font-medium text-gray-500 mb-2">Allowed billing lengths (months)</p>
                <div className="flex flex-wrap gap-2">
                  {couponOfferedPeriodKeys.map((k) => (
                    <label
                      key={k}
                      className="inline-flex items-center gap-2 rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800/80 px-3 py-2 text-sm cursor-pointer hover:border-amber-300 dark:hover:border-amber-600"
                    >
                      <input
                        type="checkbox"
                        className="rounded border-gray-300"
                        checked={form.allowed_billing_period_months.includes(Number(k))}
                        onChange={() => toggleCouponPeriodMonth(k)}
                      />
                      {periodLabel(k)}
                    </label>
                  ))}
                </div>
              </div>
            )}
          </div>

          <div className="flex gap-2">
            <button type="submit" className="btn-primary">
              {editingId ? 'Save changes' : 'Create'}
            </button>
            <button type="button" onClick={resetCouponForm} className="btn-secondary">
              Cancel
            </button>
          </div>
        </form>
      )}

      <div className="grid gap-4">
        {filtered.map((p) => {
          const isExpired = p.valid_until && new Date(p.valid_until) < now;
          const isUsedUp = p.usage_limit ? p.used_count >= p.usage_limit : false;
          return (
            <div key={p.id} className="p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 flex items-center justify-between gap-4">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-lg text-gray-900 dark:text-white truncate">
                    {(p.name || '').trim() || p.code}
                  </span>
                  {(p.name || '').trim() ? (
                    <span className="font-mono text-sm font-bold text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-950/40 px-2 py-0.5 rounded">
                      {p.code}
                    </span>
                  ) : null}
                  {!p.is_active && <span className="text-xs bg-gray-200 dark:bg-gray-600 px-2 py-0.5 rounded">Inactive</span>}
                  {isExpired && <span className="text-xs bg-red-100 dark:bg-red-900/30 text-red-600 px-2 py-0.5 rounded">Expired</span>}
                  {isUsedUp && <span className="text-xs bg-amber-100 dark:bg-amber-900/30 text-amber-600 px-2 py-0.5 rounded">Used up</span>}
                  <span className={`text-xs px-2 py-0.5 rounded-full ${p.discount_type === 'percent' ? 'bg-blue-100 dark:bg-blue-900/30 text-blue-600' : 'bg-green-100 dark:bg-green-900/30 text-green-600'}`}>
                    {p.discount_type}
                  </span>
                </div>
                <p className="text-sm text-gray-500 mt-1">
                  {p.discount_type === 'percent' ? `${p.discount_value}% off` : `$${p.discount_value} off`} · Used {p.used_count}
                  {p.usage_limit ? `/${p.usage_limit}` : ''} times
                </p>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-1.5">{couponScopeSummary(p)}</p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => startEdit(p)}
                  className="p-2 rounded-lg hover:bg-amber-50 dark:hover:bg-amber-950/30 text-amber-700 dark:text-amber-400"
                  title="Edit"
                >
                  <Pencil className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => handleToggleActive(p)}
                  disabled={isUsedUp && p.is_active}
                  title={isUsedUp && p.is_active ? 'Usage limit reached — automatically deactivated' : undefined}
                  className={`px-3 py-1 rounded-lg text-sm ${
                    !p.is_active
                      ? 'bg-gray-100 text-gray-500 dark:bg-gray-700'
                      : isUsedUp
                      ? 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 cursor-not-allowed opacity-70'
                      : 'bg-green-100 text-green-700 dark:bg-green-900/30'
                  }`}
                >
                  {!p.is_active ? 'Activate' : isUsedUp ? 'Used Up' : 'Deactivate'}
                </button>
                <button
                  type="button"
                  onClick={() => handleDelete(p.id)}
                  className="p-2 rounded-lg hover:bg-red-100 text-red-600 dark:hover:bg-red-900/30"
                  title="Delete"
                >
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            </div>
          );
        })}
        {filtered.length === 0 && <div className="text-center py-8 text-gray-400">No coupon codes match your filters</div>}
      </div>
    </div>
  );
}

function PackagePromotionsTab() {
  const [rows, setRows] = useState<PackagePromo[]>([]);
  const [plans, setPlans] = useState<PlanOption[]>([]);
  const [bpOfferable, setBpOfferable] = useState<string[]>([...FALLBACK_OFFERABLE_BILLING_KEYS]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<PackagePromo | null>(null);
  const [form, setForm] = useState({
    name: '',
    description: '',
    plan_id: '',
    starts_at: '',
    ends_at: '',
    max_redemptions: '' as string,
  });
  const [periodRules, setPeriodRules] = useState(() =>
    emptyPeriodRules(promoCatalogKeys([...FALLBACK_OFFERABLE_BILLING_KEYS])),
  );

  const selectedPlan = useMemo(
    () => plans.find((x) => x.id === form.plan_id),
    [plans, form.plan_id],
  );
  const offeredPeriodKeys = useMemo(() => {
    if (!selectedPlan) return promoCatalogKeys(bpOfferable);
    if (!selectedPlan.billing_period_pricing) return promoCatalogKeys(bpOfferable);
    const fromPkg = parseOfferedPeriodsFromApi(
      selectedPlan.billing_period_pricing as Record<string, unknown>,
      bpOfferable,
    );
    return Array.from(new Set(fromPkg.map(String))).sort((a, b) => Number(a) - Number(b));
  }, [selectedPlan, bpOfferable]);

  useEffect(() => {
    setPeriodRules((prev) => {
      const next = { ...prev };
      let changed = false;
      offeredPeriodKeys.forEach((k) => {
        if (!next[k]) {
          next[k] = { mode: 'percent', value: '' };
          changed = true;
        }
      });
      return changed ? next : prev;
    });
  }, [offeredPeriodKeys]);

  const planFeatureLabels = useMemo(
    () => featureLabelsForPlan(selectedPlan?.features || []),
    [selectedPlan],
  );

  const load = () => {
    setLoading(true);
    Promise.all([adminApi.getPackagePromotions(), adminApi.getPlans(), adminApi.getBillingPeriods()])
      .then(([pr, pl, bp]) => {
        setRows(pr.data || []);
        const bprows = Array.isArray(bp.data?.periods) ? bp.data.periods : [];
        const keys = bprows
          .filter((r: { is_active?: boolean }) => r.is_active !== false)
          .map((r: { months: number }) => String(r.months))
          .sort((a: string, b: string) => Number(a) - Number(b));
        if (keys.length) setBpOfferable(keys);
        setPlans(
          (pl.data || []).map(
            (p: {
              id: string;
              slug: string;
              name: string;
              price_monthly?: number;
              billing_period_months?: number;
              period_prices?: Record<string, number>;
              features?: string[];
              billing_period_pricing?: Record<string, unknown> | null;
            }) => ({
              id: p.id,
              slug: p.slug,
              name: p.name,
              price_monthly: p.price_monthly ?? 0,
              billing_period_months: p.billing_period_months ?? 1,
              period_prices: p.period_prices && typeof p.period_prices === 'object' ? p.period_prices : undefined,
              features: Array.isArray(p.features) ? p.features : [],
              billing_period_pricing: p.billing_period_pricing && typeof p.billing_period_pricing === 'object' ? p.billing_period_pricing : null,
            }),
          ),
        );
      })
      .catch(() => toast.error('Failed to load package promotions'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(); }, []);

  const filtered = rows.filter((r) => {
    if (!search) return true;
    const q = search.toLowerCase();
    return r.name.toLowerCase().includes(q) || (r.plan_name || '').toLowerCase().includes(q) || (r.description || '').toLowerCase().includes(q);
  });

  const emptyForm = () => ({
    name: '',
    description: '',
    plan_id: plans[0]?.id || '',
    starts_at: '',
    ends_at: '',
    max_redemptions: '',
  });

  const resetForm = () => {
    setForm(emptyForm());
    setPeriodRules(emptyPeriodRules(promoCatalogKeys(bpOfferable)));
    setEditing(null);
    setShowForm(false);
  };

  const startEdit = (p: PackagePromo) => {
    setEditing(p);
    setShowForm(true);
    const toLocal = (iso: string | null) => {
      if (!iso) return '';
      const d = new Date(iso);
      const pad = (n: number) => String(n).padStart(2, '0');
      return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
    };
    const mode: 'percent' | 'amount' =
      p.discount_mode === 'amount' ||
      (p.discount_amount_monthly != null && p.discount_percent_monthly == null && !p.promo_price_monthly)
        ? 'amount'
        : 'percent';
    const legacyVal =
      mode === 'amount'
        ? p.discount_amount_monthly != null
          ? String(p.discount_amount_monthly)
          : p.promo_price_monthly != null
            ? String(p.promo_price_monthly)
            : ''
        : p.discount_percent_monthly != null
          ? String(p.discount_percent_monthly)
          : '';
    const planForPromo = plans.find((x) => x.id === p.plan_id);
    const offered = planForPromo
      ? planForPromo.billing_period_pricing
        ? Array.from(
            new Set(
              parseOfferedPeriodsFromApi(
                planForPromo.billing_period_pricing as Record<string, unknown>,
                bpOfferable,
              ),
            ),
          ).sort((a, b) => Number(a) - Number(b))
        : promoCatalogKeys(bpOfferable)
      : promoCatalogKeys(bpOfferable);
    const nextRules = emptyPeriodRules(offered);
    if (p.period_discounts && typeof p.period_discounts === 'object') {
      for (const k of offered) {
        const rule = p.period_discounts[k];
        if (
          rule &&
          typeof rule === 'object' &&
          (rule.mode === 'percent' || rule.mode === 'amount') &&
          rule.value != null &&
          String(rule.value).trim() !== ''
        ) {
          nextRules[k] = { mode: rule.mode, value: String(rule.value) };
        }
      }
    } else if (legacyVal !== '') {
      for (const k of offered) {
        nextRules[k] = { mode, value: legacyVal };
      }
    }
    setPeriodRules(nextRules);
    setForm({
      name: p.name,
      description: p.description || '',
      plan_id: p.plan_id,
      starts_at: toLocal(p.starts_at),
      ends_at: toLocal(p.ends_at),
      max_redemptions: p.max_redemptions != null ? String(p.max_redemptions) : '',
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.plan_id) {
      toast.error('Choose a package');
      return;
    }
    const maxR = form.max_redemptions.trim() === '' ? null : parseInt(form.max_redemptions, 10);
    if (maxR != null && (Number.isNaN(maxR) || maxR < 1)) {
      toast.error('Max redemptions must be a positive integer or empty for unlimited');
      return;
    }

    const period_discounts: Record<string, { mode: string; value: number }> = {};
    let anyFilled = false;
    for (const k of offeredPeriodKeys) {
      const rule = periodRules[k];
      if (!rule) continue;
      const raw = rule.value.trim();
      if (raw === '') continue;
      const v = parseFloat(raw);
      if (Number.isNaN(v)) {
        toast.error(`Invalid number for ${periodLabel(k)}`);
        return;
      }
      if (rule.mode === 'percent') {
        if (v < 0 || v > 100) {
          toast.error(`Percent for ${periodLabel(k)} must be 0–100`);
          return;
        }
      } else if (v < 0) {
        toast.error(`Amount for ${periodLabel(k)} must be ≥ 0`);
        return;
      }
      anyFilled = true;
      period_discounts[k] = { mode: rule.mode, value: v };
    }
    if (!anyFilled) {
      toast.error('Set a discount for at least one billing length offered on this package');
      return;
    }

    const payload: Record<string, unknown> = {
      name: form.name.trim(),
      description: form.description.trim() || undefined,
      plan_id: form.plan_id,
      starts_at: new Date(form.starts_at).toISOString(),
      ends_at: new Date(form.ends_at).toISOString(),
      discount_mode: null,
      discount_percent_monthly: null,
      discount_amount_monthly: null,
      discount_percent_annually: null,
      discount_amount_annually: null,
      promo_price_monthly: null,
      promo_price_annually: null,
      max_redemptions: maxR,
      period_discounts,
    };
    try {
      if (editing) {
        await adminApi.updatePackagePromotion(editing.id, payload);
        toast.success('Promotion updated');
      } else {
        await adminApi.createPackagePromotion({
          name: payload.name as string,
          description: payload.description as string | undefined,
          plan_id: payload.plan_id as string,
          starts_at: payload.starts_at as string,
          ends_at: payload.ends_at as string,
          discount_mode: null,
          discount_percent_monthly: null,
          discount_amount_monthly: null,
          discount_percent_annually: null,
          discount_amount_annually: null,
          max_redemptions: maxR,
          promo_price_monthly: null,
          promo_price_annually: null,
          period_discounts,
        });
        toast.success('Promotion created');
      }
      resetForm();
      load();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to save');
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this package promotion?')) return;
    try {
      await adminApi.deletePackagePromotion(id);
      toast.success('Deleted');
      load();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed');
    }
  };

  const statusStyle: Record<string, string> = {
    active: 'bg-rose-100 dark:bg-rose-900/30 text-rose-700 dark:text-rose-300',
    upcoming: 'bg-sky-100 dark:bg-sky-900/30 text-sky-700 dark:text-sky-300',
    expired: 'bg-gray-100 dark:bg-gray-700 text-gray-500',
    inactive: 'bg-gray-100 dark:bg-gray-700 text-gray-500',
  };

  if (loading) return <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-gray-500 dark:text-gray-400 max-w-xl">
          List <strong className="text-gray-700 dark:text-gray-300">$/month</strong> per billing length is shown in the table below when you pick a package. For each length, set{' '}
          <strong className="text-gray-700 dark:text-gray-300">percent off</strong> or <strong className="text-gray-700 dark:text-gray-300">fixed $ off</strong> that list price—
          independently per length. Leave a row empty to skip a discount for that length (list price). Optionally cap redemptions.
        </p>
        <button
          onClick={() => {
            setEditing(null);
            setForm(emptyForm());
            setPeriodRules(emptyPeriodRules(promoCatalogKeys(bpOfferable)));
            setShowForm(true);
          }}
          className="btn-primary flex items-center gap-2 shrink-0"
        >
          <Plus className="w-4 h-4" /> New Package Promo
        </button>
      </div>

      <div className="relative max-w-sm">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search by name or package..."
          className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm" />
      </div>

      {showForm && (
        <form onSubmit={handleSubmit} className="p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-semibold">{editing ? 'Edit promotion' : 'Create package promotion'}</h2>
            <button type="button" onClick={resetForm} className="p-1 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700"><X className="w-4 h-4" /></button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-gray-500 mb-1">Name</label>
              <input type="text" required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="input-field w-full" placeholder="e.g. Spring launch" />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-gray-500 mb-1">Description</label>
              <textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="input-field w-full min-h-[72px]" placeholder="Short copy shown in admin / optional app surfaces" />
            </div>
            <div className="sm:col-span-2">
              <label className="block text-xs font-medium text-gray-500 mb-1">Package</label>
              <select required value={form.plan_id} onChange={(e) => setForm({ ...form, plan_id: e.target.value })} className="input-field w-full">
                <option value="">— Select package —</option>
                {plans.map((p) => (
                  <option key={p.id} value={p.id}>{p.name} ({p.slug})</option>
                ))}
              </select>
            </div>
            {selectedPlan && (
              <div className="sm:col-span-2 w-full min-w-0 rounded-xl border border-amber-200/60 dark:border-amber-800/50 bg-amber-50/50 dark:bg-amber-950/20 p-4 space-y-3 text-left">
                <div>
                  <p className="text-[10px] font-semibold text-gray-500 uppercase tracking-wider mb-2">Included features</p>
                  <div className="flex flex-wrap gap-1.5 max-h-36 overflow-y-auto">
                    {planFeatureLabels.length === 0 ? (
                      <span className="text-xs text-gray-400">No catalog features on this package</span>
                    ) : (
                      planFeatureLabels.map((label) => (
                        <span key={label} className="inline-flex items-center gap-0.5 text-[11px] px-2 py-0.5 rounded-full bg-white dark:bg-gray-800 border border-amber-200/50 dark:border-amber-800/40 text-amber-900 dark:text-amber-200">
                          <Check className="w-3 h-3 text-emerald-500 shrink-0" /> {label}
                        </span>
                      ))
                    )}
                  </div>
                </div>
                <div className="w-full max-w-full pt-1 border-t border-amber-200/40 dark:border-amber-800/30 text-left">
                  <p className="text-[10px] font-semibold text-gray-500 uppercase tracking-wider mb-2">Discount per billing length</p>
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[10px] font-semibold uppercase tracking-wide text-gray-400 px-1 mb-1 border-b border-transparent">
                    <span className="w-[6.5rem] shrink-0">Period</span>
                    <span className="w-[5.5rem] shrink-0">List $/mo</span>
                    <span className="w-[9.5rem] shrink-0">Discount</span>
                    <span className="w-28 shrink-0">Value</span>
                    <span className="min-w-[10rem] shrink-0">After discount</span>
                  </div>
                  <div className="flex flex-col gap-2 w-full items-stretch">
                    {offeredPeriodKeys.map((k) => {
                      const list = selectedPlan.period_prices?.[k] ?? selectedPlan.price_monthly;
                      const rule = periodRules[k] ?? { mode: 'percent' as const, value: '' };
                      const v = parseFloat(rule.value);
                      const sale = Number.isFinite(v) && rule.value.trim() !== ''
                        ? previewPromoSalePerMonth(list, rule.mode, v)
                        : list;
                      return (
                        <div
                          key={k}
                          className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-amber-200/50 dark:border-amber-800/40 bg-white/70 dark:bg-gray-900/30 px-3 py-2 w-full justify-start"
                        >
                          <div className="text-xs font-medium text-gray-800 dark:text-gray-200 w-[6.5rem] shrink-0">
                            {periodLabel(k)}
                          </div>
                          <div className="text-xs font-mono font-semibold tabular-nums text-gray-900 dark:text-white w-[5.5rem] shrink-0">
                            ${Number(list).toFixed(2)}
                            <span className="font-normal text-gray-500 dark:text-gray-400">/mo</span>
                          </div>
                          <select
                            value={rule.mode}
                            onChange={(e) => setPeriodRules((prev) => ({
                              ...prev,
                              [k]: { ...prev[k], mode: e.target.value as 'percent' | 'amount' },
                            }))}
                            className="input-field w-[9.5rem] py-1.5 text-sm shrink-0"
                          >
                            <option value="percent">Percent off</option>
                            <option value="amount">Fixed $ off</option>
                          </select>
                          <input
                            type="number"
                            min={0}
                            max={rule.mode === 'percent' ? 100 : undefined}
                            step={rule.mode === 'percent' ? '0.1' : '0.01'}
                            value={rule.value}
                            onChange={(e) => setPeriodRules((prev) => ({
                              ...prev,
                              [k]: { ...prev[k], value: e.target.value },
                            }))}
                            className="input-field w-28 py-1.5 text-sm shrink-0"
                            placeholder={rule.mode === 'percent' ? 'e.g. 10' : 'e.g. 25'}
                          />
                          <div className="text-xs tabular-nums text-gray-600 dark:text-gray-400 shrink-0 min-w-[10rem]">
                            <span className="text-gray-400">→</span>{' '}
                            <span className="font-semibold text-amber-800 dark:text-amber-200">sale ${sale.toFixed(2)}/mo</span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                  <p className="text-[10px] text-gray-500">Leave a row empty to charge full list price for that billing length. At least one row must have a value.</p>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Max uses</label>
                    <input
                      type="number"
                      min={1}
                      step={1}
                      value={form.max_redemptions}
                      onChange={(e) => setForm({ ...form, max_redemptions: e.target.value })}
                      className="input-field w-full max-w-xs"
                      placeholder="Unlimited if empty"
                    />
                    <p className="text-[10px] text-gray-500 mt-0.5">How many customers can subscribe with this promo. Empty = unlimited.</p>
                  </div>
                </div>
              </div>
            )}
            <div>
              <label className="block text-xs font-medium text-gray-500 mb-1">Starts</label>
              <input required type="datetime-local" value={form.starts_at} onChange={(e) => setForm({ ...form, starts_at: e.target.value })} className="input-field w-full" />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-500 mb-1">Ends</label>
              <input required type="datetime-local" value={form.ends_at} onChange={(e) => setForm({ ...form, ends_at: e.target.value })} className="input-field w-full" />
            </div>
          </div>
          <div className="flex gap-2">
            <button type="submit" className="btn-primary">{editing ? 'Save changes' : 'Create'}</button>
            <button type="button" onClick={resetForm} className="btn-secondary">Cancel</button>
          </div>
        </form>
      )}

      <div className="grid gap-4">
        {filtered.map((r) => (
          <div key={r.id} className="p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="flex items-start gap-3">
                <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-rose-500 to-pink-600 flex items-center justify-center shrink-0">
                  <Tag className="w-5 h-5 text-white" />
                </div>
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-gray-900 dark:text-white">{r.name}</span>
                    <span className={`text-xs px-2 py-0.5 rounded-full ${statusStyle[r.status] || statusStyle.inactive}`}>{r.status}</span>
                    {!r.is_active && <span className="text-xs bg-gray-200 dark:bg-gray-600 px-2 py-0.5 rounded">Disabled</span>}
                  </div>
                  <p className="text-sm text-amber-700 dark:text-amber-400 mt-0.5">{r.plan_name || r.plan_slug || 'Package'}</p>
                  {r.description && <p className="text-sm text-gray-500 mt-1">{r.description}</p>}
                  {r.plan_period_prices && r.promo_period_prices && (
                    <div className="mt-3 rounded-lg border border-gray-200 dark:border-gray-600 overflow-x-auto max-w-full">
                      <table className="w-full text-xs min-w-[420px]">
                        <thead>
                          <tr className="bg-gray-50 dark:bg-gray-900/50 text-left text-gray-500">
                            <th className="px-2 py-1.5 font-medium">Period</th>
                            <th className="px-2 py-1.5 font-medium text-right">List $/mo</th>
                            <th className="px-2 py-1.5 font-medium">Type</th>
                            <th className="px-2 py-1.5 font-medium text-right">Value</th>
                            <th className="px-2 py-1.5 font-medium text-right">Sale $/mo</th>
                          </tr>
                        </thead>
                        <tbody>
                          {offeredKeysForPromoRow(r, plans, bpOfferable).map((k) => {
                            const list = r.plan_period_prices?.[k];
                            const promo = r.promo_period_prices?.[k];
                            const pd = r.period_discounts?.[k];
                            const typeLabel =
                              pd?.mode === 'amount' ? 'Fixed $ off' : pd?.mode === 'percent' ? 'Percent off' : '—';
                            const val =
                              pd?.value != null && pd?.mode ? String(pd.value) : '—';
                            return (
                              <tr key={k} className="border-t border-gray-100 dark:border-gray-700/80">
                                <td className="px-2 py-1.5 text-gray-700 dark:text-gray-300">{periodLabel(k)}</td>
                                <td className="px-2 py-1.5 text-right tabular-nums text-gray-600 dark:text-gray-400">
                                  {list != null ? `$${Number(list).toFixed(2)}` : '—'}
                                </td>
                                <td className="px-2 py-1.5 text-gray-600 dark:text-gray-400">{typeLabel}</td>
                                <td className="px-2 py-1.5 text-right tabular-nums text-gray-600 dark:text-gray-400">{val}</td>
                                <td className="px-2 py-1.5 text-right tabular-nums font-medium text-rose-700 dark:text-rose-300">
                                  {promo != null ? `$${Number(promo).toFixed(2)}` : '—'}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                  <p className="text-xs text-gray-500 mt-1">
                    Used {(r.used_count ?? r.redemptions_used ?? 0)}
                    {r.max_redemptions != null ? `/${r.max_redemptions}` : ''} times
                    {r.redemptions_remaining != null && r.max_redemptions != null && r.redemptions_remaining <= 0 && (
                      <span className="text-amber-600 dark:text-amber-400 ml-1">(used up)</span>
                    )}
                  </p>
                  <p className="text-xs text-gray-400 mt-2">{formatRange(r.starts_at, r.ends_at)}</p>
                </div>
              </div>
              <div className="flex items-center gap-1">
                <button type="button" onClick={() => startEdit(r)} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700 text-gray-500"><Pencil className="w-4 h-4" /></button>
                <button
                  type="button"
                  onClick={() => adminApi.updatePackagePromotion(r.id, { is_active: !r.is_active }).then(() => { toast.success(r.is_active ? 'Disabled' : 'Enabled'); load(); }).catch(() => toast.error('Failed'))}
                  className={`px-3 py-1 rounded-lg text-sm ${r.is_active ? 'bg-gray-100 dark:bg-gray-700 text-gray-600' : 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700'}`}
                >
                  {r.is_active ? 'Disable' : 'Enable'}
                </button>
                <button type="button" onClick={() => handleDelete(r.id)} className="p-2 rounded-lg hover:bg-red-50 dark:hover:bg-red-900/20 text-red-500"><Trash2 className="w-4 h-4" /></button>
              </div>
            </div>
          </div>
        ))}
        {filtered.length === 0 && <div className="text-center py-8 text-gray-400">No package promotions yet</div>}
      </div>
    </div>
  );
}

export default function AdminPromos() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Promotions</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Package promos — promo name tag and promo price on plan cards. Checkout coupon codes are under{' '}
          <Link to="/admin/coupon-codes" className="text-amber-700 dark:text-amber-400 font-medium hover:underline">
            Coupon codes
          </Link>{' '}
          in the Catalog menu (below Promotions).
        </p>
      </div>
      <PackagePromotionsTab />
    </div>
  );
}
