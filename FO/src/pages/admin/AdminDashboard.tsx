import { useEffect, useState } from 'react';
import {
  type LucideIcon,
  Phone,
  PhoneIncoming,
  Building2,
  FileText,
  Zap,
  AlertTriangle,
  DollarSign,
  Megaphone,
  Users,
  BarChart3,
} from 'lucide-react';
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
      <div className="flex min-h-[50vh] flex-col items-center justify-center gap-4 rounded-3xl border border-dashed border-gray-200/80 bg-slate-50/50 dark:border-gray-700/60 dark:bg-gray-900/20">
        <div className="h-9 w-9 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
        <p className="text-sm text-gray-500 dark:text-gray-400">Loading dashboard…</p>
      </div>
    );
  }

  type CardDef = { label: string; value: string | number; icon: LucideIcon; color: string };

  const primaryRow: CardDef[] = [
    { label: 'Active calls now', value: stats?.active_calls_now ?? 0, icon: Phone, color: 'from-amber-500 to-orange-500' },
    { label: 'Calls today', value: stats?.calls_today ?? 0, icon: BarChart3, color: 'from-orange-500 to-rose-500' },
    {
      label: 'MRR (estimate)',
      value: stats?.mrr != null ? `$${Number(stats.mrr).toLocaleString(undefined, { maximumFractionDigits: 0 })}` : '—',
      icon: DollarSign,
      color: 'from-emerald-500 to-teal-600',
    },
  ];

  const secondaryRow: CardDef[] = [
    { label: 'Total clients', value: stats?.total_tenants ?? 0, icon: Building2, color: 'from-violet-500 to-purple-600' },
    { label: 'Active clients', value: stats?.active_tenants ?? 0, icon: Users, color: 'from-indigo-500 to-violet-600' },
    { label: 'Inbound (this month)', value: stats?.inbound_this_month ?? 0, icon: PhoneIncoming, color: 'from-blue-400 to-indigo-500' },
    { label: 'Active campaigns', value: stats?.active_campaigns ?? 0, icon: Megaphone, color: 'from-pink-500 to-rose-600' },
    { label: 'Documents', value: stats?.total_documents ?? 0, icon: FileText, color: 'from-cyan-500 to-teal-500' },
    { label: 'AI tokens (month)', value: (stats?.total_tokens_this_month ?? 0).toLocaleString(), icon: Zap, color: 'from-yellow-500 to-amber-500' },
    {
      label: 'System errors (24h)',
      value: stats?.system_errors_24h ?? 0,
      icon: AlertTriangle,
      color: stats?.system_errors_24h ? 'from-red-500 to-rose-600' : 'from-slate-400 to-slate-500',
    },
  ];

  return (
    <div className="mx-auto max-w-[1600px] space-y-8">
      {/* Page header */}
      <div className="relative overflow-hidden rounded-3xl border border-amber-200/40 bg-gradient-to-br from-amber-50/90 via-white to-orange-50/40 px-6 py-8 shadow-sm dark:border-amber-900/30 dark:from-amber-950/30 dark:via-gray-900 dark:to-orange-950/20 sm:px-8">
        <div className="pointer-events-none absolute -right-16 -top-16 h-40 w-40 rounded-full bg-amber-400/10 blur-3xl dark:bg-amber-500/10" />
        <div className="pointer-events-none absolute -bottom-10 -left-10 h-32 w-32 rounded-full bg-orange-400/10 blur-2xl dark:bg-orange-600/10" />
        <div className="relative flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="text-xs font-semibold uppercase tracking-[0.2em] text-amber-700/80 dark:text-amber-400/90">Admin</p>
            <h1 className="mt-1 text-2xl font-bold tracking-tight text-gray-900 dark:text-white sm:text-3xl">Command center</h1>
            <p className="mt-2 max-w-2xl text-sm leading-relaxed text-gray-600 dark:text-gray-400">
              Live platform health, call activity, and revenue at a glance—organized in one place.
            </p>
          </div>
          <div className="mt-4 flex shrink-0 items-center gap-2 rounded-2xl border border-amber-200/50 bg-white/70 px-4 py-2 text-xs font-medium text-amber-900 shadow-sm dark:border-amber-800/40 dark:bg-gray-900/60 dark:text-amber-100 sm:mt-0">
            <span className="relative flex h-2 w-2">
              <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-500" />
            </span>
            Live data
          </div>
        </div>
      </div>

      {/* Primary KPIs — equal columns */}
      <section className="space-y-3">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400">Priority</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {primaryRow.map((card) => (
            <StatCard key={card.label} {...card} />
          ))}
        </div>
      </section>

      {/* Secondary metrics — uniform grid */}
      <section className="rounded-3xl border border-gray-200/70 bg-white/60 p-5 shadow-sm dark:border-gray-700/50 dark:bg-gray-900/35 sm:p-6">
        <h2 className="mb-4 text-xs font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400">Platform</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {secondaryRow.map((card) => (
            <StatCard key={card.label} {...card} />
          ))}
        </div>
      </section>

      {/* Charts */}
      <section className="space-y-3">
        <h2 className="text-xs font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400">Trends</h2>
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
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
      </section>

      {alerts.length > 0 && (
        <section className="overflow-hidden rounded-3xl border border-red-200/60 bg-gradient-to-br from-red-50/40 via-white to-white shadow-sm dark:border-red-900/40 dark:from-red-950/25 dark:via-gray-900 dark:to-gray-900/95">
          <div className="flex items-center gap-3 border-b border-red-100/80 bg-red-50/40 px-5 py-4 dark:border-red-900/30 dark:bg-red-950/20">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-red-100 dark:bg-red-900/40">
              <AlertTriangle className="h-5 w-5 text-red-600 dark:text-red-400" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Failure alerts (24h)</h3>
              <p className="text-xs text-gray-500 dark:text-gray-400">{alerts.length} event{alerts.length === 1 ? '' : 's'} require attention</p>
            </div>
          </div>
          <div className="max-h-64 space-y-2 overflow-y-auto p-4 sm:p-5">
            {alerts.map((alert, i) => (
              <div
                key={i}
                className="flex flex-col gap-2 rounded-2xl border border-red-100/80 bg-white/90 py-3 pl-3 pr-4 dark:border-red-900/25 dark:bg-gray-900/50 sm:flex-row sm:items-center sm:justify-between"
              >
                <div className="flex min-w-0 items-start gap-3 sm:items-center">
                  <StatusBadge status={alert.type.replace('_', ' ')} />
                  <span className="text-sm text-gray-700 dark:text-gray-300">{alert.message}</span>
                </div>
                <span className="shrink-0 pl-1 text-xs tabular-nums text-gray-400 sm:pl-0">
                  {alert.created_at ? new Date(alert.created_at).toLocaleString() : ''}
                </span>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
