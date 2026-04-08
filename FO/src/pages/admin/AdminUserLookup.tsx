import { useEffect, useState } from 'react';
import { Search, Users, ChevronDown, ChevronUp, Phone, FileText, BarChart3, Activity, Filter } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';
import { useAdminPlanNames } from '../../hooks/useAdminPlanNames';

interface UsageData {
  usage_this_month: { calls: number; documents: number; tokens: number };
  plan_limits: { max_calls_per_month: number; max_documents: number };
  totals: { calls_all_time: number; documents_all_time: number; leads: number; campaigns: number };
  last_call_at: string | null;
  calls_remaining: number | null;
  documents_remaining: number | null;
}

interface UserRow {
  user: { id: string; email: string; full_name: string; role: string; is_active: boolean; email_verified: boolean; created_at: string | null };
  tenant: { id: string; name: string; subscription_plan: string; stripe_customer_id?: string } | null;
  usage?: UsageData | null;
}

function UsageCard({ row }: { row: UserRow }) {
  const u = row.usage;
  if (!u) return null;

  const callsUsed = u.usage_this_month.calls;
  const docsUsed = u.usage_this_month.documents;
  const maxCalls = u.plan_limits.max_calls_per_month;
  const maxDocs = u.plan_limits.max_documents;
  const callsPct = maxCalls > 0 ? Math.min(100, (callsUsed / maxCalls) * 100) : 0;
  const docsPct = maxDocs > 0 ? Math.min(100, (docsUsed / maxDocs) * 100) : 0;

  return (
    <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
      <div className="p-3 rounded-lg bg-blue-50 dark:bg-blue-900/20">
        <div className="flex items-center gap-1.5 text-blue-600 dark:text-blue-400">
          <Phone className="w-4 h-4" />
          <span className="font-medium">Calls this month</span>
        </div>
        <p className="mt-1 font-bold text-gray-900 dark:text-white">
          {callsUsed} {maxCalls > 0 ? `/ ${maxCalls}` : ''}
        </p>
        {maxCalls > 0 && (
          <div className="mt-1 h-1.5 bg-blue-200 dark:bg-blue-800 rounded-full overflow-hidden">
            <div className={`h-full rounded-full ${callsPct >= 90 ? 'bg-red-500' : callsPct >= 70 ? 'bg-amber-500' : 'bg-blue-500'}`} style={{ width: `${callsPct}%` }} />
          </div>
        )}
      </div>
      <div className="p-3 rounded-lg bg-emerald-50 dark:bg-emerald-900/20">
        <div className="flex items-center gap-1.5 text-emerald-600 dark:text-emerald-400">
          <FileText className="w-4 h-4" />
          <span className="font-medium">Docs this month</span>
        </div>
        <p className="mt-1 font-bold text-gray-900 dark:text-white">
          {docsUsed} {maxDocs > 0 ? `/ ${maxDocs}` : ''}
        </p>
        {maxDocs > 0 && (
          <div className="mt-1 h-1.5 bg-emerald-200 dark:bg-emerald-800 rounded-full overflow-hidden">
            <div className={`h-full rounded-full ${docsPct >= 90 ? 'bg-red-500' : docsPct >= 70 ? 'bg-amber-500' : 'bg-emerald-500'}`} style={{ width: `${docsPct}%` }} />
          </div>
        )}
      </div>
      <div className="p-3 rounded-lg bg-gray-50 dark:bg-gray-800/50">
        <div className="flex items-center gap-1.5 text-gray-600 dark:text-gray-400">
          <BarChart3 className="w-4 h-4" />
          <span className="font-medium">All-time totals</span>
        </div>
        <p className="mt-1 text-gray-900 dark:text-white">{u.totals.calls_all_time} calls &middot; {u.totals.documents_all_time} docs</p>
        <p className="text-xs text-gray-500 mt-0.5">{u.totals.leads} leads &middot; {u.totals.campaigns} campaigns</p>
      </div>
      <div className="p-3 rounded-lg bg-amber-50 dark:bg-amber-900/20">
        <div className="flex items-center gap-1.5 text-amber-600 dark:text-amber-400">
          <Activity className="w-4 h-4" />
          <span className="font-medium">Last activity</span>
        </div>
        <p className="mt-1 text-gray-900 dark:text-white">{u.last_call_at ? new Date(u.last_call_at).toLocaleDateString() : 'No calls yet'}</p>
      </div>
    </div>
  );
}

const ROLE_OPTIONS = ['', 'admin', 'member', 'viewer'];

export default function AdminUserLookup() {
  const [q, setQ] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState<boolean | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const [users, setUsers] = useState<UserRow[]>([]);
  const { getPlanName } = useAdminPlanNames();
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize] = useState(50);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const loadUsers = () => {
    setLoading(true);
    adminApi
      .listUsers({
        q: q || undefined,
        role: roleFilter || undefined,
        is_active: statusFilter,
        page,
        page_size: pageSize,
      })
      .then(({ data }) => { setUsers(data.users); setTotal(data.total); })
      .catch(() => toast.error('Failed to load users'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { loadUsers(); }, [page, q, roleFilter, statusFilter]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setQ(searchInput.trim());
    setPage(1);
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Users className="w-6 h-6" /> User Lookup
        </h1>
        <span className="text-sm text-gray-500">{total} user{total !== 1 ? 's' : ''} {q ? '(filtered)' : ''}</span>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <form onSubmit={handleSearch} className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={searchInput} onChange={(e) => setSearchInput(e.target.value)}
            placeholder="Search by email or name..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 focus:border-amber-500 outline-none" />
        </form>

        <div className="flex items-center gap-1.5">
          <Filter className="w-4 h-4 text-gray-400" />
          <select value={roleFilter} onChange={(e) => { setRoleFilter(e.target.value); setPage(1); }}
            className="px-3 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 outline-none">
            <option value="">All Roles</option>
            {ROLE_OPTIONS.filter(Boolean).map((r) => (
              <option key={r} value={r}>{r.charAt(0).toUpperCase() + r.slice(1)}</option>
            ))}
          </select>
        </div>

        <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-0.5">
          {([
            { label: 'All', value: undefined },
            { label: 'Active', value: true },
            { label: 'Inactive', value: false },
          ] as const).map((opt) => (
            <button key={opt.label} onClick={() => { setStatusFilter(opt.value as boolean | undefined); setPage(1); }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${statusFilter === opt.value ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}>
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      <div className="rounded-2xl border border-gray-200/60 dark:border-gray-700/60 overflow-hidden bg-white dark:bg-gray-800/80 shadow-sm">
        {loading ? (
          <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
        ) : users.length === 0 ? (
          <div className="py-12 text-center text-gray-500">No users found</div>
        ) : (
          <div className="divide-y divide-gray-200 dark:divide-gray-700">
            {users.map((row) => (
              <div key={row.user.id}>
                <button onClick={() => setExpandedId((prev) => (prev === row.user.id ? null : row.user.id))}
                  className="w-full px-4 py-3 flex items-center justify-between text-left hover:bg-gray-50 dark:hover:bg-gray-700/50 transition">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-full bg-amber-100 dark:bg-amber-900/40 flex items-center justify-center text-amber-600 dark:text-amber-400 font-medium text-sm">
                      {row.user.full_name?.[0]?.toUpperCase() || row.user.email?.[0]?.toUpperCase() || '?'}
                    </div>
                    <div>
                      <p className="font-medium text-gray-900 dark:text-white">{row.user.full_name || '-'}</p>
                      <p className="text-sm text-gray-500">{row.user.email}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {row.usage && (
                      <span className="text-xs text-gray-500 hidden md:inline">{row.usage.usage_this_month.calls} calls &middot; {row.usage.usage_this_month.documents} docs</span>
                    )}
                    <span className="text-xs px-2 py-0.5 rounded-full bg-violet-100 dark:bg-violet-900/30 text-violet-600 dark:text-violet-400 capitalize">{row.user.role}</span>
                    <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 dark:bg-gray-700 text-gray-500">{getPlanName(row.tenant?.subscription_plan || 'free')}</span>
                    <span className={`text-xs px-2 py-0.5 rounded-full ${row.user.is_active ? 'bg-green-100 text-green-700 dark:bg-green-900/30' : 'bg-gray-100 text-gray-500'}`}>
                      {row.user.is_active ? 'Active' : 'Inactive'}
                    </span>
                    {expandedId === row.user.id ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}
                  </div>
                </button>
                {expandedId === row.user.id && (
                  <div className="px-4 pb-4 border-t border-gray-100 dark:border-gray-700">
                    <div className="mt-3"><UsageCard row={row} /></div>
                    <dl className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm mt-3 text-gray-500">
                      <div><dt className="text-xs text-gray-400">User ID</dt><dd className="font-mono text-xs truncate" title={row.user.id}>{row.user.id}</dd></div>
                      <div><dt className="text-xs text-gray-400">Company</dt><dd>{row.tenant?.name || '-'}</dd></div>
                      <div><dt className="text-xs text-gray-400">Joined</dt><dd>{row.user.created_at ? new Date(row.user.created_at).toLocaleString() : '-'}</dd></div>
                    </dl>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
        {total > pageSize && (
          <div className="flex items-center justify-between px-4 py-3 border-t border-gray-200 dark:border-gray-700">
            <span className="text-sm text-gray-500">Page {page} of {Math.ceil(total / pageSize)}</span>
            <div className="flex gap-2">
              <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={page <= 1} className="px-3 py-1 rounded-lg border text-sm disabled:opacity-30">Prev</button>
              <button onClick={() => setPage((p) => p + 1)} disabled={page >= Math.ceil(total / pageSize)} className="px-3 py-1 rounded-lg border text-sm disabled:opacity-30">Next</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
