import { useEffect, useState } from 'react';
import { Megaphone, ArrowLeft, Search, Users, TrendingUp, Phone, Calendar } from 'lucide-react';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import toast from 'react-hot-toast';

interface TenantCampaignStat {
  tenant_id: string; tenant_name: string; total_campaigns: number;
  active_campaigns: number; completed_campaigns: number;
  total_calls: number; total_meetings: number;
}

interface CampaignRow {
  id: string; name: string; tenant_id: string; tenant_name: string;
  campaign_type: string; status: string; total_leads: number;
  completed_calls: number; successful_calls: number; meetings_booked: number;
  success_rate: number; is_active: boolean; created_at: string | null;
}

interface CampaignDetail {
  id: string; name: string; description: string | null; tenant_name: string;
  campaign_type: string; status: string; total_leads: number;
  completed_calls: number; successful_calls: number; meetings_booked: number;
  max_calls_per_day: number | null; calls_per_minute: number | null;
  created_at: string | null; started_at: string | null; completed_at: string | null;
  recent_calls: { id: string; status: string; duration: number | null; interest_level: string | null; created_at: string | null }[];
}

type View = 'tenants' | 'campaigns' | 'detail';

export default function AdminCampaigns() {
  const [view, setView] = useState<View>('tenants');
  const [tenantStats, setTenantStats] = useState<TenantCampaignStat[]>([]);
  const [selectedTenant, setSelectedTenant] = useState<TenantCampaignStat | null>(null);
  const [campaigns, setCampaigns] = useState<CampaignRow[]>([]);
  const [selectedCampaign, setSelectedCampaign] = useState<CampaignDetail | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [tenantSearch, setTenantSearch] = useState('');
  const [loadingTenants, setLoadingTenants] = useState(true);
  const [loadingCampaigns, setLoadingCampaigns] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const pageSize = 50;

  useEffect(() => {
    adminApi.getCampaignsByTenant()
      .then(({ data }) => setTenantStats(data))
      .catch(() => toast.error('Failed to load'))
      .finally(() => setLoadingTenants(false));
  }, []);

  const loadCampaigns = (tenantId: string, p = 1) => {
    setLoadingCampaigns(true);
    adminApi.listCampaigns({
      tenant_id: tenantId,
      status: statusFilter || undefined,
      q: search || undefined,
      page: p, page_size: pageSize,
    })
      .then(({ data }) => { setCampaigns(data.campaigns); setTotal(data.total); })
      .catch(() => toast.error('Failed to load campaigns'))
      .finally(() => setLoadingCampaigns(false));
  };

  const openCampaign = (id: string) => {
    setLoadingDetail(true);
    setView('detail');
    adminApi.getCampaignDetail(id)
      .then(({ data }) => setSelectedCampaign(data))
      .catch(() => toast.error('Failed to load campaign'))
      .finally(() => setLoadingDetail(false));
  };

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setSearch(searchInput.trim());
    if (selectedTenant) loadCampaigns(selectedTenant.tenant_id, 1);
  };

  useEffect(() => {
    if (view === 'campaigns' && selectedTenant) loadCampaigns(selectedTenant.tenant_id);
  }, [statusFilter, search]);

  const filteredTenants = tenantStats.filter(t =>
    !tenantSearch || t.tenant_name.toLowerCase().includes(tenantSearch.toLowerCase())
  );

  const STATUSES = ['', 'draft', 'active', 'paused', 'completed', 'cancelled'];

  if (view === 'tenants') {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <Megaphone className="w-6 h-6" /> Campaigns by Tenant
          </h1>
          <span className="text-sm text-gray-500">{filteredTenants.length} tenants</span>
        </div>

        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={tenantSearch} onChange={(e) => setTenantSearch(e.target.value)} placeholder="Search tenants..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 outline-none" />
        </div>

        {loadingTenants ? (
          <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
        ) : (
          <div className="grid gap-3">
            {filteredTenants.map((t) => (
              <button key={t.tenant_id} onClick={() => { setSelectedTenant(t); setView('campaigns'); loadCampaigns(t.tenant_id); }}
                className="w-full text-left bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-5 shadow-sm hover:border-amber-300 dark:hover:border-amber-600 hover:shadow-md transition">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-amber-500 to-orange-600 flex items-center justify-center">
                      <Users className="w-4 h-4 text-white" />
                    </div>
                    <div>
                      <p className="font-semibold text-gray-900 dark:text-white">{t.tenant_name}</p>
                      <p className="text-xs text-gray-400">{t.total_calls.toLocaleString()} calls &middot; {t.total_meetings} meetings booked</p>
                    </div>
                  </div>
                  <div className="flex gap-3 text-center">
                    <div><p className="text-xl font-bold text-gray-900 dark:text-white">{t.total_campaigns}</p><p className="text-xs text-gray-400">Total</p></div>
                    <div><p className="text-xl font-bold text-emerald-600">{t.active_campaigns}</p><p className="text-xs text-gray-400">Active</p></div>
                    <div><p className="text-xl font-bold text-gray-400">{t.completed_campaigns}</p><p className="text-xs text-gray-400">Done</p></div>
                  </div>
                </div>
              </button>
            ))}
            {filteredTenants.length === 0 && <p className="text-center py-8 text-gray-400">No campaign data found</p>}
          </div>
        )}
      </div>
    );
  }

  if (view === 'campaigns') {
    return (
      <div className="space-y-6">
        <div className="flex items-center gap-4">
          <button onClick={() => setView('tenants')} className="p-2 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-xl transition"><ArrowLeft className="w-5 h-5" /></button>
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
              <Megaphone className="w-5 h-5" /> {selectedTenant?.tenant_name}
            </h1>
            <p className="text-sm text-gray-400">Click a campaign to see full details</p>
          </div>
          <span className="ml-auto text-sm text-gray-500">{total} campaigns</span>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <form onSubmit={handleSearch} className="relative max-w-sm flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input value={searchInput} onChange={(e) => setSearchInput(e.target.value)} placeholder="Search campaigns..."
              className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 outline-none" />
          </form>
          <div className="flex gap-1.5">
            {STATUSES.map((s) => (
              <button key={s} onClick={() => { setStatusFilter(s); if (selectedTenant) loadCampaigns(selectedTenant.tenant_id, 1); }}
                className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${statusFilter === s ? 'bg-amber-500 text-white border-amber-500' : 'border-gray-200 dark:border-gray-700 text-gray-500'}`}>
                {s || 'All'}
              </button>
            ))}
          </div>
        </div>

        {loadingCampaigns ? (
          <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
        ) : (
          <div className="grid gap-3">
            {campaigns.map((c) => (
              <button key={c.id} onClick={() => openCampaign(c.id)}
                className="w-full text-left bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-5 shadow-sm hover:border-amber-300 dark:hover:border-amber-600 hover:shadow-md transition">
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    <p className="font-semibold text-gray-900 dark:text-white">{c.name}</p>
                    <StatusBadge status={c.status} />
                    <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 dark:bg-gray-700 text-gray-500 capitalize">{c.campaign_type.replace('_', ' ')}</span>
                  </div>
                  <p className="text-sm text-gray-400">{c.created_at ? new Date(c.created_at).toLocaleDateString() : '-'}</p>
                </div>
                <div className="grid grid-cols-4 gap-3">
                  <div className="text-center p-2 rounded-lg bg-gray-50 dark:bg-gray-900/30">
                    <p className="text-lg font-bold text-gray-900 dark:text-white">{c.total_leads}</p><p className="text-xs text-gray-400">Leads</p>
                  </div>
                  <div className="text-center p-2 rounded-lg bg-blue-50 dark:bg-blue-900/20">
                    <p className="text-lg font-bold text-blue-600">{c.completed_calls}</p><p className="text-xs text-gray-400">Calls</p>
                  </div>
                  <div className="text-center p-2 rounded-lg bg-emerald-50 dark:bg-emerald-900/20">
                    <p className={`text-lg font-bold ${c.success_rate > 50 ? 'text-emerald-600' : c.success_rate > 20 ? 'text-amber-500' : 'text-gray-400'}`}>{c.success_rate}%</p><p className="text-xs text-gray-400">Success</p>
                  </div>
                  <div className="text-center p-2 rounded-lg bg-amber-50 dark:bg-amber-900/20">
                    <p className="text-lg font-bold text-amber-600">{c.meetings_booked}</p><p className="text-xs text-gray-400">Meetings</p>
                  </div>
                </div>
              </button>
            ))}
            {campaigns.length === 0 && <p className="text-center py-8 text-gray-400">No campaigns found</p>}
          </div>
        )}
      </div>
    );
  }

  // Campaign detail view
  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <button onClick={() => setView('campaigns')} className="p-2 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-xl transition"><ArrowLeft className="w-5 h-5" /></button>
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{selectedCampaign?.name || 'Campaign Detail'}</h1>
          <p className="text-sm text-gray-400">{selectedCampaign?.tenant_name}</p>
        </div>
        {selectedCampaign && <StatusBadge status={selectedCampaign.status} />}
      </div>

      {loadingDetail ? (
        <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
      ) : selectedCampaign && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 text-center shadow-sm">
              <p className="text-2xl font-bold text-gray-900 dark:text-white">{selectedCampaign.total_leads}</p><p className="text-sm text-gray-400">Total Leads</p>
            </div>
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 text-center shadow-sm">
              <p className="text-2xl font-bold text-blue-600">{selectedCampaign.completed_calls}</p><p className="text-sm text-gray-400">Calls Made</p>
            </div>
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 text-center shadow-sm">
              <p className="text-2xl font-bold text-emerald-600">{selectedCampaign.successful_calls}</p><p className="text-sm text-gray-400">Successful</p>
            </div>
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 text-center shadow-sm">
              <p className="text-2xl font-bold text-amber-600">{selectedCampaign.meetings_booked}</p><p className="text-sm text-gray-400">Meetings Booked</p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-5 shadow-sm">
              <h3 className="font-semibold text-gray-900 dark:text-white mb-3">Campaign Info</h3>
              <dl className="space-y-2 text-sm">
                <div className="flex justify-between"><dt className="text-gray-400">Type</dt><dd className="capitalize">{selectedCampaign.campaign_type.replace('_', ' ')}</dd></div>
                <div className="flex justify-between"><dt className="text-gray-400">Status</dt><dd><StatusBadge status={selectedCampaign.status} /></dd></div>
                <div className="flex justify-between"><dt className="text-gray-400">Max calls/day</dt><dd>{selectedCampaign.max_calls_per_day ?? '—'}</dd></div>
                <div className="flex justify-between"><dt className="text-gray-400">Calls/minute</dt><dd>{selectedCampaign.calls_per_minute ?? '—'}</dd></div>
                <div className="flex justify-between"><dt className="text-gray-400">Created</dt><dd>{selectedCampaign.created_at ? new Date(selectedCampaign.created_at).toLocaleDateString() : '-'}</dd></div>
                <div className="flex justify-between"><dt className="text-gray-400">Started</dt><dd>{selectedCampaign.started_at ? new Date(selectedCampaign.started_at).toLocaleDateString() : '-'}</dd></div>
                <div className="flex justify-between"><dt className="text-gray-400">Completed</dt><dd>{selectedCampaign.completed_at ? new Date(selectedCampaign.completed_at).toLocaleDateString() : '-'}</dd></div>
              </dl>
            </div>
            {selectedCampaign.description && (
              <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-5 shadow-sm">
                <h3 className="font-semibold text-gray-900 dark:text-white mb-2">Description</h3>
                <p className="text-sm text-gray-600 dark:text-gray-400">{selectedCampaign.description}</p>
              </div>
            )}
          </div>

          {selectedCampaign.recent_calls.length > 0 && (
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm">
              <div className="p-4 border-b border-gray-200 dark:border-gray-700 flex items-center gap-2">
                <Phone className="w-4 h-4 text-gray-400" />
                <h3 className="font-semibold text-gray-900 dark:text-white">Recent Calls</h3>
              </div>
              <table className="w-full text-sm">
                <thead><tr className="border-b border-gray-100 dark:border-gray-800">
                  <th className="text-left py-2 px-4 text-xs font-medium text-gray-400">Status</th>
                  <th className="text-left py-2 px-4 text-xs font-medium text-gray-400">Duration</th>
                  <th className="text-left py-2 px-4 text-xs font-medium text-gray-400">Interest</th>
                  <th className="text-left py-2 px-4 text-xs font-medium text-gray-400">Time</th>
                </tr></thead>
                <tbody>
                  {selectedCampaign.recent_calls.map((rc) => (
                    <tr key={rc.id} className="border-b border-gray-100 dark:border-gray-800">
                      <td className="py-2 px-4"><StatusBadge status={rc.status} /></td>
                      <td className="py-2 px-4 text-gray-600 dark:text-gray-400">{rc.duration ? `${Math.floor(rc.duration / 60)}:${String(rc.duration % 60).padStart(2, '0')}` : '-'}</td>
                      <td className="py-2 px-4">{rc.interest_level ? <StatusBadge status={rc.interest_level} /> : '-'}</td>
                      <td className="py-2 px-4 text-xs text-gray-400">{rc.created_at ? new Date(rc.created_at).toLocaleString() : '-'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
