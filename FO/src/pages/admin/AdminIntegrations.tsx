import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plug, Check, X, Eye, Search, Filter } from 'lucide-react';
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Legend } from 'recharts';
import { adminApi } from '../../services/api';
import ChartCard from '../../components/admin/ChartCard';
import StatusBadge from '../../components/admin/StatusBadge';
import toast from 'react-hot-toast';

const INTEGRATIONS = ['google_sheets', 'zoho', 'salesforce', 'hubspot', 'brevo', 'apollo'];
const INTEGRATION_LABELS: Record<string, string> = { google_sheets: 'Google', zoho: 'Zoho', salesforce: 'Salesforce', hubspot: 'HubSpot', brevo: 'Brevo', apollo: 'Apollo' };

export default function AdminIntegrations() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<'analytics' | 'status' | 'health'>('analytics');
  const [summary, setSummary] = useState<Record<string, { total_events: number; total_records: number; success_count: number; failed_count: number }>>({});
  const [statuses, setStatuses] = useState<{ tenant_id: string; tenant_name: string; connections: Record<string, boolean> }[]>([]);
  const [health, setHealth] = useState<Record<string, { configured: boolean; status: string }>>({});
  const [loading, setLoading] = useState(true);
  const [days, setDays] = useState(30);
  const [statusSearch, setStatusSearch] = useState('');
  const [integrationFilter, setIntegrationFilter] = useState('');

  useEffect(() => {
    setLoading(true);
    const load = activeTab === 'analytics' ? adminApi.getIntegrationSummary(days)
      : activeTab === 'status' ? adminApi.getIntegrationStatus()
      : adminApi.getIntegrationHealth();
    load.then(({ data }) => {
      if (activeTab === 'analytics') setSummary(data);
      else if (activeTab === 'status') setStatuses(data);
      else setHealth(data);
    }).catch(() => toast.error('Failed to load')).finally(() => setLoading(false));
  }, [activeTab, days]);

  const chartData = Object.entries(summary).map(([name, stats]) => ({
    name, success: stats.success_count, failed: stats.failed_count, records: stats.total_records,
  }));

  const filteredStatuses = statuses.filter((s) => {
    if (statusSearch && !s.tenant_name.toLowerCase().includes(statusSearch.toLowerCase())) return false;
    if (integrationFilter) {
      return s.connections[integrationFilter] === true;
    }
    return true;
  });

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Plug className="w-6 h-6" /> Integrations
        </h1>
      </div>

      <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-1">
        {(['analytics', 'status', 'health'] as const).map((tab) => (
          <button key={tab} onClick={() => setActiveTab(tab)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${activeTab === tab ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}>
            {tab.charAt(0).toUpperCase() + tab.slice(1)}
          </button>
        ))}
      </div>

      {/* Tab-specific filters */}
      {activeTab === 'analytics' && (
        <div className="flex items-center gap-3">
          <Filter className="w-4 h-4 text-gray-400" />
          <span className="text-sm text-gray-500">Time range:</span>
          {[7, 14, 30, 60, 90].map((d) => (
            <button key={d} onClick={() => setDays(d)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${days === d ? 'bg-amber-500 text-white border-amber-500' : 'border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800'}`}>
              {d}d
            </button>
          ))}
        </div>
      )}

      {activeTab === 'status' && (
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px] max-w-sm">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input value={statusSearch} onChange={(e) => setStatusSearch(e.target.value)}
              placeholder="Search tenant..."
              className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 focus:border-amber-500 outline-none" />
          </div>
          <div className="flex items-center gap-1.5">
            <Filter className="w-4 h-4 text-gray-400" />
            <select value={integrationFilter} onChange={(e) => setIntegrationFilter(e.target.value)}
              className="px-3 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm outline-none">
              <option value="">All Integrations</option>
              {INTEGRATIONS.map((i) => <option key={i} value={i}>{INTEGRATION_LABELS[i]}</option>)}
            </select>
          </div>
          <span className="text-sm text-gray-400">{filteredStatuses.length} tenant{filteredStatuses.length !== 1 ? 's' : ''}</span>
        </div>
      )}

      {loading ? <div className="flex items-center justify-center h-48"><div className="w-6 h-6 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div> : (
        <>
          {activeTab === 'analytics' && (
            <div className="space-y-6">
              <ChartCard title="Integration Activity" subtitle={`Success vs Failed events (last ${days} days)`}>
                <ResponsiveContainer width="100%" height={300}>
                  <BarChart data={chartData}>
                    <CartesianGrid strokeDasharray="3 3" className="opacity-30" />
                    <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} />
                    <Legend />
                    <Bar dataKey="success" fill="#10b981" radius={[4, 4, 0, 0]} />
                    <Bar dataKey="failed" fill="#ef4444" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </ChartCard>
              <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                {Object.entries(summary).map(([name, stats]) => (
                  <div key={name} className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 shadow-sm">
                    <h4 className="text-sm font-medium capitalize mb-2">{name.replace(/_/g, ' ')}</h4>
                    <div className="text-2xl font-bold text-gray-900 dark:text-white">{stats.total_events}</div>
                    <div className="flex gap-2 mt-1 text-xs">
                      <span className="text-emerald-500">{stats.success_count} ok</span>
                      <span className="text-red-500">{stats.failed_count} fail</span>
                    </div>
                    <div className="w-full h-1 bg-gray-200 dark:bg-gray-700 rounded-full overflow-hidden mt-2">
                      <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${stats.total_events ? (stats.success_count / stats.total_events) * 100 : 0}%` }} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {activeTab === 'status' && (
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm overflow-x-auto">
              <table className="w-full text-sm">
                <thead><tr className="border-b border-gray-200 dark:border-gray-700">
                  <th className="text-left py-3 px-4 font-medium text-gray-500">Tenant</th>
                  {INTEGRATIONS.map((i) => (
                    <th key={i} className="text-center py-3 px-4 font-medium text-gray-500">{INTEGRATION_LABELS[i]}</th>
                  ))}
                  <th className="w-10"></th>
                </tr></thead>
                <tbody>
                  {filteredStatuses.map((s) => (
                    <tr key={s.tenant_id} className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition">
                      <td className="py-3 px-4 font-medium">{s.tenant_name}</td>
                      {INTEGRATIONS.map((k) => (
                        <td key={k} className="text-center py-3 px-4">
                          {s.connections[k] ? <Check className="w-4 h-4 text-emerald-500 mx-auto" /> : <X className="w-4 h-4 text-gray-300 mx-auto" />}
                        </td>
                      ))}
                      <td className="text-center py-3 px-4">
                        <button onClick={() => navigate(`/admin/integrations/${s.tenant_id}`)} className="p-1.5 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg transition" title="View detail">
                          <Eye className="w-4 h-4 text-gray-400" />
                        </button>
                      </td>
                    </tr>
                  ))}
                  {filteredStatuses.length === 0 && <tr><td colSpan={8} className="text-center py-8 text-gray-400">No tenants match</td></tr>}
                </tbody>
              </table>
            </div>
          )}

          {activeTab === 'health' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              {Object.entries(health).map(([name, info]) => (
                <div key={name} className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
                  <div className="flex items-center justify-between">
                    <h4 className="text-lg font-semibold capitalize">{name}</h4>
                    <StatusBadge status={info.status} />
                  </div>
                  <p className="text-sm text-gray-400 mt-2">{info.configured ? 'API key configured' : 'Not configured'}</p>
                </div>
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}
