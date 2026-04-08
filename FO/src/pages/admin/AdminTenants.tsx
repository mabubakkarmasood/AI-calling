import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, Building2, ToggleLeft, ToggleRight, UserCheck, Filter } from 'lucide-react';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import DataTable, { type Column } from '../../components/admin/DataTable';
import toast from 'react-hot-toast';
import { useAdminPlanNames } from '../../hooks/useAdminPlanNames';

interface TenantRow {
  id: string;
  name: string;
  domain: string | null;
  subscription_plan: string;
  is_active: boolean;
  user_count: number;
  calls_this_month: number;
  created_at: string | null;
}

const PLAN_OPTIONS = ['', 'free', 'starter', 'pro', 'enterprise'];
const STATUS_OPTIONS: { label: string; value: boolean | undefined }[] = [
  { label: 'All', value: undefined },
  { label: 'Active', value: true },
  { label: 'Inactive', value: false },
];

export default function AdminTenants() {
  const [tenants, setTenants] = useState<TenantRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [planFilter, setPlanFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState<boolean | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const { plans: adminPlans, getPlanName } = useAdminPlanNames();
  const navigate = useNavigate();
  const pageSize = 50;

  const fetchTenants = (p = page, q = search) => {
    setLoading(true);
    adminApi.listTenants({
      q: q || undefined,
      plan: planFilter || undefined,
      is_active: statusFilter,
      page: p,
      page_size: pageSize,
    })
      .then(({ data }) => { setTenants(data.tenants); setTotal(data.total); })
      .catch(() => toast.error('Failed to load clients'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { setPage(1); fetchTenants(1); }, [planFilter, statusFilter]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    fetchTenants(1, search);
  };

  const handleToggleActive = (tenant: TenantRow) => {
    const action = tenant.is_active ? 'deactivate' : 'activate';
    if (!confirm(`Are you sure you want to ${action} "${tenant.name}"?`)) return;
    adminApi.updateTenant(tenant.id, { is_active: !tenant.is_active })
      .then(() => { toast.success(`Client ${action}d`); fetchTenants(); })
      .catch(() => toast.error(`Failed to ${action}`));
  };

  const handleImpersonate = (tenant: TenantRow) => {
    if (!confirm(`Impersonate "${tenant.name}"? This will open the app as their admin user.`)) return;
    adminApi.impersonateTenant(tenant.id)
      .then(({ data }) => {
        localStorage.setItem('access_token', data.token);
        window.open('/', '_blank');
      })
      .catch((e) => toast.error(e.response?.data?.detail || 'Failed to impersonate'));
  };

  const columns: Column<TenantRow>[] = [
    { key: 'name', header: 'Client', render: (r) => (
      <div>
        <span className="font-medium text-gray-900 dark:text-white">{r.name}</span>
        {r.domain && <span className="block text-xs text-gray-400">{r.domain}</span>}
      </div>
    )},
    { key: 'subscription_plan', header: 'Package', render: (r) => <StatusBadge status={getPlanName(r.subscription_plan)} /> },
    { key: 'is_active', header: 'Status', render: (r) => <StatusBadge status={r.is_active ? 'active' : 'inactive'} /> },
    { key: 'user_count', header: 'Users' },
    { key: 'calls_this_month', header: 'Calls/Mo' },
    { key: 'created_at', header: 'Created', render: (r) => r.created_at ? new Date(r.created_at).toLocaleDateString() : '-' },
    { key: 'actions', header: '', render: (r) => (
      <div className="flex items-center gap-1">
        <button onClick={(e) => { e.stopPropagation(); handleToggleActive(r); }}
          className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800" title={r.is_active ? 'Deactivate' : 'Activate'}>
          {r.is_active ? <ToggleRight className="w-4 h-4 text-emerald-500" /> : <ToggleLeft className="w-4 h-4 text-gray-400" />}
        </button>
        <button onClick={(e) => { e.stopPropagation(); handleImpersonate(r); }}
          className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800" title="Impersonate">
          <UserCheck className="w-4 h-4 text-blue-500" />
        </button>
      </div>
    )},
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Building2 className="w-6 h-6" /> Client Console
        </h1>
        <span className="text-sm text-gray-500">{total} total</span>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <form onSubmit={handleSearch} className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={search} onChange={(e) => setSearch(e.target.value)}
            placeholder="Search name or domain..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 focus:border-amber-500 outline-none" />
        </form>

        <div className="flex items-center gap-1.5">
          <Filter className="w-4 h-4 text-gray-400" />
          <select value={planFilter} onChange={(e) => setPlanFilter(e.target.value)}
            className="px-3 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 outline-none">
            <option value="">All Packages</option>
            {(adminPlans.length > 0 ? adminPlans.map((p) => p.slug) : PLAN_OPTIONS.filter(Boolean)).map((p) => (
              <option key={p} value={p}>{getPlanName(p)}</option>
            ))}
          </select>
        </div>

        <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-0.5">
          {STATUS_OPTIONS.map((opt) => (
            <button key={opt.label} onClick={() => setStatusFilter(opt.value)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${statusFilter === opt.value ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}>
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm">
        <DataTable
          columns={columns} data={tenants} loading={loading}
          page={page} totalPages={Math.ceil(total / pageSize)}
          onPageChange={(p) => { setPage(p); fetchTenants(p); }}
          onRowClick={(r) => navigate(`/admin/tenants/${r.id}`)}
          emptyMessage="No clients found"
        />
      </div>
    </div>
  );
}
