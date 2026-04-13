import { useEffect, useState } from 'react';
import { Users, Phone, PhoneIncoming, DollarSign, Building2, FileText, Zap, AlertTriangle, TrendingUp, Activity } from 'lucide-react';
import { LineChart, Line, BarChart, Bar, AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer } from 'recharts';
import { adminApi } from '../../services/api';
import StatCard from '../../components/admin/StatCard';
import ChartCard from '../../components/admin/ChartCard';
import StatusBadge from '../../components/admin/StatusBadge';
import toast from 'react-hot-toast';

interface DashboardStats {
  total_tenants: number;
  active_tenants: number;
  total_users: number;
  active_users: number;
  active_calls_now: number;
  calls_today: number;
  calls_this_month: number;
  inbound_today: number;
  inbound_this_month: number;
  tenants_with_inbound: number;
  active_campaigns: number;
  total_documents: number;
  mrr: number;
  system_errors_24h: number;
  total_tokens_this_month: number;
}

interface FailureAlert {
  type: string;
  message: string;
  tenant_id: string;
  target_id: string;
  created_at: string | null;
}

export default function AdminDashboard() {
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [callsOverTime, setCallsOverTime] = useState<{ date: string; calls: number }[]>([]);
  const [revenueOverTime, setRevenueOverTime] = useState<{ month: string; revenue: number }[]>([]);
  const [alerts, setAlerts] = useState<FailureAlert[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([
      adminApi.getDashboardStats().then(({ data }) => setStats(data)),
      adminApi.getCallsOverTime().then(({ data }) => setCallsOverTime(data)),
      adminApi.getRevenueOverTime().then(({ data }) => setRevenueOverTime(data)),
      adminApi.getFailureAlerts().then(({ data }) => setAlerts(data)),
    ])
      .catch(() => toast.error('Failed to load dashboard'))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }

  const statGroups: { title: string; cards: { label: string; value: string | number; icon: typeof Phone; color: string }[] }[] = [
    {
      title: 'Calls',
      cards: [
        { label: 'Active Calls', value: stats?.active_calls_now ?? 0, icon: Phone, color: 'from-amber-500 to-orange-500' },
        { label: 'Calls Today', value: stats?.calls_today ?? 0, icon: Phone, color: 'from-sky-500 to-blue-500' },
        { label: 'Calls This Month', value: stats?.calls_this_month ?? 0, icon: TrendingUp, color: 'from-indigo-500 to-violet-500' },
        { label: 'Inbound Calls', value: stats?.inbound_this_month ?? 0, icon: PhoneIncoming, color: 'from-blue-400 to-indigo-500' },
      ],
    },
    {
      title: 'Clients & users',
      cards: [
        { label: 'Total Clients', value: stats?.total_tenants ?? 0, icon: Building2, color: 'from-violet-500 to-purple-600' },
        { label: 'Active Clients', value: stats?.active_tenants ?? 0, icon: Building2, color: 'from-blue-500 to-cyan-500' },
        { label: 'Total Users', value: stats?.total_users ?? 0, icon: Users, color: 'from-slate-500 to-gray-600' },
      ],
    },
    {
      title: 'Revenue & activity',
      cards: [
        { label: 'MRR', value: `$${(stats?.mrr ?? 0).toLocaleString()}`, icon: DollarSign, color: 'from-green-500 to-emerald-600' },
        { label: 'Active Campaigns', value: stats?.active_campaigns ?? 0, icon: Activity, color: 'from-pink-500 to-rose-500' },
      ],
    },
    {
      title: 'Usage & health',
      cards: [
        { label: 'Documents', value: stats?.total_documents ?? 0, icon: FileText, color: 'from-cyan-500 to-teal-500' },
        { label: 'AI Tokens (Month)', value: (stats?.total_tokens_this_month ?? 0).toLocaleString(), icon: Zap, color: 'from-yellow-500 to-amber-500' },
        { label: 'System Errors (24h)', value: stats?.system_errors_24h ?? 0, icon: AlertTriangle, color: stats?.system_errors_24h ? 'from-red-500 to-rose-600' : 'from-gray-400 to-gray-500' },
      ],
    },
  ];

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Command Center</h1>

      <div className="space-y-8">
        {statGroups.map((group) => (
          <div key={group.title}>
            <h2 className="text-sm font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider mb-3">{group.title}</h2>
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 xl:grid-cols-6 gap-4">
              {group.cards.map((card) => (
                <StatCard key={`${group.title}-${card.label}`} {...card} />
              ))}
            </div>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <ChartCard title="Calls Over Time" subtitle="Last 30 days">
          <ResponsiveContainer width="100%" height={250}>
            <AreaChart data={callsOverTime}>
              <defs>
                <linearGradient id="callsGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#f59e0b" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#f59e0b" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" className="opacity-30" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(v) => v.slice(5)} />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip contentStyle={{ borderRadius: '12px', border: 'none', boxShadow: '0 4px 20px rgba(0,0,0,0.1)' }} />
              <Area type="monotone" dataKey="calls" stroke="#f59e0b" fill="url(#callsGrad)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </ChartCard>

        <ChartCard title="Revenue Trend" subtitle="Monthly estimate (last 12 months)">
          <ResponsiveContainer width="100%" height={250}>
            <BarChart data={revenueOverTime}>
              <CartesianGrid strokeDasharray="3 3" className="opacity-30" />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `$${v}`} />
              <Tooltip contentStyle={{ borderRadius: '12px', border: 'none', boxShadow: '0 4px 20px rgba(0,0,0,0.1)' }} formatter={(v: any) => [`$${v}`, 'Revenue']} />
              <Bar dataKey="revenue" fill="#10b981" radius={[4, 4, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {alerts.length > 0 && (
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-red-500" /> Failure Alerts (24h)
          </h3>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {alerts.map((alert, i) => (
              <div key={i} className="flex items-center justify-between py-2 px-3 rounded-lg bg-red-50/50 dark:bg-red-900/10 border border-red-100 dark:border-red-900/20">
                <div className="flex items-center gap-3">
                  <StatusBadge status={alert.type.replace('_', ' ')} />
                  <span className="text-sm text-gray-700 dark:text-gray-300 truncate max-w-md">{alert.message}</span>
                </div>
                <span className="text-xs text-gray-400">{alert.created_at ? new Date(alert.created_at).toLocaleTimeString() : ''}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
