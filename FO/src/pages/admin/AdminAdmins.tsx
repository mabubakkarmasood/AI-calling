import { useEffect, useState } from 'react';
import { Plus, Pencil, Trash2 } from 'lucide-react';
import { adminApi } from '../../services/api';
import { useAdminStore } from '../../store/adminStore';
import toast from 'react-hot-toast';

interface AdminItem {
  id: string;
  email: string;
  full_name: string;
  role: string;
  permissions: string[];
  is_active: boolean;
}

const PERM_OPTIONS = [
  { value: 'tenants', label: 'Tenant Management' },
  { value: 'users', label: 'User Management' },
  { value: 'billing', label: 'Billing & Revenue' },
  { value: 'plans', label: 'Packages' },
  { value: 'promos', label: 'Promo Codes' },
  { value: 'calls', label: 'Calls & Campaigns' },
  { value: 'integrations', label: 'Integrations' },
  { value: 'system', label: 'System & AI Control' },
];

export default function AdminAdmins() {
  const { admin: currentAdmin } = useAdminStore();
  const [admins, setAdmins] = useState<AdminItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState({ email: '', password: '', full_name: '', role: 'admin', permissions: [] as string[] });
  const [editForm, setEditForm] = useState({ full_name: '', role: 'admin', permissions: [] as string[] });

  const load = () => {
    adminApi.getAdmins().then(({ data }) => setAdmins(data)).catch(() => toast.error('Failed to load admins')).finally(() => setLoading(false));
  };
  useEffect(() => load(), []);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminApi.createAdmin(form);
      toast.success('Admin created');
      setShowForm(false);
      setForm({ email: '', password: '', full_name: '', role: 'admin', permissions: [] });
      load();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed');
    }
  };

  const handleTogglePerm = (perm: string, isEditForm?: boolean) => {
    if (isEditForm && editingId) {
      setEditForm((f) => ({
        ...f,
        permissions: f.permissions.includes(perm) ? f.permissions.filter((p) => p !== perm) : [...f.permissions, perm],
      }));
    } else {
      setForm((f) => ({
        ...f,
        permissions: f.permissions.includes(perm) ? f.permissions.filter((p) => p !== perm) : [...f.permissions, perm],
      }));
    }
  };

  const openEdit = (a: AdminItem) => {
    setEditingId(a.id);
    setEditForm({ full_name: a.full_name, role: a.role, permissions: a.permissions || [] });
  };

  const handleEditSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editingId) return;
    try {
      await adminApi.updateAdmin(editingId, {
        full_name: editForm.full_name,
        role: editForm.role,
        permissions: editForm.permissions,
      });
      toast.success('Admin updated');
      setEditingId(null);
      load();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed');
    }
  };

  const handleUpdate = async (id: string, data: { full_name?: string; role?: string; permissions?: string[]; is_active?: boolean }) => {
    try {
      await adminApi.updateAdmin(id, data);
      toast.success('Admin updated');
      load();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed');
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this admin?')) return;
    try {
      await adminApi.deleteAdmin(id);
      toast.success('Admin deleted');
      load();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed');
    }
  };

  if (loading) return <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  const isSuperAdmin = currentAdmin?.role === 'super_admin';

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Admin Users</h1>
        {isSuperAdmin && (
          <button onClick={() => setShowForm(true)} className="btn-primary flex items-center gap-2">
            <Plus className="w-4 h-4" /> Add Admin
          </button>
        )}
      </div>

      {showForm && isSuperAdmin && (
        <form onSubmit={handleCreate} className="mb-6 p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700 space-y-4">
          <h2 className="font-semibold mb-2">Add Admin</h2>
          <div className="grid grid-cols-2 gap-4">
            <input placeholder="Email" type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="input-field" required />
            <input placeholder="Password" type="password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} className="input-field" required />
            <input placeholder="Full name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="input-field" required />
            <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} className="input-field">
              <option value="admin">Admin</option>
              <option value="super_admin">Super Admin</option>
            </select>
          </div>
          {form.role === 'admin' && (
            <div>
              <p className="text-sm text-gray-500 mb-2">Permissions (only these pages will be visible)</p>
              <div className="flex flex-wrap gap-2">
                {PERM_OPTIONS.map((p) => (
                  <label key={p.value} className="flex items-center gap-2 cursor-pointer">
                    <input type="checkbox" checked={form.permissions.includes(p.value)} onChange={() => handleTogglePerm(p.value)} />
                    <span>{p.label}</span>
                  </label>
                ))}
              </div>
            </div>
          )}
          <div className="flex gap-2">
            <button type="submit" className="btn-primary">Create</button>
            <button type="button" onClick={() => setShowForm(false)} className="btn-secondary">Cancel</button>
          </div>
        </form>
      )}

      <div className="grid gap-4">
        {admins.map((a) => (
          <div key={a.id} className="p-6 bg-white dark:bg-gray-800 rounded-2xl border border-gray-200 dark:border-gray-700">
            {editingId === a.id ? (
              <form onSubmit={handleEditSubmit} className="space-y-4">
                <h3 className="font-semibold">Edit: {a.email}</h3>
                <div className="grid grid-cols-2 gap-4">
                  <input placeholder="Full name" value={editForm.full_name} onChange={(e) => setEditForm({ ...editForm, full_name: e.target.value })} className="input-field" required />
                  <select value={editForm.role} onChange={(e) => setEditForm({ ...editForm, role: e.target.value })} className="input-field">
                    <option value="admin">Admin</option>
                    <option value="super_admin">Super Admin</option>
                  </select>
                </div>
                {editForm.role === 'admin' && (
                  <div>
                    <p className="text-sm text-gray-500 mb-2">Permissions</p>
                    <div className="flex flex-wrap gap-2">
                      {PERM_OPTIONS.map((p) => (
                        <label key={p.value} className="flex items-center gap-2 cursor-pointer">
                          <input type="checkbox" checked={editForm.permissions.includes(p.value)} onChange={() => handleTogglePerm(p.value, true)} />
                          <span>{p.label}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                )}
                <div className="flex gap-2">
                  <button type="submit" className="btn-primary">Save</button>
                  <button type="button" onClick={() => setEditingId(null)} className="btn-secondary">Cancel</button>
                </div>
              </form>
            ) : (
              <div className="flex items-center justify-between">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-semibold">{a.full_name}</span>
                    <span className="text-sm text-gray-500">{a.email}</span>
                    <span className="text-xs bg-amber-100 dark:bg-amber-900/30 text-amber-800 dark:text-amber-200 px-2 py-0.5 rounded">{a.role}</span>
                    {!a.is_active && <span className="text-xs bg-gray-200 dark:bg-gray-600 px-2 py-0.5 rounded">Inactive</span>}
                  </div>
                  {a.permissions?.length > 0 && <p className="text-xs text-gray-400 mt-1">Permissions: {a.permissions.join(', ')}</p>}
                </div>
                {isSuperAdmin && a.id !== currentAdmin?.id && (
                  <div className="flex items-center gap-2">
                    <button onClick={() => openEdit(a)} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-700" title="Edit permissions">
                      <Pencil className="w-4 h-4 text-gray-600 dark:text-gray-400" />
                    </button>
                    <button onClick={() => handleUpdate(a.id, { is_active: !a.is_active })} className={`px-3 py-1 rounded-lg text-sm ${a.is_active ? 'bg-green-100 text-green-700 dark:bg-green-900/30' : 'bg-gray-100 text-gray-500 dark:bg-gray-700'}`}>
                      {a.is_active ? 'Deactivate' : 'Activate'}
                    </button>
                    <button onClick={() => handleDelete(a.id)} className="p-2 rounded-lg hover:bg-red-100 text-red-600 dark:hover:bg-red-900/30"><Trash2 className="w-4 h-4" /></button>
                  </div>
                )}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}
