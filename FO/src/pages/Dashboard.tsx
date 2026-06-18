import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  Phone,
  Users,
  CalendarCheck,
  Clock,
  TrendingUp,
  Megaphone,
  Activity,
  BarChart3,
  ArrowUp,
  PhoneOff,
  Loader2,
} from 'lucide-react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Legend,
  AreaChart,
  Area,
} from 'recharts';
import toast from 'react-hot-toast';
import { handleApiError } from '../utils/limitReached';
import { useThemeStore } from '../store/themeStore';
import { callApi, leadApi, campaignApi, crmApi, phoneNumberApi, tenantApi } from '../services/api';
import { cn, getStatusColor } from '../lib/utils';
import type {
  CallStats,
  LeadStats,
  Campaign,
  IntegrationAnalyticsSummary,
  IntegrationAnalyticsDaily,
  IntegrationActionBreakdown,
  PhoneNumberStatus,
  Tenant,
} from '../types';
import { useAuthStore } from '../store/authStore';
import { resolveEffectiveSubscriptionPlanSlug } from '../utils/checkoutPlanMerge';

// ── Integration color map ───────────────────────────────────────────
const INTEGRATION_COLORS: Record<string, string> = {
  google_sheets: '#34A853',
  google_calendar: '#4285F4',
  gmail: '#EA4335',
  zoho: '#E42527',
  salesforce: '#00A1E0',
  hubspot: '#FF7A59',
  brevo: '#0B996E',
  apollo: '#6C3FCF',
  manual: '#6B7280',
};

const INTEGRATION_LABELS: Record<string, string> = {
  google_sheets: 'Google Sheets',
  google_calendar: 'Calendar',
  gmail: 'Gmail',
  zoho: 'Zoho',
  salesforce: 'Salesforce',
  hubspot: 'HubSpot',
  brevo: 'Brevo',
  apollo: 'Apollo',
  manual: 'Manual',
};

const ACTION_COLORS = ['#3B82F6', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6', '#EC4899', '#06B6D4'];

const ACTION_LABELS: Record<string, string> = {
  lead_pushed: 'Leads Pushed',
  lead_synced: 'Leads Synced',
  call_logged: 'Calls Logged',
  meeting_created: 'Meetings Created',
  email_sent: 'Emails Sent',
  contact_synced: 'Contacts Synced',
  document_processed: 'Docs Processed',
};

/** Recharts tooltip values may be string | number — coerce for display. */
function tooltipNumericValue(value: unknown): number {
  if (typeof value === 'number' && Number.isFinite(value)) return value;
  const n = Number(value);
  return Number.isFinite(n) ? n : 0;
}

export default function Dashboard() {
  const isDark = useThemeStore((s) => s.theme) === 'dark';
  const [callStats, setCallStats] = useState<CallStats | null>(null);
  const [leadStats, setLeadStats] = useState<LeadStats | null>(null);
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [phoneStatus, setPhoneStatus] = useState<PhoneNumberStatus | null>(null);
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const authPlan = useAuthStore((s) => s.user?.subscription_plan);
  const effectiveSubscriptionPlan = useMemo(
    () => resolveEffectiveSubscriptionPlanSlug(tenant, authPlan),
    [tenant, authPlan],
  );
  const isFreePlan = !effectiveSubscriptionPlan || effectiveSubscriptionPlan.toLowerCase() === 'free';

  // Integration analytics
  const [intSummary, setIntSummary] = useState<IntegrationAnalyticsSummary>({});
  const [intDaily, setIntDaily] = useState<IntegrationAnalyticsDaily>({});
  const [intActions, setIntActions] = useState<IntegrationActionBreakdown[]>([]);

  // Live calling - active calls
  const [activeCalls, setActiveCalls] = useState<{ id: string; status: string; lead_name: string; lead_phone: string; started_at: string | null; created_at: string }[]>([]);
  const [endingCallId, setEndingCallId] = useState<string | null>(null);

  useEffect(() => {
    loadData();
  }, []);

  // Poll for active calls every 2 seconds
  useEffect(() => {
    const fetchActive = async () => {
      try {
        const { data } = await callApi.getActive();
        setActiveCalls(data || []);
      } catch {
        setActiveCalls([]);
      }
    };
    fetchActive();
    const interval = setInterval(fetchActive, 2000);
    return () => clearInterval(interval);
  }, []);

  const handleEndCall = async (callId: string) => {
    setEndingCallId(callId);
    try {
      await callApi.end(callId);
      setActiveCalls((prev) => prev.filter((c) => c.id !== callId));
      loadData(); // Refresh stats
    } catch (err: unknown) {
      handleApiError(err, 'Failed to end call');
    } finally {
      setEndingCallId(null);
    }
  };

  const formatCallDuration = (
    startedAt: string | null,
    createdAt: string,
    status: string,
  ) => {
    if (!startedAt) {
      if (status === 'ringing' || status === 'initiated') return 'Ringing…';
      return '—';
    }
    const start = new Date(startedAt);
    const now = new Date();
    const sec = Math.max(0, Math.floor((now.getTime() - start.getTime()) / 1000));
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${m}m ${s}s`;
  };

  // Force timer refresh every second when there's an active call
  const [, setTimerTick] = useState(0);
  useEffect(() => {
    if (activeCalls.length === 0) return;
    const t = setInterval(() => setTimerTick((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, [activeCalls.length]);

  const loadData = async () => {
    try {
      // Load critical data first so the page renders quickly
      const [callRes, leadRes, campaignRes, phoneRes, tenantRes] = await Promise.all([
        callApi.getStats().catch((err) => {
          console.error('Failed to load call stats:', err);
          return { data: { total_calls: 0, completed_calls: 0, meetings_booked: 0, avg_duration_seconds: 0, by_status: {}, by_interest: {} } };
        }),
        leadApi.getStats().catch((err) => {
          console.error('Failed to load lead stats:', err);
          return { data: { total: 0, by_status: {} } };
        }),
        campaignApi.list().catch((err) => {
          console.error('Failed to load campaigns:', err);
          return { data: { campaigns: [] } };
        }),
        phoneNumberApi.getCurrent().catch((err) => {
          console.error('Failed to load phone status:', err);
          return { data: { phone_number: null, status: 'none', is_auto_provisioned: false, region: null, provider: null } };
        }),
        tenantApi.getCurrent().catch((err) => {
          console.error('Failed to load tenant:', err);
          return { data: null };
        }),
      ]);
      setCallStats(callRes.data);
      setLeadStats(leadRes.data);
      setCampaigns(campaignRes.data.campaigns || []);
      const phoneData = phoneRes.data || { phone_number: null, status: 'none', is_auto_provisioned: false, region: null, provider: null };
      setPhoneStatus(phoneData);
      setTenant(tenantRes.data);
      setLoading(false);

      // Load analytics in background (can be slow)
      Promise.all([
        crmApi.analyticsSummary(30).catch(() => ({ data: {} })),
        crmApi.analyticsDaily(14).catch(() => ({ data: {} })),
        crmApi.analyticsByAction(30).catch(() => ({ data: [] })),
      ]).then(([summaryRes, dailyRes, actionsRes]) => {
        setIntSummary(summaryRes.data || {});
        setIntDaily(dailyRes.data || {});
        setIntActions(actionsRes.data || []);
      });
    } catch (err) {
      console.error('Failed to load dashboard data', err);
      setLoading(false);
    }
  };

  // ── Derived chart data ────────────────────────────────────────────

  // Bar chart: records per integration
  const integrationBarData = Object.entries(intSummary).map(([key, val]) => ({
    name: INTEGRATION_LABELS[key] || key,
    records: val.total_records,
    events: val.total_events,
    success: val.success_count,
    failed: val.failed_count,
    fill: INTEGRATION_COLORS[key] || '#6B7280',
  }));

  // Area chart: daily records over time
  const allIntegrations = new Set<string>();
  Object.values(intDaily).forEach((dayData) => {
    Object.keys(dayData).forEach((k) => allIntegrations.add(k));
  });
  const dailyChartData = Object.entries(intDaily)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([date, data]) => {
      const entry: Record<string, string | number> = {
        date: new Date(date).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
      };
      allIntegrations.forEach((intg) => {
        entry[intg] = data[intg] || 0;
      });
      return entry;
    });

  // Pie chart: actions breakdown
  const actionPieData = intActions.map((a, i) => ({
    name: ACTION_LABELS[a.action] || a.action.replace(/_/g, ' '),
    value: a.records,
    fill: ACTION_COLORS[i % ACTION_COLORS.length],
  }));

  // Total integration records
  const totalIntRecords = Object.values(intSummary).reduce((sum, v) => sum + v.total_records, 0);
  const totalIntEvents = Object.values(intSummary).reduce((sum, v) => sum + v.total_events, 0);

  // Chart tooltip style (dark mode)
  const tooltipContentStyle = isDark
    ? { borderRadius: '12px', fontSize: '13px', border: '1px solid #334155', background: 'rgba(30,41,59,0.95)', color: '#f3f4f6', boxShadow: '0 8px 32px rgba(0,0,0,0.3)', backdropFilter: 'blur(8px)' }
    : { borderRadius: '12px', fontSize: '13px', border: '1px solid #e2e8f0', background: 'rgba(255,255,255,0.95)', color: '#111827', boxShadow: '0 8px 32px rgba(0,0,0,0.08)', backdropFilter: 'blur(8px)' };

  const statCards = [
    {
      name: 'Total Calls',
      value: callStats?.total_calls || 0,
      icon: Phone,
      color: 'text-blue-500',
      bgColor: 'bg-blue-50 dark:bg-blue-900/50',
    },
    {
      name: 'Total Leads',
      value: leadStats?.total || 0,
      icon: Users,
      color: 'text-emerald-500',
      bgColor: 'bg-emerald-50 dark:bg-emerald-900/50',
    },
    {
      name: 'Meetings Booked',
      value: callStats?.meetings_booked || 0,
      icon: CalendarCheck,
      color: 'text-purple-500',
      bgColor: 'bg-purple-50 dark:bg-purple-900/50',
    },
    {
      name: 'Avg Call Duration',
      value: callStats?.avg_duration_seconds
        ? `${Math.floor(callStats.avg_duration_seconds / 60)}m ${Math.round(callStats.avg_duration_seconds % 60)}s`
        : '0m 0s',
      icon: Clock,
      color: 'text-amber-500',
      bgColor: 'bg-amber-50 dark:bg-amber-900/50',
    },
    {
      name: 'Integration Events',
      value: totalIntEvents,
      icon: Activity,
      color: 'text-cyan-500',
      bgColor: 'bg-cyan-50 dark:bg-cyan-900/50',
    },
    {
      name: 'Records Synced',
      value: totalIntRecords,
      icon: BarChart3,
      color: 'text-pink-500',
      bgColor: 'bg-pink-50 dark:bg-pink-900/50',
    },
  ];

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <div className="relative">
          <div className="w-10 h-10 border-4 border-primary-200/40 border-t-primary-600 rounded-full animate-spin" />
          <div className="absolute inset-0 w-10 h-10 border-4 border-transparent border-b-purple-400/50 rounded-full animate-spin" style={{ animationDirection: 'reverse', animationDuration: '1.5s' }} />
        </div>
        <p className="text-sm text-gray-400 animate-pulse-soft">Loading dashboard...</p>
      </div>
    );
  }

  const isCalling = activeCalls.length > 0;
  const currentCall = activeCalls[0] ?? null;

  return (
    <div className="space-y-6">
      <motion.div
        initial={{ opacity: 0, y: -8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4 }}
      >
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Dashboard</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">Overview of your AI calling operations and integration activity</p>
      </motion.div>

      {/* Phone Number Status Card - Always Show */}
      <div className={`card border-2 ${phoneStatus && phoneStatus.phone_number ? 'border-primary-100 bg-gradient-to-r from-green-50 to-blue-50 dark:from-gray-800 dark:to-gray-800 dark:border-primary-800' : 'border-amber-200 bg-amber-50 dark:bg-amber-900/30 dark:border-amber-800'}`}>
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className={`flex items-center justify-center w-12 h-12 rounded-xl ${phoneStatus && phoneStatus.phone_number ? 'bg-green-100 dark:bg-green-900/50' : 'bg-amber-100 dark:bg-amber-900/50'}`}>
              <Phone className={`w-6 h-6 ${phoneStatus && phoneStatus.phone_number ? 'text-green-600 dark:text-green-300' : 'text-amber-600 dark:text-amber-300'}`} />
            </div>
            <div>
              <p className="text-xs text-gray-500 dark:text-gray-400 mb-0.5">Your Outbound Phone Number</p>
              {phoneStatus && phoneStatus.phone_number ? (
                <>
                  <p className="text-xl font-mono font-bold text-gray-900 dark:text-white">{phoneStatus.phone_number}</p>
                  <div className="flex items-center gap-2 mt-1">
                    {phoneStatus.is_auto_provisioned && (
                      <span className="px-2 py-0.5 text-xs font-medium bg-green-200 text-green-800 dark:bg-green-900/60 dark:text-green-200 rounded">
                        Auto-Provisioned
                      </span>
                    )}
                    {!phoneStatus.is_auto_provisioned && phoneStatus.status === 'active' && (
                      <span className="px-2 py-0.5 text-xs font-medium bg-blue-200 text-blue-800 dark:bg-blue-900/60 dark:text-blue-200 rounded">
                        Manual
                      </span>
                    )}
                    {phoneStatus.status === 'pending' && (
                      <span className="px-2 py-0.5 text-xs font-medium bg-yellow-200 text-yellow-800 dark:bg-yellow-900/60 dark:text-yellow-200 rounded">
                        Provisioning...
                      </span>
                    )}
                    {phoneStatus.status === 'releasing' && (
                      <span className="px-2 py-0.5 text-xs font-medium bg-orange-200 text-orange-800 dark:bg-orange-900/60 dark:text-orange-200 rounded">
                        Releasing Soon
                      </span>
                    )}
                    {phoneStatus.region && (
                      <span className="text-xs text-gray-500 dark:text-gray-400">• {phoneStatus.region}</span>
                    )}
                  </div>
                </>
              ) : (
                <>
                  <p className="text-lg font-semibold text-amber-800 dark:text-amber-200">No phone number configured</p>
                  <p className="text-xs text-amber-600 mt-0.5">
                    {phoneStatus && phoneStatus.status === 'pending' 
                      ? 'Phone number is being provisioned...' 
                      : isFreePlan
                      ? 'Upgrade your plan to get a phone number auto-provisioned'
                      : 'Go to Settings to set up a phone number'}
                  </p>
                </>
              )}
            </div>
          </div>
          <div className="flex items-center gap-3">
            {tenant && isFreePlan && (
              <Link
                to="/billing"
                className="btn-primary flex items-center gap-2 whitespace-nowrap"
              >
                <ArrowUp className="w-4 h-4" />
                Upgrade plan
              </Link>
            )}
            {phoneStatus && phoneStatus.phone_number && (
            <div className="text-right">
              <p className="text-xs text-gray-500 dark:text-gray-400">Status</p>
              <p className={`text-sm font-semibold capitalize ${
                phoneStatus.status === 'active' ? 'text-green-600 dark:text-green-400' :
                phoneStatus.status === 'pending' ? 'text-yellow-600 dark:text-yellow-400' :
                phoneStatus.status === 'releasing' ? 'text-orange-600 dark:text-orange-400' :
                'text-gray-600 dark:text-gray-400'
              }`}>
                {phoneStatus.status}
              </p>
            </div>
            )}
          </div>
        </div>
      </div>

      {/* Stat Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-4">
        {statCards.map((stat, i) => (
          <motion.div
            key={stat.name}
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.06, duration: 0.4, ease: 'easeOut' }}
            whileHover={{ y: -2, transition: { duration: 0.2 } }}
            className="card flex items-center gap-4 group"
          >
            <div className={cn('flex items-center justify-center w-12 h-12 rounded-xl transition-transform duration-200 group-hover:scale-110', stat.bgColor)}>
              <stat.icon className={cn('w-6 h-6', stat.color)} />
            </div>
            <div>
              <p className="text-xs text-gray-500 dark:text-gray-400">{stat.name}</p>
              <p className="text-xl font-bold text-gray-900 dark:text-white">{stat.value}</p>
            </div>
          </motion.div>
        ))}
      </div>

      {/* ═══ INTEGRATION ANALYTICS CHARTS + LIVE CALL ═══ */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Records per Integration (Bar Chart) */}
        <div className="card">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-2">
            <BarChart3 className="w-5 h-5 text-gray-500 dark:text-gray-400" />
            Records by Integration
          </h3>
          <p className="text-xs text-gray-400 dark:text-gray-500 mb-4">Last 30 days</p>
          {integrationBarData.length > 0 ? (
            <ResponsiveContainer width="100%" height={280}>
              <BarChart data={integrationBarData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#374151' : '#f0f0f0'} />
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: isDark ? '#9ca3af' : '#374151' }} />
                <YAxis tick={{ fontSize: 12, fill: isDark ? '#9ca3af' : '#374151' }} />
                <Tooltip
                  contentStyle={tooltipContentStyle}
                  formatter={(value, name) => [
                    tooltipNumericValue(value),
                    name === 'records' ? 'Records' : name === 'success' ? 'Success' : 'Failed',
                  ]}
                />
                <Bar dataKey="records" radius={[6, 6, 0, 0]}>
                  {integrationBarData.map((entry, idx) => (
                    <Cell key={idx} fill={entry.fill} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex items-center justify-center h-[280px] text-sm text-gray-400 dark:text-gray-500">
              No integration activity yet. Connect a CRM and start syncing.
            </div>
          )}
        </div>

        {/* Live Call Screen - compact, between charts */}
        <motion.div
          initial={{ opacity: 0, scale: 0.96 }}
          animate={{ opacity: 1, scale: 1 }}
          transition={{ delay: 0.2, duration: 0.4 }}
          className={cn(
            'card flex flex-col items-center justify-center min-h-[280px] transition-all duration-500 border-2 relative overflow-hidden',
            isCalling
              ? 'border-green-300/60 dark:border-green-700/60 bg-gradient-to-b from-green-50/80 to-emerald-50/40 dark:from-green-900/20 dark:to-emerald-900/10'
              : 'border-gray-200/60 dark:border-gray-700/60 bg-gradient-to-b from-gray-50/80 to-white dark:from-gray-800/50 dark:to-gray-800/30'
          )}
        >
          {isCalling && (
            <div className="absolute inset-0 bg-gradient-to-t from-green-100/20 to-transparent dark:from-green-900/10 animate-pulse-soft" />
          )}
          <p className="text-xs font-semibold uppercase tracking-[0.15em] text-gray-400 dark:text-gray-500 relative z-10">Live Call</p>
          <p className={cn(
            'text-base font-bold mt-1 relative z-10',
            isCalling ? 'text-green-600 dark:text-green-400' : 'text-gray-400 dark:text-gray-500'
          )}>
            {isCalling ? 'Calling' : 'Inactive'}
          </p>
          {isCalling && currentCall ? (
            <>
              <div className={cn(
                'w-16 h-16 rounded-full flex items-center justify-center mt-4 relative z-10',
                'bg-green-100 dark:bg-green-900/50 call-pulse'
              )}>
                <Phone className="w-7 h-7 text-green-600 dark:text-green-300" />
              </div>
              <p className="text-sm font-semibold text-gray-900 dark:text-white mt-3 truncate max-w-full px-2">
                {currentCall.lead_name}
              </p>
              <p className="text-xs text-gray-500 dark:text-gray-400 font-mono mt-0.5">
                {currentCall.lead_phone}
              </p>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-2">
                {formatCallDuration(currentCall.started_at, currentCall.created_at, currentCall.status)}
              </p>
              <button
                onClick={() => handleEndCall(currentCall.id)}
                disabled={endingCallId === currentCall.id}
                className="mt-4 py-2.5 px-5 rounded-xl bg-gradient-to-r from-red-500 to-red-600 hover:from-red-600 hover:to-red-700 text-white text-sm font-medium flex items-center gap-2 transition-all duration-200 disabled:opacity-70 shadow-sm hover:shadow-md hover:shadow-red-500/25 relative z-10"
              >
                {endingCallId === currentCall.id ? (
                  <Loader2 className="w-4 h-4 animate-spin" />
                ) : (
                  <PhoneOff className="w-4 h-4" />
                )}
                End Call
              </button>
            </>
          ) : (
            <>
              <div className="w-16 h-16 rounded-full bg-gray-100 dark:bg-gray-700/50 flex items-center justify-center mt-4 relative z-10">
                <PhoneOff className="w-7 h-7 text-gray-400 dark:text-gray-500" />
              </div>
              <p className="text-sm text-gray-400 dark:text-gray-500 mt-3 text-center relative z-10">
                No active call
              </p>
              <p className="text-xs text-gray-300 dark:text-gray-600 mt-1 text-center relative z-10">
                Start a call from Leads
              </p>
            </>
          )}
        </motion.div>

        {/* Action Breakdown (Pie Chart) */}
        <div className="card">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-2">
            <Activity className="w-5 h-5 text-gray-500 dark:text-gray-400" />
            Activity Breakdown
          </h3>
          <p className="text-xs text-gray-400 dark:text-gray-500 mb-4">Last 30 days by action type</p>
          {actionPieData.length > 0 ? (
            <ResponsiveContainer width="100%" height={280}>
              <PieChart>
                <Pie
                  data={actionPieData}
                  cx="50%"
                  cy="50%"
                  innerRadius={55}
                  outerRadius={100}
                  paddingAngle={3}
                  dataKey="value"
                >
                  {actionPieData.map((entry, idx) => (
                    <Cell key={idx} fill={entry.fill} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={tooltipContentStyle}
                  formatter={(value) => [`${tooltipNumericValue(value)} records`]}
                />
                <Legend
                  verticalAlign="bottom"
                  height={36}
                  iconType="circle"
                  iconSize={8}
                  formatter={(value) => <span className={cn('text-xs', isDark ? 'text-gray-400' : 'text-gray-600')}>{value}</span>}
                />
              </PieChart>
            </ResponsiveContainer>
          ) : (
            <div className="flex items-center justify-center h-[280px] text-sm text-gray-400 dark:text-gray-500">
              No activity data yet.
            </div>
          )}
        </div>
      </div>

      {/* Daily Integration Activity (Area Chart) */}
      {dailyChartData.length > 0 && (
        <div className="card">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-gray-500 dark:text-gray-400" />
            Integration Activity Over Time
          </h3>
          <p className="text-xs text-gray-400 dark:text-gray-500 mb-4">Records synced per day (last 14 days)</p>
          <ResponsiveContainer width="100%" height={300}>
            <AreaChart data={dailyChartData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#374151' : '#f0f0f0'} />
              <XAxis dataKey="date" tick={{ fontSize: 12, fill: isDark ? '#9ca3af' : '#374151' }} />
              <YAxis tick={{ fontSize: 12, fill: isDark ? '#9ca3af' : '#374151' }} />
              <Tooltip
                contentStyle={tooltipContentStyle}
                formatter={(value, name) => [
                  tooltipNumericValue(value),
                  name ? INTEGRATION_LABELS[String(name)] || String(name) : '',
                ]}
              />
              {Array.from(allIntegrations).map((intg) => (
                <Area
                  key={intg}
                  type="monotone"
                  dataKey={intg}
                  stackId="1"
                  stroke={INTEGRATION_COLORS[intg] || '#6B7280'}
                  fill={INTEGRATION_COLORS[intg] || '#6B7280'}
                  fillOpacity={0.4}
                  name={intg}
                />
              ))}
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* ═══ INTEGRATION STATUS SUMMARY TABLE ═══ */}
      {integrationBarData.length > 0 && (
        <div className="card">
          <h3 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
            <Activity className="w-5 h-5 text-gray-500" />
            Integration Summary
          </h3>
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-gray-100">
                  <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider pb-3">Integration</th>
                  <th className="text-center text-xs font-medium text-gray-500 uppercase tracking-wider pb-3">Events</th>
                  <th className="text-center text-xs font-medium text-gray-500 uppercase tracking-wider pb-3">Records</th>
                  <th className="text-center text-xs font-medium text-gray-500 uppercase tracking-wider pb-3">Success</th>
                  <th className="text-center text-xs font-medium text-gray-500 uppercase tracking-wider pb-3">Failed</th>
                  <th className="text-center text-xs font-medium text-gray-500 uppercase tracking-wider pb-3">Success Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {integrationBarData.map((row) => {
                  const total = row.success + row.failed;
                  const rate = total > 0 ? Math.round((row.success / total) * 100) : 0;
                  return (
                    <tr key={row.name}>
                      <td className="py-3">
                        <div className="flex items-center gap-2">
                          <div className="w-3 h-3 rounded-full" style={{ backgroundColor: row.fill }} />
                          <span className="text-sm font-medium text-gray-900">{row.name}</span>
                        </div>
                      </td>
                      <td className="py-3 text-sm text-gray-600 text-center">{row.events}</td>
                      <td className="py-3 text-sm text-gray-600 text-center font-medium">{row.records}</td>
                      <td className="py-3 text-center">
                        <span className="text-sm text-green-600 font-medium">{row.success}</span>
                      </td>
                      <td className="py-3 text-center">
                        <span className={cn('text-sm font-medium', row.failed > 0 ? 'text-red-600' : 'text-gray-400')}>
                          {row.failed}
                        </span>
                      </td>
                      <td className="py-3 text-center">
                        <div className="flex items-center justify-center gap-2">
                          <div className="w-16 bg-gray-100 rounded-full h-1.5">
                            <div
                              className="bg-green-500 h-1.5 rounded-full"
                              style={{ width: `${rate}%` }}
                            />
                          </div>
                          <span className="text-xs text-gray-500">{rate}%</span>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Lead Status Distribution */}
        <div className="card">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
            <Users className="w-5 h-5 text-gray-500 dark:text-gray-400" />
            Lead Distribution
          </h3>
          {leadStats?.by_status && Object.keys(leadStats.by_status).length > 0 ? (
            <div className="space-y-3">
              {Object.entries(leadStats.by_status).map(([status, count]) => (
                <div key={status} className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className={cn('badge', getStatusColor(status))}>
                      {status.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="w-32 bg-gray-100 dark:bg-gray-700 rounded-full h-2">
                      <div
                        className="bg-primary-500 h-2 rounded-full"
                        style={{
                          width: `${Math.min(100, ((count as number) / (leadStats.total || 1)) * 100)}%`,
                        }}
                      />
                    </div>
                    <span className="text-sm font-medium text-gray-700 dark:text-gray-300 w-8 text-right">
                      {count as number}
                    </span>
                  </div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-sm text-gray-400 dark:text-gray-500 text-center py-8">No leads yet. Import leads to get started.</p>
          )}
        </div>

        {/* Call Interest Levels */}
        <div className="card">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
            <TrendingUp className="w-5 h-5 text-gray-500 dark:text-gray-400" />
            Interest Levels
          </h3>
          {callStats?.by_interest && Object.keys(callStats.by_interest).length > 0 ? (
            <div className="space-y-3">
              {Object.entries(callStats.by_interest).map(([level, count]) => (
                <div key={level} className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className={cn('badge', getStatusColor(level))}>
                      {level.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <span className="text-sm font-medium text-gray-700 dark:text-gray-300">{count as number} calls</span>
                </div>
              ))}
            </div>
          ) : callStats?.by_status && Object.keys(callStats.by_status).length > 0 ? (
            <div className="space-y-3">
              {Object.entries(callStats.by_status).map(([status, count]) => (
                <div key={status} className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className={cn('badge', getStatusColor(status))}>
                      {status.replace(/_/g, ' ')}
                    </span>
                  </div>
                  <span className="text-sm font-medium text-gray-700 dark:text-gray-300">{count as number} calls</span>
                </div>
              ))}
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-2">Interest levels are set when AI completes a call.</p>
            </div>
          ) : (
            <p className="text-sm text-gray-400 dark:text-gray-500 text-center py-8">No call data yet. Start a campaign to see interest levels.</p>
          )}
        </div>
      </div>

      {/* Active Campaigns */}
      <div className="card">
        <h3 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
          <Megaphone className="w-5 h-5 text-gray-500" />
          Campaigns
        </h3>
        {campaigns.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full">
              <thead>
                <tr className="border-b border-gray-100">
                  <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider pb-3">Name</th>
                  <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider pb-3">Status</th>
                  <th className="text-center text-xs font-medium text-gray-500 uppercase tracking-wider pb-3">Calls</th>
                  <th className="text-center text-xs font-medium text-gray-500 uppercase tracking-wider pb-3">Meetings</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50">
                {campaigns.slice(0, 5).map((campaign) => (
                  <tr key={campaign.id}>
                    <td className="py-3 text-sm font-medium text-gray-900">{campaign.name}</td>
                    <td className="py-3">
                      <span className={cn('badge', getStatusColor(campaign.status))}>
                        {campaign.status}
                      </span>
                    </td>
                    <td className="py-3 text-sm text-gray-600 text-center">{campaign.completed_calls}</td>
                    <td className="py-3 text-sm text-gray-600 text-center">{campaign.meetings_booked}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="text-sm text-gray-400 text-center py-8">No campaigns yet. Create one to start calling.</p>
        )}
      </div>
    </div>
  );
}
