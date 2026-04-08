import { useEffect, useState, Fragment } from 'react';
import { Phone, PhoneIncoming, PhoneOutgoing, ChevronDown, ChevronUp, ArrowLeft, Search, Calendar, Users, Clock } from 'lucide-react';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import toast from 'react-hot-toast';

interface TenantCallStat {
  tenant_id: string;
  tenant_name: string;
  outbound_count: number;
  inbound_count: number;
  completed_count: number;
  failed_count: number;
  total_calls: number;
  total_duration_sec: number;
}

interface CallRow {
  id: string; tenant_id: string; tenant_name: string; lead_name: string;
  lead_phone: string | null; direction: string; caller_number: string | null;
  status: string; call_type: string; duration: number | null; cost: number | null;
  interest_level: string | null; created_at: string | null;
}

interface CallDetail {
  transcript: string | null; summary: string | null; recording_url: string | null;
  ai_notes: any; client_response: string | null;
}

const STATUSES = ['', 'initiated', 'ringing', 'in_progress', 'completed', 'failed', 'no_answer', 'busy', 'voicemail'];

type View = 'tenants' | 'calls';

export default function AdminCalls() {
  const [view, setView] = useState<View>('tenants');
  const [tenantStats, setTenantStats] = useState<TenantCallStat[]>([]);
  const [selectedTenant, setSelectedTenant] = useState<TenantCallStat | null>(null);
  const [selectedDirection, setSelectedDirection] = useState<string>('');
  const [calls, setCalls] = useState<CallRow[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [loadingTenants, setLoadingTenants] = useState(true);
  const [loadingCalls, setLoadingCalls] = useState(false);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<CallDetail | null>(null);
  const [tenantSearch, setTenantSearch] = useState('');
  const pageSize = 50;

  useEffect(() => {
    adminApi.getCallsByTenant()
      .then(({ data }) => setTenantStats(data))
      .catch(() => toast.error('Failed to load'))
      .finally(() => setLoadingTenants(false));
  }, []);

  const loadCalls = (tenantId: string, direction: string, p = 1) => {
    setLoadingCalls(true);
    adminApi.listCalls({
      tenant_id: tenantId,
      direction: direction || undefined,
      status: statusFilter || undefined,
      q: search || undefined,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      page: p, page_size: pageSize,
    })
      .then(({ data }) => { setCalls(data.calls); setTotal(data.total); })
      .catch(() => toast.error('Failed to load calls'))
      .finally(() => setLoadingCalls(false));
  };

  const openTenantCalls = (tenant: TenantCallStat, direction: string) => {
    setSelectedTenant(tenant);
    setSelectedDirection(direction);
    setView('calls');
    setPage(1);
    setExpandedId(null);
    loadCalls(tenant.tenant_id, direction);
  };

  useEffect(() => {
    if (view === 'calls' && selectedTenant) {
      loadCalls(selectedTenant.tenant_id, selectedDirection);
    }
  }, [statusFilter, search, dateFrom, dateTo]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setSearch(searchInput.trim());
  };

  const toggleExpand = (id: string) => {
    if (expandedId === id) { setExpandedId(null); setDetail(null); return; }
    setExpandedId(id);
    adminApi.getCallDetail(id).then(({ data }) => setDetail(data)).catch(() => toast.error('Failed to load detail'));
  };

  const fmtDuration = (sec: number) => `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
  const fmtMins = (sec: number) => `${Math.round(sec / 60)}m`;

  const filteredTenants = tenantStats.filter(t =>
    !tenantSearch || t.tenant_name.toLowerCase().includes(tenantSearch.toLowerCase())
  );

  if (view === 'tenants') {
    return (
      <div className="space-y-6">
        <div className="flex items-center justify-between">
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <Phone className="w-6 h-6" /> Calls by Tenant
          </h1>
          <span className="text-sm text-gray-500">{filteredTenants.length} tenants</span>
        </div>

        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={tenantSearch} onChange={(e) => setTenantSearch(e.target.value)}
            placeholder="Search tenants..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 outline-none" />
        </div>

        {loadingTenants ? (
          <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
        ) : (
          <div className="grid gap-3">
            {filteredTenants.map((t) => (
              <div key={t.tenant_id} className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-5 shadow-sm">
                <div className="flex items-center justify-between mb-4">
                  <div className="flex items-center gap-3">
                    <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-amber-500 to-orange-600 flex items-center justify-center">
                      <Users className="w-4 h-4 text-white" />
                    </div>
                    <div>
                      <p className="font-semibold text-gray-900 dark:text-white">{t.tenant_name}</p>
                      <p className="text-xs text-gray-400">{t.total_calls} total &middot; {fmtMins(t.total_duration_sec)} total duration</p>
                    </div>
                  </div>
                  <div className="flex gap-2 text-xs">
                    <span className="px-2 py-0.5 rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400">{t.completed_count} done</span>
                    {t.failed_count > 0 && <span className="px-2 py-0.5 rounded-full bg-red-100 dark:bg-red-900/30 text-red-600">{t.failed_count} failed</span>}
                  </div>
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <button onClick={() => openTenantCalls(t, 'outbound')}
                    className="flex items-center justify-between p-3 rounded-xl border-2 border-purple-200 dark:border-purple-800 bg-purple-50 dark:bg-purple-900/20 hover:border-purple-400 transition group">
                    <div className="flex items-center gap-2">
                      <PhoneOutgoing className="w-4 h-4 text-purple-600" />
                      <span className="text-sm font-medium text-purple-700 dark:text-purple-300">Outbound</span>
                    </div>
                    <span className="text-2xl font-bold text-purple-700 dark:text-purple-300">{t.outbound_count}</span>
                  </button>
                  <button onClick={() => openTenantCalls(t, 'inbound')}
                    className="flex items-center justify-between p-3 rounded-xl border-2 border-blue-200 dark:border-blue-800 bg-blue-50 dark:bg-blue-900/20 hover:border-blue-400 transition group">
                    <div className="flex items-center gap-2">
                      <PhoneIncoming className="w-4 h-4 text-blue-600" />
                      <span className="text-sm font-medium text-blue-700 dark:text-blue-300">Inbound</span>
                    </div>
                    <span className="text-2xl font-bold text-blue-700 dark:text-blue-300">{t.inbound_count}</span>
                  </button>
                </div>
              </div>
            ))}
            {filteredTenants.length === 0 && <p className="text-center py-8 text-gray-400">No call data found</p>}
          </div>
        )}
      </div>
    );
  }

  // Calls drill-down view
  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <button onClick={() => setView('tenants')} className="p-2 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-xl transition"><ArrowLeft className="w-5 h-5" /></button>
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            {selectedDirection === 'inbound' ? <PhoneIncoming className="w-5 h-5 text-blue-500" /> : <PhoneOutgoing className="w-5 h-5 text-purple-500" />}
            {selectedTenant?.tenant_name} — {selectedDirection === 'inbound' ? 'Inbound' : 'Outbound'} Calls
          </h1>
          <p className="text-sm text-gray-400">Click a row to see summary &amp; transcript</p>
        </div>
        <span className="ml-auto text-sm text-gray-500">{total} calls</span>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <form onSubmit={handleSearch} className="relative max-w-sm flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={searchInput} onChange={(e) => setSearchInput(e.target.value)} placeholder="Search lead..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 outline-none" />
        </form>
        <div className="flex items-center gap-1.5">
          <Calendar className="w-4 h-4 text-gray-400" />
          <input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} className="px-3 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs outline-none" />
          <span className="text-gray-400 text-xs">to</span>
          <input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} className="px-3 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-xs outline-none" />
        </div>
      </div>

      <div className="flex gap-2 flex-wrap">
        {STATUSES.map((s) => (
          <button key={s} onClick={() => { setStatusFilter(s); setPage(1); if (selectedTenant) loadCalls(selectedTenant.tenant_id, selectedDirection, 1); }}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${statusFilter === s ? 'bg-amber-500 text-white border-amber-500' : 'border-gray-200 dark:border-gray-700 text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-800'}`}>
            {s || 'All'}
          </button>
        ))}
      </div>

      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm">
        {loadingCalls ? (
          <div className="flex items-center justify-center h-48"><div className="w-6 h-6 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
        ) : (
          <table className="w-full text-sm">
            <thead><tr className="border-b border-gray-200 dark:border-gray-700">
              <th className="text-left py-3 px-4 font-medium text-gray-500">Lead / Caller</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Status</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Duration</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Interest</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Time</th>
              <th className="w-8"></th>
            </tr></thead>
            <tbody>
              {calls.map((c) => (
                <Fragment key={c.id}>
                  <tr onClick={() => toggleExpand(c.id)} className="border-b border-gray-100 dark:border-gray-800 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-800/50">
                    <td className="py-3 px-4">
                      <p className="font-medium">{c.lead_name}</p>
                      <p className="text-xs text-gray-400">{c.direction === 'inbound' ? c.caller_number : c.lead_phone}</p>
                    </td>
                    <td className="py-3 px-4"><StatusBadge status={c.status} /></td>
                    <td className="py-3 px-4 flex items-center gap-1 text-gray-600 dark:text-gray-400">
                      <Clock className="w-3 h-3" />
                      {c.duration ? fmtDuration(c.duration) : '-'}
                    </td>
                    <td className="py-3 px-4">{c.interest_level ? <StatusBadge status={c.interest_level} /> : '-'}</td>
                    <td className="py-3 px-4 text-gray-400 text-xs">{c.created_at ? new Date(c.created_at).toLocaleString() : '-'}</td>
                    <td className="py-3 px-4">{expandedId === c.id ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}</td>
                  </tr>
                  {expandedId === c.id && (
                    <tr>
                      <td colSpan={6} className="px-4 py-4 bg-gray-50 dark:bg-gray-900/50">
                        {detail ? (
                          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                            {detail.summary && <div className="p-3 bg-white dark:bg-gray-800 rounded-xl"><h4 className="text-xs font-semibold text-gray-500 mb-1">AI Summary</h4><p className="text-sm">{detail.summary}</p></div>}
                            {detail.client_response && <div className="p-3 bg-white dark:bg-gray-800 rounded-xl"><h4 className="text-xs font-semibold text-gray-500 mb-1">Client Response</h4><p className="text-sm">{detail.client_response}</p></div>}
                            {detail.transcript && <div className="col-span-2 p-3 bg-white dark:bg-gray-800 rounded-xl"><h4 className="text-xs font-semibold text-gray-500 mb-1">Transcript</h4><pre className="text-xs whitespace-pre-wrap max-h-48 overflow-y-auto">{detail.transcript}</pre></div>}
                            {detail.recording_url && <div><a href={detail.recording_url} target="_blank" className="text-sm text-blue-500 hover:underline">🎙 Listen to recording</a></div>}
                          </div>
                        ) : <div className="flex justify-center py-4"><div className="w-5 h-5 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>}
                      </td>
                    </tr>
                  )}
                </Fragment>
              ))}
              {calls.length === 0 && <tr><td colSpan={6} className="text-center py-8 text-gray-400">No calls found</td></tr>}
            </tbody>
          </table>
        )}
        {Math.ceil(total / pageSize) > 1 && (
          <div className="flex justify-between items-center p-4 border-t border-gray-200 dark:border-gray-700">
            <span className="text-sm text-gray-500">Page {page} of {Math.ceil(total / pageSize)}</span>
            <div className="flex gap-2">
              <button onClick={() => { const p = page - 1; setPage(p); if (selectedTenant) loadCalls(selectedTenant.tenant_id, selectedDirection, p); }} disabled={page <= 1} className="px-3 py-1 rounded-lg border text-sm disabled:opacity-30">Prev</button>
              <button onClick={() => { const p = page + 1; setPage(p); if (selectedTenant) loadCalls(selectedTenant.tenant_id, selectedDirection, p); }} disabled={page >= Math.ceil(total / pageSize)} className="px-3 py-1 rounded-lg border text-sm disabled:opacity-30">Next</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
