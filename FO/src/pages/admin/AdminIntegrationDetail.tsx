import { useEffect, useState } from 'react';
import { useParams, Link } from 'react-router-dom';
import {
  ArrowLeft, Plug, Check, X, AlertTriangle, Activity, Clock,
  TrendingUp, BarChart3,
} from 'lucide-react';
import { AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import ChartCard from '../../components/admin/ChartCard';
import toast from 'react-hot-toast';

interface IntDetail {
  tenant: { id: string; name: string; is_active: boolean; whatsapp_enabled: boolean; inbound_enabled: boolean; email_provider: string | null };
  connections: Record<string, boolean>;
  integrations: {
    name: string; connected: boolean; total_events: number; success_count: number;
    failed_count: number; success_rate: number; total_records: number;
    last_activity: string | null; last_error: string | null; last_error_at: string | null;
  }[];
  recent_activity: {
    id: string; integration: string; action: string; status: string;
    record_count: number; details: string | null; created_at: string | null;
  }[];
  daily_trend: { date: string; total: number; success: number; failed: number }[];
}

export default function AdminIntegrationDetail() {
  const { id } = useParams<{ id: string }>();
  const [data, setData] = useState<IntDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!id) return;
    adminApi.getTenantIntegrations(id)
      .then(({ data }) => setData(data))
      .catch(() => toast.error('Failed to load integration detail'))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <div className="flex items-center justify-center h-64"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;
  if (!data) return <div className="text-center py-12 text-gray-500">Not found</div>;

  const { tenant, connections, integrations, recent_activity, daily_trend } = data;
  const connectedCount = Object.values(connections).filter(Boolean).length;
  const totalEvents = integrations.reduce((s, i) => s + i.total_events, 0);
  const totalFailed = integrations.reduce((s, i) => s + i.failed_count, 0);

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <Link to="/admin/integrations" className="p-2 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-xl transition">
          <ArrowLeft className="w-5 h-5" />
        </Link>
        <div className="flex-1">
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{tenant.name}</h1>
          <p className="text-sm text-gray-500">Integration Overview &middot; Last 30 days</p>
        </div>
        <StatusBadge status={tenant.is_active ? 'active' : 'inactive'} />
      </div>

      {/* Summary Stats */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 shadow-sm text-center">
          <Plug className="w-5 h-5 text-indigo-500 mx-auto mb-1" />
          <p className="text-2xl font-bold">{connectedCount}</p>
          <p className="text-xs text-gray-400">Connected</p>
        </div>
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 shadow-sm text-center">
          <Activity className="w-5 h-5 text-blue-500 mx-auto mb-1" />
          <p className="text-2xl font-bold">{totalEvents.toLocaleString()}</p>
          <p className="text-xs text-gray-400">Total Events</p>
        </div>
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 shadow-sm text-center">
          <AlertTriangle className={`w-5 h-5 mx-auto mb-1 ${totalFailed > 0 ? 'text-red-500' : 'text-gray-300'}`} />
          <p className={`text-2xl font-bold ${totalFailed > 0 ? 'text-red-500' : ''}`}>{totalFailed}</p>
          <p className="text-xs text-gray-400">Failures</p>
        </div>
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 shadow-sm text-center">
          <TrendingUp className="w-5 h-5 text-emerald-500 mx-auto mb-1" />
          <p className="text-2xl font-bold">{totalEvents > 0 ? Math.round(((totalEvents - totalFailed) / totalEvents) * 100) : 100}%</p>
          <p className="text-xs text-gray-400">Success Rate</p>
        </div>
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 shadow-sm text-center">
          <BarChart3 className="w-5 h-5 text-amber-500 mx-auto mb-1" />
          <p className="text-2xl font-bold">{integrations.reduce((s, i) => s + i.total_records, 0).toLocaleString()}</p>
          <p className="text-xs text-gray-400">Records Synced</p>
        </div>
      </div>

      {/* Feature Flags */}
      <div className="flex flex-wrap gap-2">
        {tenant.whatsapp_enabled && <span className="px-3 py-1 bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-400 rounded-full text-xs font-medium">WhatsApp Enabled</span>}
        {tenant.inbound_enabled && <span className="px-3 py-1 bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-400 rounded-full text-xs font-medium">Inbound Calls</span>}
        {tenant.email_provider && <span className="px-3 py-1 bg-purple-100 dark:bg-purple-900/30 text-purple-700 dark:text-purple-400 rounded-full text-xs font-medium">Email: {tenant.email_provider}</span>}
      </div>

      {/* Per-Integration Cards */}
      <div>
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white mb-3">Integration Breakdown</h2>
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
          {integrations.map((integ) => (
            <div key={integ.name} className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-5 shadow-sm">
              <div className="flex items-center justify-between mb-3">
                <div className="flex items-center gap-2">
                  {integ.connected ? <Check className="w-4 h-4 text-emerald-500" /> : <X className="w-4 h-4 text-gray-300" />}
                  <h4 className="font-semibold capitalize text-gray-900 dark:text-white">{integ.name.replace(/_/g, ' ')}</h4>
                </div>
                <StatusBadge status={integ.connected ? (integ.failed_count > 0 ? 'warning' : 'active') : 'inactive'} />
              </div>
              <div className="grid grid-cols-3 gap-2 text-center mb-3">
                <div>
                  <p className="text-lg font-bold text-gray-900 dark:text-white">{integ.total_events}</p>
                  <p className="text-[10px] text-gray-400">Events</p>
                </div>
                <div>
                  <p className="text-lg font-bold text-emerald-600">{integ.success_count}</p>
                  <p className="text-[10px] text-gray-400">Success</p>
                </div>
                <div>
                  <p className={`text-lg font-bold ${integ.failed_count > 0 ? 'text-red-500' : 'text-gray-400'}`}>{integ.failed_count}</p>
                  <p className="text-[10px] text-gray-400">Failed</p>
                </div>
              </div>
              <div className="w-full h-1.5 bg-gray-200 dark:bg-gray-700 rounded-full overflow-hidden mb-2">
                <div className="h-full bg-emerald-500 rounded-full" style={{ width: `${integ.success_rate}%` }} />
              </div>
              <p className="text-xs text-gray-400">{integ.success_rate}% success &middot; {integ.total_records} records</p>
              {integ.last_activity && (
                <p className="text-xs text-gray-400 mt-1 flex items-center gap-1">
                  <Clock className="w-3 h-3" /> Last: {new Date(integ.last_activity).toLocaleString()}
                </p>
              )}
              {integ.last_error && (
                <div className="mt-2 p-2 bg-red-50 dark:bg-red-900/20 rounded-lg">
                  <p className="text-xs text-red-600 dark:text-red-400 truncate" title={integ.last_error}>{integ.last_error}</p>
                  {integ.last_error_at && <p className="text-[10px] text-red-400 mt-0.5">{new Date(integ.last_error_at).toLocaleString()}</p>}
                </div>
              )}
            </div>
          ))}
          {integrations.length === 0 && (
            <div className="col-span-full text-center py-8 text-gray-400">No integration activity recorded</div>
          )}
        </div>
      </div>

      {/* Connections Status Table */}
      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
        <h3 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-4">Connection Status</h3>
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
          {Object.entries(connections).map(([name, connected]) => (
            <div key={name} className={`flex items-center gap-2 p-3 rounded-xl border ${connected ? 'border-emerald-200 dark:border-emerald-800 bg-emerald-50 dark:bg-emerald-900/20' : 'border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50'}`}>
              {connected ? <Check className="w-4 h-4 text-emerald-500 flex-shrink-0" /> : <X className="w-4 h-4 text-gray-300 flex-shrink-0" />}
              <span className={`text-sm font-medium capitalize ${connected ? 'text-emerald-700 dark:text-emerald-400' : 'text-gray-400'}`}>
                {name.replace(/_/g, ' ')}
              </span>
            </div>
          ))}
        </div>
      </div>

      {/* Daily Trend Chart */}
      {daily_trend.length > 0 && (
        <ChartCard title="Daily Activity Trend" subtitle="Events over time">
          <ResponsiveContainer width="100%" height={250}>
            <AreaChart data={daily_trend}>
              <defs>
                <linearGradient id="successGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="failedGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" className="opacity-30" />
              <XAxis dataKey="date" tick={{ fontSize: 10 }} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip contentStyle={{ borderRadius: '12px', border: 'none' }} />
              <Area type="monotone" dataKey="success" stroke="#10b981" fill="url(#successGrad)" name="Success" />
              <Area type="monotone" dataKey="failed" stroke="#ef4444" fill="url(#failedGrad)" name="Failed" />
            </AreaChart>
          </ResponsiveContainer>
        </ChartCard>
      )}

      {/* Recent Activity Log */}
      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm">
        <div className="p-4 border-b border-gray-200 dark:border-gray-700">
          <h3 className="font-semibold text-gray-900 dark:text-white">Recent Activity</h3>
        </div>
        <div className="divide-y divide-gray-100 dark:divide-gray-800 max-h-96 overflow-y-auto">
          {recent_activity.length === 0 && <p className="p-4 text-center text-gray-400 text-sm">No recent activity</p>}
          {recent_activity.map((a) => (
            <div key={a.id} className="px-4 py-3 flex items-center gap-3">
              <div className={`w-2 h-2 rounded-full flex-shrink-0 ${a.status === 'success' ? 'bg-emerald-500' : 'bg-red-500'}`} />
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-900 dark:text-white capitalize">{a.integration.replace(/_/g, ' ')} — {a.action.replace(/_/g, ' ')}</p>
                {a.details && <p className="text-xs text-gray-400 truncate">{a.details}</p>}
              </div>
              <div className="text-right flex-shrink-0">
                <StatusBadge status={a.status} />
                <p className="text-[10px] text-gray-400 mt-0.5">{a.created_at ? new Date(a.created_at).toLocaleString() : '-'}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
