import { useEffect, useState } from 'react';
import { Plus, Pencil, Trash2, Check, X, Search } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';

interface Plan {
  id: string;
  slug: string;
  name: string;
  price_monthly: number;
  max_calls_per_month: number;
  max_documents: number;
  features: string[];
  is_active: boolean;
}

export default function AdminPlans() {
  const [plans, setPlans] = useState<Plan[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'inactive'>('all');
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Plan | null>(null);
  const [form, setForm] = useState({ slug: '', name: '', price_monthly: 0, max_calls_per_month: 0, max_documents: 0, features: '', is_active: true });

  const load = () => {
    adminApi.getPlans().then(({ data }) => setPlans(data)).catch(() => toast.error('Failed to load packages')).finally(() => setLoading(false));
  };
  useEffect(() => load(), []);

  const filtered = plans.filter((p) => {
    if (search && !p.name.toLowerCase().includes(search.toLowerCase()) && !p.slug.toLowerCase().includes(search.toLowerCase())) return false;
    if (statusFilter === 'active' && !p.is_active) return false;
    if (statusFilter === 'inactive' && p.is_active) return false;
    return true;
  });

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminApi.createPlan({ ...form, features: form.features.split('\n').filter(Boolean) });
      toast.success('Package created');
      setShowForm(false);
      setForm({ slug: '', name: '', price_monthly: 0, max_calls_per_month: 0, max_documents: 0, features: '', is_active: true });
      load();
    } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed'); }
  };

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    try {
      await adminApi.updatePlan(editing.id, { name: form.name, price_monthly: form.price_monthly, max_calls_per_month: form.max_calls_per_month, max_documents: form.max_documents, features: form.features.split('\n').filter(Boolean) });
      toast.success('Package updated');
      setEditing(null);
      load();
    } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed'); }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this package?')) return;
    try { await adminApi.deletePlan(id); toast.success('Package deleted'); load(); } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed'); }
  };

  const handleToggleActive = async (p: Plan) => {
    try { await adminApi.updatePlan(p.id, { is_active: !p.is_active }); toast.success(p.is_active ? 'Package deactivated' : 'Package activated'); load(); } catch (err: any) { toast.error(err.response?.data?.detail || 'Failed'); }
  };

  if (loading) return <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Billing Packages</h1>
        <button onClick={() => { setShowForm(true); setEditing(null); }} className="btn-primary flex items-center gap-2"><Plus className="w-4 h-4" /> New Package</button>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search packages..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 focus:border-amber-500 outline-none" />
        </div>
        <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-0.5">
          {(['all', 'active', 'inactive'] as const).map((s) => (
            <button key={s} onClick={() => setStatusFilter(s)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${statusFilter === s ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}>
              {s.charAt(0).toUpperCase() + s.slice(1)}
            </button>
          ))}
        </div>
        <span className="text-sm text-gray-400">{filtered.length} package{filtered.length !== 1 ? 's' : ''}</span>
      </div>

      {showForm && (
        <form onSubmit={handleCreate} className="p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 space-y-4">
          <h2 className="font-semibold mb-2">Create Package</h2>
          <div className="grid grid-cols-2 gap-4">
            <input placeholder="Slug (e.g. growth-pack)" value={form.slug} onChange={(e) => setForm({ ...form, slug: e.target.value })} className="input-field" required />
            <input placeholder="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="input-field" required />
            <input type="number" placeholder="Price" value={form.price_monthly || ''} onChange={(e) => setForm({ ...form, price_monthly: +e.target.value })} className="input-field" />
            <input type="number" placeholder="Max calls" value={form.max_calls_per_month || ''} onChange={(e) => setForm({ ...form, max_calls_per_month: +e.target.value })} className="input-field" />
            <input type="number" placeholder="Max documents" value={form.max_documents || ''} onChange={(e) => setForm({ ...form, max_documents: +e.target.value })} className="input-field" />
          </div>
          <textarea placeholder="Features (one per line)" value={form.features} onChange={(e) => setForm({ ...form, features: e.target.value })} className="input-field w-full" rows={3} />
          <div className="flex gap-2">
            <button type="submit" className="btn-primary">Create</button>
            <button type="button" onClick={() => setShowForm(false)} className="btn-secondary">Cancel</button>
          </div>
        </form>
      )}

      {editing && (
        <form onSubmit={handleUpdate} className="p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 space-y-4">
          <h2 className="font-semibold mb-2">Edit Package: {editing.slug}</h2>
          <div className="grid grid-cols-2 gap-4">
            <input placeholder="Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="input-field" required />
            <input type="number" placeholder="Price" value={form.price_monthly || ''} onChange={(e) => setForm({ ...form, price_monthly: +e.target.value })} className="input-field" />
            <input type="number" placeholder="Max calls" value={form.max_calls_per_month || ''} onChange={(e) => setForm({ ...form, max_calls_per_month: +e.target.value })} className="input-field" />
            <input type="number" placeholder="Max documents" value={form.max_documents || ''} onChange={(e) => setForm({ ...form, max_documents: +e.target.value })} className="input-field" />
          </div>
          <textarea placeholder="Features (one per line)" value={form.features} onChange={(e) => setForm({ ...form, features: e.target.value })} className="input-field w-full" rows={3} />
          <div className="flex gap-2">
            <button type="submit" className="btn-primary">Save</button>
            <button type="button" onClick={() => setEditing(null)} className="btn-secondary">Cancel</button>
          </div>
        </form>
      )}

      <div className="grid gap-4">
        {filtered.map((p) => (
          <div key={p.id} className="p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 flex items-center justify-between">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-semibold">{p.name}</span>
                <span className="text-sm text-gray-500">({p.slug})</span>
                {!p.is_active && <span className="text-xs bg-gray-200 dark:bg-gray-600 px-2 py-0.5 rounded">Inactive</span>}
              </div>
              <p className="text-sm text-gray-500 mt-1">${p.price_monthly}/mo &middot; {p.max_calls_per_month} calls &middot; {p.max_documents} docs</p>
              <p className="text-xs text-gray-400 mt-1">{p.features?.join(', ')}</p>
            </div>
            <div className="flex items-center gap-2">
              <button onClick={() => handleToggleActive(p)} className={`p-2 rounded-lg ${p.is_active ? 'bg-green-100 text-green-700 dark:bg-green-900/30' : 'bg-gray-100 text-gray-500 dark:bg-gray-700'}`} title={p.is_active ? 'Deactivate' : 'Activate'}>
                {p.is_active ? <Check className="w-4 h-4" /> : <X className="w-4 h-4" />}
              </button>
              <button onClick={() => { setEditing(p); setForm({ slug: p.slug, name: p.name, price_monthly: p.price_monthly, max_calls_per_month: p.max_calls_per_month, max_documents: p.max_documents, features: p.features?.join('\n') || '', is_active: p.is_active }); setShowForm(false); }} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700"><Pencil className="w-4 h-4" /></button>
              <button onClick={() => handleDelete(p.id)} className="p-2 rounded-lg hover:bg-red-100 text-red-600 dark:hover:bg-red-900/30"><Trash2 className="w-4 h-4" /></button>
            </div>
          </div>
        ))}
        {filtered.length === 0 && <div className="text-center py-8 text-gray-400">No packages match your filters</div>}
      </div>
    </div>
  );
}
