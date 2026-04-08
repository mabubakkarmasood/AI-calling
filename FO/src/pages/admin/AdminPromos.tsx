import { useEffect, useState, useMemo } from 'react';
import { Plus, Trash2, Search, Filter, Tag, Percent, Pencil, X, Check } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';
import { FEATURES_CATALOG } from './AdminPackages';

interface Promo {
  id: string;
  code: string;
  discount_type: string;
  discount_value: number;
  usage_limit: number | null;
  used_count: number;
  valid_from: string | null;
  valid_until: string | null;
  is_active: boolean;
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
  redemptions_used: number;
  redemptions_remaining: number | null;
  computed_sale_monthly?: number | null;
  computed_sale_annually?: number | null;
  plan_list_price_monthly?: number | null;
  plan_list_price_annually?: number | null;
}

interface PlanOption {
  id: string;
  slug: string;
  name: string;
  price_monthly: number;
  billing_period_months?: number;
  features: string[];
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

function DiscountCodesTab() {
  const [promos, setPromos] = useState<Promo[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive' | 'expired'>('all');
  const [typeFilter, setTypeFilter] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState({ code: '', discount_type: 'percent', discount_value: 10, usage_limit: '' as string | number, valid_from: '', valid_until: '' });

  const load = () => {
    adminApi.getPromos().then(({ data }) => setPromos(data)).catch(() => toast.error('Failed to load promos')).finally(() => setLoading(false));
  };
  useEffect(() => { load(); }, []);

  const now = new Date();
  const filtered = promos.filter((p) => {
    if (search && !p.code.toLowerCase().includes(search.toLowerCase())) return false;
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

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminApi.createPromo({ code: form.code, discount_type: form.discount_type, discount_value: form.discount_value, usage_limit: form.usage_limit ? +form.usage_limit : undefined, valid_from: form.valid_from || undefined, valid_until: form.valid_until || undefined });
      toast.success('Promo created');
      setShowForm(false);
      setForm({ code: '', discount_type: 'percent', discount_value: 10, usage_limit: '', valid_from: '', valid_until: '' });
      load();
    } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed'); }
  };

  const handleToggleActive = async (p: Promo) => {
    try { await adminApi.updatePromo(p.id, { is_active: !p.is_active }); toast.success(p.is_active ? 'Deactivated' : 'Activated'); load(); } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed'); }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this promo?')) return;
    try { await adminApi.deletePromo(id); toast.success('Deleted'); load(); } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed'); }
  };

  if (loading) return <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <p className="text-sm text-gray-500 dark:text-gray-400">Percentage or fixed-amount codes for checkout (Stripe integration).</p>
        <button onClick={() => setShowForm(true)} className="btn-primary flex items-center gap-2"><Plus className="w-4 h-4" /> New code</button>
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
        <form onSubmit={handleCreate} className="p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 space-y-4">
          <h2 className="font-semibold mb-2">Create discount code</h2>
          <div className="grid grid-cols-2 gap-4">
            <input type="text" placeholder="Code (e.g. SAVE20)" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value.toUpperCase() })} className="input-field" required />
            <select value={form.discount_type} onChange={(e) => setForm({ ...form, discount_type: e.target.value })} className="input-field">
              <option value="percent">Percent</option>
              <option value="fixed">Fixed ($)</option>
            </select>
            <input type="number" placeholder="Value" value={form.discount_value || ''} onChange={(e) => setForm({ ...form, discount_value: +e.target.value })} className="input-field" required />
            <input type="number" placeholder="Usage limit (optional)" value={form.usage_limit || ''} onChange={(e) => setForm({ ...form, usage_limit: e.target.value })} className="input-field" />
            <input type="datetime-local" value={form.valid_from} onChange={(e) => setForm({ ...form, valid_from: e.target.value })} className="input-field" />
            <input type="datetime-local" value={form.valid_until} onChange={(e) => setForm({ ...form, valid_until: e.target.value })} className="input-field" />
          </div>
          <div className="flex gap-2">
            <button type="submit" className="btn-primary">Create</button>
            <button type="button" onClick={() => setShowForm(false)} className="btn-secondary">Cancel</button>
          </div>
        </form>
      )}

      <div className="grid gap-4">
        {filtered.map((p) => {
          const isExpired = p.valid_until && new Date(p.valid_until) < now;
          const isUsedUp = p.usage_limit ? p.used_count >= p.usage_limit : false;
          return (
            <div key={p.id} className="p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 flex items-center justify-between">
              <div>
                <div className="flex items-center gap-2">
                  <span className="font-mono font-bold text-lg">{p.code}</span>
                  {!p.is_active && <span className="text-xs bg-gray-200 dark:bg-gray-600 px-2 py-0.5 rounded">Inactive</span>}
                  {isExpired && <span className="text-xs bg-red-100 dark:bg-red-900/30 text-red-600 px-2 py-0.5 rounded">Expired</span>}
                  {isUsedUp && <span className="text-xs bg-amber-100 dark:bg-amber-900/30 text-amber-600 px-2 py-0.5 rounded">Used up</span>}
                  <span className={`text-xs px-2 py-0.5 rounded-full ${p.discount_type === 'percent' ? 'bg-blue-100 dark:bg-blue-900/30 text-blue-600' : 'bg-green-100 dark:bg-green-900/30 text-green-600'}`}>
                    {p.discount_type}
                  </span>
                </div>
                <p className="text-sm text-gray-500 mt-1">
                  {p.discount_type === 'percent' ? `${p.discount_value}% off` : `$${p.discount_value} off`} · Used {p.used_count}{p.usage_limit ? `/${p.usage_limit}` : ''} times
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button onClick={() => handleToggleActive(p)} className={`px-3 py-1 rounded-lg text-sm ${p.is_active ? 'bg-green-100 text-green-700 dark:bg-green-900/30' : 'bg-gray-100 text-gray-500 dark:bg-gray-700'}`}>
                  {p.is_active ? 'Deactivate' : 'Activate'}
                </button>
                <button onClick={() => handleDelete(p.id)} className="p-2 rounded-lg hover:bg-red-100 text-red-600 dark:hover:bg-red-900/30"><Trash2 className="w-4 h-4" /></button>
              </div>
            </div>
          );
        })}
        {filtered.length === 0 && <div className="text-center py-8 text-gray-400">No discount codes match your filters</div>}
      </div>
    </div>
  );
}

function PackagePromotionsTab() {
  const [rows, setRows] = useState<PackagePromo[]>([]);
  const [plans, setPlans] = useState<PlanOption[]>([]);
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
    value_mode: 'percent' as 'percent' | 'amount',
    discount_value: '' as string,
    max_redemptions: '' as string,
  });

  const selectedPlan = useMemo(
    () => plans.find((x) => x.id === form.plan_id),
    [plans, form.plan_id],
  );
  const planFeatureLabels = useMemo(
    () => featureLabelsForPlan(selectedPlan?.features || []),
    [selectedPlan],
  );

  const load = () => {
    setLoading(true);
    Promise.all([adminApi.getPackagePromotions(), adminApi.getPlans()])
      .then(([pr, pl]) => {
        setRows(pr.data || []);
        setPlans(
          (pl.data || []).map(
            (p: {
              id: string;
              slug: string;
              name: string;
              price_monthly?: number;
              billing_period_months?: number;
              features?: string[];
            }) => ({
              id: p.id,
              slug: p.slug,
              name: p.name,
              price_monthly: p.price_monthly ?? 0,
              billing_period_months: p.billing_period_months ?? 1,
              features: Array.isArray(p.features) ? p.features : [],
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
    value_mode: 'percent' as const,
    discount_value: '',
    max_redemptions: '',
  });

  const resetForm = () => {
    setForm(emptyForm());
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
    const discount_value =
      mode === 'amount'
        ? p.discount_amount_monthly != null
          ? String(p.discount_amount_monthly)
          : p.promo_price_monthly != null
            ? String(p.promo_price_monthly)
            : ''
        : p.discount_percent_monthly != null
          ? String(p.discount_percent_monthly)
          : '';
    setForm({
      name: p.name,
      description: p.description || '',
      plan_id: p.plan_id,
      starts_at: toLocal(p.starts_at),
      ends_at: toLocal(p.ends_at),
      value_mode: mode,
      discount_value,
      max_redemptions: p.max_redemptions != null ? String(p.max_redemptions) : '',
    });
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.plan_id) {
      toast.error('Choose a package');
      return;
    }
    const rawVal = form.discount_value.trim() === '' ? null : parseFloat(form.discount_value);
    const maxR = form.max_redemptions.trim() === '' ? null : parseInt(form.max_redemptions, 10);
    if (form.value_mode === 'percent') {
      if (rawVal != null && (Number.isNaN(rawVal) || rawVal < 0 || rawVal > 100)) {
        toast.error('Percent off must be between 0 and 100');
        return;
      }
    } else if (rawVal != null && (Number.isNaN(rawVal) || rawVal < 0)) {
      toast.error('Amount off must be zero or positive');
      return;
    }
    if (maxR != null && (Number.isNaN(maxR) || maxR < 1)) {
      toast.error('Max redemptions must be a positive integer or empty for unlimited');
      return;
    }
    const payload: Record<string, unknown> = {
      name: form.name.trim(),
      description: form.description.trim() || undefined,
      plan_id: form.plan_id,
      starts_at: new Date(form.starts_at).toISOString(),
      ends_at: new Date(form.ends_at).toISOString(),
      discount_mode: form.value_mode,
      discount_percent_monthly: form.value_mode === 'percent' ? rawVal : null,
      discount_amount_monthly: form.value_mode === 'amount' ? rawVal : null,
      discount_percent_annually: null,
      discount_amount_annually: null,
      promo_price_monthly: null,
      promo_price_annually: null,
      max_redemptions: maxR,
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
          discount_mode: form.value_mode,
          discount_percent_monthly: form.value_mode === 'percent' ? rawVal : null,
          discount_amount_monthly: form.value_mode === 'amount' ? rawVal : null,
          discount_percent_annually: null,
          discount_amount_annually: null,
          max_redemptions: maxR,
          promo_price_monthly: null,
          promo_price_annually: null,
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
          Package <strong className="text-gray-700 dark:text-gray-300">list price</strong> comes from the plan. Choose{' '}
          <strong className="text-gray-700 dark:text-gray-300">percent off</strong> or a <strong className="text-gray-700 dark:text-gray-300">fixed amount</strong> off
          that price per billing period. Optionally cap redemptions.
        </p>
        <button
          onClick={() => { setEditing(null); setForm(emptyForm()); setShowForm(true); }}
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
              <div className="sm:col-span-2 rounded-xl border border-amber-200/60 dark:border-amber-800/50 bg-amber-50/50 dark:bg-amber-950/20 p-4 space-y-3">
                <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
                  <span className="text-gray-600 dark:text-gray-400">List price (per period):</span>
                  <span className="font-semibold text-gray-900 dark:text-white">${selectedPlan.price_monthly.toFixed(2)}</span>
                  <span className="text-gray-500">
                    · billed every {selectedPlan.billing_period_months ?? 1} month{(selectedPlan.billing_period_months ?? 1) !== 1 ? 's' : ''}
                  </span>
                </div>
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
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1 border-t border-amber-200/40 dark:border-amber-800/30">
                  <div className="sm:col-span-2 flex flex-wrap items-center gap-3">
                    <label className="text-xs font-medium text-gray-600 dark:text-gray-400">Value mode</label>
                    <select
                      value={form.value_mode}
                      onChange={(e) => setForm({ ...form, value_mode: e.target.value as 'percent' | 'amount' })}
                      className="input-field text-sm py-1.5 max-w-xs"
                    >
                      <option value="percent">Percent off list price</option>
                      <option value="amount">Fixed amount ($) off list price</option>
                    </select>
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                      {form.value_mode === 'percent' ? 'Percent off' : 'Amount off ($)'}
                    </label>
                    <input
                      type="number"
                      min={0}
                      max={form.value_mode === 'percent' ? 100 : undefined}
                      step={form.value_mode === 'percent' ? '0.1' : '0.01'}
                      value={form.discount_value}
                      onChange={(e) => setForm({ ...form, discount_value: e.target.value })}
                      className="input-field w-full max-w-xs"
                      placeholder={form.value_mode === 'percent' ? 'e.g. 10' : 'e.g. 30'}
                    />
                    <p className="text-[10px] text-gray-500 mt-0.5">
                      {form.value_mode === 'percent'
                        ? `Applied to the package list price $${selectedPlan.price_monthly.toFixed(2)} per billing period.`
                        : `Subtracted from the package list price $${selectedPlan.price_monthly.toFixed(2)} (not below $0).`}
                    </p>
                  </div>
                  <div className="sm:col-span-2 rounded-lg bg-white/60 dark:bg-gray-900/40 px-3 py-2 text-xs text-gray-700 dark:text-gray-300">
                    <span className="font-medium text-amber-800 dark:text-amber-200">Preview: </span>
                    {(() => {
                      const list = selectedPlan.price_monthly;
                      const v = parseFloat(form.discount_value);
                      if (form.value_mode === 'percent') {
                        const pct = Number.isFinite(v) ? Math.min(100, Math.max(0, v)) : 0;
                        const sale = list * (1 - pct / 100);
                        return (
                          <>
                            Sale price ≈ <strong>${sale.toFixed(2)}</strong> per billing period
                          </>
                        );
                      }
                      const amt = Number.isFinite(v) ? Math.max(0, v) : 0;
                      const sale = Math.max(0, list - amt);
                      return (
                        <>
                          Sale price ≈ <strong>${sale.toFixed(2)}</strong> per billing period
                        </>
                      );
                    })()}
                  </div>
                  <div className="sm:col-span-2">
                    <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Max redemptions</label>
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
                  <p className="text-sm font-medium text-gray-800 dark:text-gray-200 mt-1">
                    {r.discount_mode === 'amount' && r.discount_amount_monthly != null ? (
                      <>
                        <span className="text-rose-600 dark:text-rose-400">${r.discount_amount_monthly.toFixed(2)} off list</span>
                        {r.computed_sale_monthly != null && (
                          <span className="text-gray-600 dark:text-gray-400 font-normal ml-2">
                            → sale ${r.computed_sale_monthly.toFixed(2)}/period
                          </span>
                        )}
                      </>
                    ) : r.discount_percent_monthly != null ? (
                      <>
                        <span className="text-rose-600 dark:text-rose-400">{r.discount_percent_monthly}% off list</span>
                        {r.computed_sale_monthly != null && (
                          <span className="text-gray-600 dark:text-gray-400 font-normal ml-2">
                            → sale ${r.computed_sale_monthly.toFixed(2)}/period
                          </span>
                        )}
                      </>
                    ) : r.promo_price_monthly != null ? (
                      <>
                        Legacy fixed: <span className="text-rose-600 dark:text-rose-400">${r.promo_price_monthly.toFixed(2)}/period</span>
                      </>
                    ) : (
                      <span className="text-gray-500 font-normal">No discount (list price)</span>
                    )}
                  </p>
                  <p className="text-xs text-gray-500 mt-1">
                    Redemptions: {r.redemptions_used ?? 0}
                    {r.max_redemptions != null ? ` / ${r.max_redemptions}` : ' (unlimited)'}
                    {r.redemptions_remaining != null && r.max_redemptions != null && (
                      <span className="text-amber-600 dark:text-amber-400 ml-1">({r.redemptions_remaining} left)</span>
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
  const [mainTab, setMainTab] = useState<'package' | 'discount'>('package');

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Promotions</h1>
      </div>

      <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-1 w-fit">
        <button
          type="button"
          onClick={() => setMainTab('package')}
          className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all ${mainTab === 'package' ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500'}`}
        >
          <Tag className="w-4 h-4" /> Package promos
        </button>
        <button
          type="button"
          onClick={() => setMainTab('discount')}
          className={`flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium transition-all ${mainTab === 'discount' ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500'}`}
        >
          <Percent className="w-4 h-4" /> Discount codes
        </button>
      </div>

      {mainTab === 'package' ? <PackagePromotionsTab /> : <DiscountCodesTab />}
    </div>
  );
}
