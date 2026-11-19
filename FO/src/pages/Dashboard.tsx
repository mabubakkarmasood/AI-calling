import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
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
  Headphones,
  MessageCircle,
  Bell,
  CheckCircle2,
  History,
  ChevronDown,
} from 'lucide-react';
import { handleApiError } from '../utils/limitReached';
import { callApi, leadApi, campaignApi, crmApi, phoneNumberApi, tenantApi, dashboardApi, notificationsApi } from '../services/api';
import { cn, formatRelativeTimeAgo, getStatusColor } from '../lib/utils';
import LiveChatModal from '../components/chat/LiveChatModal';
import type {
  CallStats,
  LeadStats,
  Campaign,
  IntegrationAnalyticsSummary,
  PhoneNumberStatus,
  Tenant,
  DashboardAppointmentItem,
  DashboardChatActivityItem,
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

interface DashboardNotification {
  id: string;
  type: string;
  title: string;
  message: string;
  created_at: string;
  link: string;
}

type ActivityTab = 'all' | 'calls' | 'leads' | 'integrations';

function notificationMatchesTab(type: string, tab: ActivityTab): boolean {
  if (tab === 'all') return true;
  if (tab === 'calls') {
    return type.includes('call') || type === 'meeting_booked' || type.includes('campaign');
  }
  if (tab === 'leads') return type.includes('lead') || type === 'meeting_booked';
  if (tab === 'integrations') return type.includes('integration');
  return true;
}

function regionShort(region: string | null | undefined): string | null {
  if (!region) return null;
  const r = region.trim().toLowerCase();
  if (r === 'us' || r === 'usa' || r.includes('united states')) return 'US';
  if (r.length <= 3) return r.toUpperCase();
  return region;
}

function activityIconShell(type: string): string {
  if (type.includes('integration')) return 'bg-emerald-100 text-emerald-600 dark:bg-emerald-900/40 dark:text-emerald-300';
  if (type === 'meeting_booked') return 'bg-violet-100 text-violet-600 dark:bg-violet-900/40 dark:text-violet-300';
  if (type.includes('lead')) return 'bg-sky-100 text-sky-600 dark:bg-sky-900/40 dark:text-sky-300';
  if (type.includes('call') || type.includes('campaign')) return 'bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-200';
  return 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-300';
}

function DashboardSectionHeader({
  icon: Icon,
  title,
  subtitle,
}: {
  icon: typeof Phone;
  title: string;
  subtitle?: string;
}) {
  return (
    <div className="mb-4">
      <h3 className="text-base font-semibold text-gray-900 dark:text-white flex items-center gap-2">
        <Icon className="w-[18px] h-[18px] text-gray-400 dark:text-gray-500 shrink-0" strokeWidth={2} />
        {title}
      </h3>
      {subtitle ? <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">{subtitle}</p> : null}
    </div>
  );
}

function formatApptWhen(iso: string | null): string {
  if (!iso) return 'Time pending';
  const d = new Date(iso);
  return d.toLocaleString(undefined, {
    month: 'short',
    day: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  });
}

export default function Dashboard() {
  const navigate = useNavigate();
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
  const [appointments, setAppointments] = useState<DashboardAppointmentItem[]>([]);
  const [chatActivity, setChatActivity] = useState<DashboardChatActivityItem[]>([]);
  const [chatPreview, setChatPreview] = useState<{ projectId: string; conversationId: string } | null>(null);
  const [activityFeed, setActivityFeed] = useState<DashboardNotification[]>([]);
  const [activityTab, setActivityTab] = useState<ActivityTab>('all');
  const [activityLoading, setActivityLoading] = useState(true);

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
      if (status === 'ringing' || status === 'initiated') return 'Ringing...';
      return '-';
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
        dashboardApi.getAppointments({ limit: 8, days: 30 }).catch(() => ({ data: { appointments: [] } })),
        dashboardApi.getChatActivity({ limit: 8, days: 30 }).catch(() => ({ data: { items: [] } })),
        notificationsApi.list(25).catch(() => ({ data: { notifications: [] } })),
      ]).then(([summaryRes, apptRes, chatRes, notifRes]) => {
        setIntSummary(summaryRes.data || {});
        setAppointments(apptRes.data?.appointments || []);
        setChatActivity(chatRes.data?.items || []);
        setActivityFeed(notifRes.data?.notifications || []);
        setActivityLoading(false);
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

  const totalIntRecords = Object.values(intSummary).reduce((sum, v) => sum + v.total_records, 0);
  const totalIntEvents = Object.values(intSummary).reduce((sum, v) => sum + v.total_events, 0);

  const filteredActivity = useMemo(
    () => activityFeed.filter((n) => notificationMatchesTab(n.type, activityTab)),
    [activityFeed, activityTab],
  );

  const getActivityIcon = (type: string) => {
    if (type.includes('integration')) return <CheckCircle2 className="w-4 h-4" />;
    if (type === 'meeting_booked') return <CalendarCheck className="w-4 h-4" />;
    if (type.includes('lead')) return <Users className="w-4 h-4" />;
    if (type.includes('call') || type.includes('campaign')) return <Phone className="w-4 h-4" />;
    return <Bell className="w-4 h-4" />;
  };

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

  const dashboardAsideWidth = 'minmax(272px, 296px)';

  const chatWidget = (
    <div className="card flex flex-col !p-4 border border-gray-100 dark:border-gray-700/80 shadow-sm rounded-2xl min-h-0">
      <DashboardSectionHeader
        icon={Headphones}
        title="Chat & live agent"
        subtitle="Hand-offs and human-active chats, last 30 days"
      />
      {chatActivity.length > 0 ? (
        <ul className="divide-y divide-gray-100 dark:divide-gray-700 max-h-[200px] overflow-y-auto -mx-0.5 flex-1 min-h-0">
          {chatActivity.map((c) => (
            <li key={c.conversation_id}>
              <button
                type="button"
                onClick={() =>
                  setChatPreview({
                    projectId: c.chat_project_id,
                    conversationId: c.conversation_id,
                  })
                }
                className="w-full text-left px-1 py-2.5 hover:bg-gray-50 dark:hover:bg-gray-800/60 rounded-lg transition-colors"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0 flex items-center gap-2">
                    {c.pending_handoff ? (
                      <span className="w-2 h-2 rounded-full bg-amber-500 shrink-0 mt-1.5" title="Pending handoff" />
                    ) : (
                      <MessageCircle className="w-4 h-4 text-gray-400 shrink-0 mt-0.5" />
                    )}
                    <div className="min-w-0">
                      <p className="text-sm font-medium text-gray-900 dark:text-white truncate">
                        {c.customer_label || c.customer_phone || 'Visitor'}
                      </p>
                      <p className="text-xs text-gray-500 dark:text-gray-400 truncate">
                        {c.project_name} - {c.channel}
                        {c.status === 'human_active' ? ' - Live agent' : ''}
                      </p>
                    </div>
                  </div>
                </div>
                {c.last_message_preview ? (
                  <p className="text-xs text-gray-400 mt-1 line-clamp-2 pl-6">{c.last_message_preview}</p>
                ) : null}
              </button>
            </li>
          ))}
        </ul>
      ) : (
        <div className="flex flex-col items-center justify-center flex-1 py-6 text-sm text-gray-400 dark:text-gray-500 text-center px-3">
          No hand-offs or live agent chats yet.
          <Link to="/app/chat" className="text-primary-600 dark:text-primary-400 text-xs mt-2 hover:underline font-medium">
            View chat projects
          </Link>
        </div>
      )}
    </div>
  );

  const activityPanel = (
    <aside className="card p-0 flex flex-col flex-1 min-h-[260px] border-gray-200/80 dark:border-gray-700/80 shadow-sm overflow-hidden">
      <div className="px-4 pt-4 pb-0 border-b border-gray-100 dark:border-gray-700">
        <h3 className="text-base font-semibold text-gray-900 dark:text-white flex items-center gap-2">
          <History className="w-4 h-4 text-gray-400" />
          Activity
        </h3>
        <div className="flex gap-3 sm:gap-4 mt-3 -mb-px overflow-x-auto">
          {(
            [
              ['all', 'All'],
              ['calls', 'Calls'],
              ['leads', 'Leads'],
              ['integrations', 'Integrations'],
            ] as const
          ).map(([tab, label]) => (
            <button
              key={tab}
              type="button"
              onClick={() => setActivityTab(tab)}
              className={cn(
                'pb-2.5 text-xs font-semibold whitespace-nowrap transition-colors border-b-2',
                activityTab === tab
                  ? 'text-primary-600 dark:text-primary-400 border-primary-600 dark:border-primary-400'
                  : 'text-gray-500 dark:text-gray-400 border-transparent hover:text-gray-700 dark:hover:text-gray-300',
              )}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      <div className="flex-1 overflow-y-auto max-h-[min(520px,calc(100vh-12rem))]">
        {activityLoading ? (
          <div className="px-4 py-10 text-center text-sm text-gray-400">Loading activity...</div>
        ) : filteredActivity.length === 0 ? (
          <div className="px-4 py-10 text-center">
            <Bell className="w-8 h-8 text-gray-300 dark:text-gray-600 mx-auto mb-2" />
            <p className="text-sm text-gray-500 dark:text-gray-400">No activity in this filter yet.</p>
          </div>
        ) : (
          <ul className="divide-y divide-gray-50 dark:divide-gray-800">
            {filteredActivity.slice(0, 25).map((n) => (
              <li key={n.id}>
                <Link
                  to={n.link.startsWith('/app') ? n.link : `/app${n.link}`}
                  className="flex gap-3 px-4 py-3 hover:bg-gray-50/80 dark:hover:bg-gray-800/50 transition-colors"
                >
                  <div
                    className={cn(
                      'flex-shrink-0 w-9 h-9 rounded-full flex items-center justify-center',
                      activityIconShell(n.type),
                    )}
                  >
                    {getActivityIcon(n.type)}
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-semibold text-gray-900 dark:text-white leading-snug">{n.title}</p>
                    <p className="text-xs text-gray-500 dark:text-gray-400 line-clamp-2 mt-0.5">{n.message}</p>
                    <p className="text-[11px] text-gray-400 dark:text-gray-500 mt-1">{formatRelativeTimeAgo(n.created_at)}</p>
                  </div>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </aside>
  );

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
    <div className="space-y-3">
      <motion.div
        initial={{ opacity: 0, y: -8 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.4 }}
      >
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Dashboard</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">Overview of your AI calling operations and integration activity</p>
      </motion.div>

      <div
        className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_var(--dashboard-aside)] gap-3 items-start"
        style={{ ['--dashboard-aside' as string]: dashboardAsideWidth }}
      >
        <div className="flex flex-col gap-3 min-w-0 lg:col-start-1">
      <div
        className={cn(
          'rounded-2xl border px-4 py-3 sm:px-5 sm:py-3 shadow-sm',
          phoneStatus?.phone_number
            ? 'border-[#dcfce7] bg-[#f0fff4] dark:bg-green-950/30 dark:border-green-900/45'
            : 'border-amber-200 bg-amber-50 dark:bg-amber-900/30 dark:border-amber-800',
        )}
      >
        {phoneStatus?.phone_number ? (
          <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
            <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5 sm:gap-x-3 min-w-0">
              <div className="flex items-center justify-center w-10 h-10 rounded-xl shrink-0 bg-[#dcfce7] dark:bg-green-900/45 border border-green-100/80 dark:border-green-800/40">
                <Phone className="w-[18px] h-[18px] text-green-600 dark:text-green-400" strokeWidth={2.25} />
              </div>
              <span className="text-sm font-normal text-gray-600 dark:text-gray-300">Your Outbound Phone Number</span>
              <span className="text-base sm:text-[17px] font-bold text-gray-900 dark:text-white tracking-tight">
                {phoneStatus.phone_number}
              </span>
              {phoneStatus.is_auto_provisioned ? (
                <span className="inline-flex items-center px-2.5 py-0.5 text-xs font-medium rounded-full bg-green-100/90 text-green-800 dark:bg-green-900/50 dark:text-green-200">
                  Auto
                </span>
              ) : (
                <span className="inline-flex items-center gap-1.5 flex-wrap">
                  {phoneStatus.status === 'active' && (
                    <span className="inline-flex items-center gap-0.5 pl-2.5 pr-1.5 py-0.5 text-xs font-medium rounded-full bg-sky-100 text-sky-700 dark:bg-sky-950/55 dark:text-sky-200">
                      Manual
                      <ChevronDown className="w-3.5 h-3.5 opacity-75" aria-hidden />
                    </span>
                  )}
                  {phoneStatus.status === 'pending' && (
                    <span className="text-xs font-medium text-amber-700 dark:text-amber-300">Provisioning...</span>
                  )}
                  {phoneStatus.status === 'releasing' && (
                    <span className="text-xs font-medium text-orange-700 dark:text-orange-300">Releasing...</span>
                  )}
                  {regionShort(phoneStatus.region) ? (
                    <span className="text-sm text-gray-500 dark:text-gray-400">
                      <span className="text-gray-300 dark:text-gray-600 mr-1">•</span>
                      {regionShort(phoneStatus.region)}
                    </span>
                  ) : null}
                </span>
              )}
            </div>
            <div className="flex items-center gap-3 shrink-0 ml-auto">
              {tenant && isFreePlan && (
                <Link to="/billing" className="btn-primary text-xs py-1.5 px-3 flex items-center gap-1.5 whitespace-nowrap">
                  <ArrowUp className="w-3.5 h-3.5" />
                  Upgrade
                </Link>
              )}
              <p className="text-sm text-gray-600 dark:text-gray-300 whitespace-nowrap">
                Status{' '}
                <span
                  className={cn(
                    'font-bold capitalize',
                    phoneStatus.status === 'active' && 'text-green-600 dark:text-green-400',
                    phoneStatus.status === 'pending' && 'text-amber-600 dark:text-amber-400',
                    phoneStatus.status === 'releasing' && 'text-orange-600 dark:text-orange-400',
                    !['active', 'pending', 'releasing'].includes(phoneStatus.status) && 'text-gray-800 dark:text-gray-100',
                  )}
                >
                  {phoneStatus.status}
                </span>
              </p>
            </div>
          </div>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex items-center justify-center w-10 h-10 rounded-lg shrink-0 bg-amber-100 dark:bg-amber-900/50">
                <Phone className="w-5 h-5 text-amber-600 dark:text-amber-300" />
              </div>
              <div>
                <p className="text-sm font-semibold text-amber-900 dark:text-amber-100">No phone number configured</p>
                <p className="text-xs text-amber-700/90 dark:text-amber-300/90 mt-0.5">
                  {phoneStatus?.status === 'pending'
                    ? 'Phone number is being provisioned...'
                    : isFreePlan
                      ? 'Upgrade your plan to get a number'
                      : 'Set up a number in Settings'}
                </p>
              </div>
            </div>
            {tenant && isFreePlan && (
              <Link to="/billing" className="btn-primary text-xs py-1.5 px-3 flex items-center gap-1.5">
                <ArrowUp className="w-3.5 h-3.5" />
                Upgrade plan
              </Link>
            )}
          </div>
        )}
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
        {statCards.map((stat, i) => (
          <motion.div
            key={stat.name}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.03, duration: 0.25 }}
            className="bg-white dark:bg-gray-800/95 border border-gray-100 dark:border-gray-700/80 shadow-sm rounded-2xl p-3 flex flex-col justify-between min-h-[5.25rem] gap-2"
          >
            <div className={cn('flex items-center justify-center w-8 h-8 rounded-lg shrink-0', stat.bgColor)}>
              <stat.icon className={cn('w-4 h-4', stat.color)} />
            </div>
            <div className="min-w-0">
              <p className="text-[11px] font-medium text-gray-500 dark:text-gray-400 leading-snug">{stat.name}</p>
              <p className="text-lg font-bold text-gray-900 dark:text-white tabular-nums leading-tight mt-0.5">{stat.value}</p>
            </div>
          </motion.div>
        ))}
      </div>

      <div className="lg:hidden">{chatWidget}</div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {/* Live Call */}
            <div
              className={cn(
                'card !p-5 flex flex-col min-h-[200px] border border-gray-100 dark:border-gray-700/80 shadow-sm rounded-2xl',
                isCalling && 'border-green-200 dark:border-green-800/60 bg-green-50/30 dark:bg-green-950/15',
              )}
            >
              <DashboardSectionHeader icon={Headphones} title="Live Call" />
              <div className="flex flex-col items-center justify-center flex-1 py-4">
                {isCalling && currentCall ? (
                  <>
                    <motion.div
                      animate={{ scale: [1, 1.05, 1] }}
                      transition={{ repeat: Infinity, duration: 2 }}
                      className="w-14 h-14 rounded-full bg-green-100 dark:bg-green-900/50 flex items-center justify-center mb-3"
                    >
                      <Phone className="w-6 h-6 text-green-600 dark:text-green-300" />
                    </motion.div>
                    <span className="px-3 py-1 rounded-full text-xs font-semibold bg-green-100 text-green-700 dark:bg-green-900/50 dark:text-green-300 mb-2">
                      Active
                    </span>
                    <p className="text-sm font-semibold text-gray-900 dark:text-white text-center truncate max-w-full px-2">
                      {currentCall.lead_name}
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400 font-mono mt-0.5">{currentCall.lead_phone}</p>
                    <p className="text-xs text-gray-400 mt-2">
                      {formatCallDuration(currentCall.started_at, currentCall.created_at, currentCall.status)}
                    </p>
                    <button
                      type="button"
                      onClick={() => handleEndCall(currentCall.id)}
                      disabled={endingCallId === currentCall.id}
                      className="mt-4 py-2 px-4 rounded-full bg-red-500 hover:bg-red-600 text-white text-xs font-semibold flex items-center gap-2 disabled:opacity-70"
                    >
                      {endingCallId === currentCall.id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <PhoneOff className="w-3.5 h-3.5" />
                      )}
                      End call
                    </button>
                  </>
                ) : (
                  <>
                    <div className="w-14 h-14 rounded-full bg-gray-100 dark:bg-gray-700/60 flex items-center justify-center mb-3">
                      <PhoneOff className="w-6 h-6 text-gray-400 dark:text-gray-500" />
                    </div>
                    <span className="px-4 py-1.5 rounded-full text-xs font-semibold bg-gray-100 text-gray-500 dark:bg-gray-700 dark:text-gray-400">
                      Inactive
                    </span>
                    <p className="text-xs text-gray-400 dark:text-gray-500 mt-4 text-center">Start a call from Leads</p>
                  </>
                )}
              </div>
            </div>

            {/* Appointments */}
            <div className="card flex flex-col !p-5 border border-gray-100 dark:border-gray-700/80 shadow-sm rounded-2xl min-h-[200px]">
              <DashboardSectionHeader
                icon={CalendarCheck}
                title="Appointments"
                subtitle="Upcoming and recent, last 30 days"
              />
          {appointments.length > 0 ? (
            <ul className="divide-y divide-gray-100 dark:divide-gray-700 max-h-[280px] overflow-y-auto -mx-2">
              {appointments.map((a) => (
                <li key={a.id}>
                  <button
                    type="button"
                    onClick={() => {
                      if (a.channel === 'voice' || !a.chat_project_id) {
                        navigate('/app/calls');
                      } else {
                        navigate(`/app/chat/projects/${a.chat_project_id}/appointments`);
                      }
                    }}
                    className="w-full text-left px-2 py-3 hover:bg-gray-50 dark:hover:bg-gray-800/60 rounded-lg transition-colors"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-gray-900 dark:text-white truncate">
                          {a.guest_name || a.guest_email || 'Guest'}
                        </p>
                        <p className="text-xs text-gray-500 dark:text-gray-400 truncate">
                          {a.project_name} - {a.channel}
                          {a.direction ? ` (${a.direction})` : ''}
                        </p>
                      </div>
                      <span className="text-[10px] font-medium uppercase shrink-0 px-2 py-0.5 rounded-full bg-primary-50 dark:bg-primary-900/30 text-primary-700 dark:text-primary-300">
                        {a.status.replace(/_/g, ' ')}
                      </span>
                    </div>
                    <p className="text-xs text-gray-400 mt-1">{formatApptWhen(a.start_at)}</p>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <div className="flex flex-col items-center justify-center flex-1 min-h-[140px] text-sm text-gray-400 dark:text-gray-500 text-center px-4">
              No appointments yet.
              <Link
                to="/app/calls"
                className="text-primary-600 dark:text-primary-400 text-xs mt-2 hover:underline font-medium"
              >
                View calls and voice meetings
              </Link>
              <Link
                to="/app/chat"
                className="text-primary-600 dark:text-primary-400 text-xs mt-1 hover:underline font-medium"
              >
                Chat agent appointments
              </Link>
            </div>
          )}
            </div>

      </div>

      <div className="flex flex-col gap-3">
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 items-stretch">
          <div className="card !p-4 sm:!p-5 border border-gray-100 dark:border-gray-700/80 shadow-sm rounded-2xl flex flex-col min-h-0 lg:min-h-[280px]">
            <DashboardSectionHeader icon={Activity} title="Integration Summary" />
            {integrationBarData.length > 0 ? (
              <div className="overflow-x-auto -mx-1 flex-1">
                <table className="w-full min-w-[340px]">
                  <thead>
                    <tr className="border-b border-gray-100 dark:border-gray-700">
                      <th className="text-left text-[10px] font-semibold text-gray-400 uppercase tracking-wider pb-2 pr-1">
                        Integration
                      </th>
                      <th className="text-center text-[10px] font-semibold text-gray-400 uppercase tracking-wider pb-2 px-1">
                        Events
                      </th>
                      <th className="text-center text-[10px] font-semibold text-gray-400 uppercase tracking-wider pb-2 px-1">
                        Records
                      </th>
                      <th className="text-center text-[10px] font-semibold text-gray-400 uppercase tracking-wider pb-2 px-1">
                        Success
                      </th>
                      <th className="text-center text-[10px] font-semibold text-gray-400 uppercase tracking-wider pb-2 px-1">
                        Failed
                      </th>
                      <th className="text-right text-[10px] font-semibold text-gray-400 uppercase tracking-wider pb-2 pl-1 min-w-[5.5rem]">
                        Success Rate
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-50 dark:divide-gray-800/80">
                    {integrationBarData.map((row) => {
                      const total = row.success + row.failed;
                      const rate = total > 0 ? Math.round((row.success / total) * 100) : 100;
                      return (
                        <tr key={row.name}>
                          <td className="py-2 pr-1">
                            <div className="flex items-center gap-1.5 min-w-0">
                              <div className="w-2 h-2 rounded-full shrink-0" style={{ backgroundColor: row.fill }} />
                              <span className="text-xs font-medium text-gray-900 dark:text-white truncate">{row.name}</span>
                            </div>
                          </td>
                          <td className="py-2 text-xs text-gray-600 dark:text-gray-300 text-center tabular-nums">{row.events}</td>
                          <td className="py-2 text-xs text-gray-600 dark:text-gray-300 text-center tabular-nums">{row.records}</td>
                          <td className="py-2 text-center">
                            <span className="text-xs font-medium text-green-600 dark:text-green-400 tabular-nums">{row.success}</span>
                          </td>
                          <td className="py-2 text-center">
                            <span
                              className={cn(
                                'text-xs font-medium tabular-nums',
                                row.failed > 0 ? 'text-red-500' : 'text-gray-300 dark:text-gray-600',
                              )}
                            >
                              {row.failed}
                            </span>
                          </td>
                          <td className="py-2 pl-1">
                            <div className="flex items-center justify-end gap-1.5">
                              <div className="w-14 sm:w-16 bg-gray-100 dark:bg-gray-700 rounded-full h-2.5 overflow-hidden">
                                <div className="bg-[#22c55e] h-2.5 rounded-full" style={{ width: `${rate}%` }} />
                              </div>
                              <span className="text-[11px] font-semibold text-gray-600 dark:text-gray-300 tabular-nums w-8 text-right">
                                {rate}%
                              </span>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            ) : (
              <p className="text-sm text-gray-400 dark:text-gray-500 text-center py-6 flex-1">No integration activity in the last 30 days.</p>
            )}
          </div>

          <div className="card !p-4 sm:!p-5 border border-gray-100 dark:border-gray-700/80 shadow-sm rounded-2xl flex flex-col lg:min-h-[280px]">
            <DashboardSectionHeader icon={Users} title="Lead Distribution" />
            {leadStats?.by_status && Object.keys(leadStats.by_status).length > 0 ? (
              <div className="space-y-2.5 flex-1">
                {Object.entries(leadStats.by_status).map(([status, count]) => (
                  <div key={status} className="flex items-center gap-2 min-w-0">
                    <span className={cn('badge shrink-0 max-w-[45%] truncate', getStatusColor(status))}>
                      {status.replace(/_/g, ' ')}
                    </span>
                    <div className="flex-1 min-w-[3rem] bg-gray-100 dark:bg-gray-700 rounded-full h-2 overflow-hidden">
                      <div
                        className="bg-blue-600 h-2 rounded-full"
                        style={{
                          width: `${Math.min(100, ((count as number) / (leadStats.total || 1)) * 100)}%`,
                        }}
                      />
                    </div>
                    <span className="text-sm font-semibold text-gray-800 dark:text-gray-200 w-5 text-right tabular-nums shrink-0">
                      {count as number}
                    </span>
                  </div>
                ))}
              </div>
            ) : (
              <p className="text-sm text-gray-400 dark:text-gray-500 text-center py-8 flex-1">No leads yet. Import leads to get started.</p>
            )}
          </div>

          <div className="card !p-4 sm:!p-5 border border-gray-100 dark:border-gray-700/80 shadow-sm rounded-2xl flex flex-col lg:min-h-[280px]">
            <DashboardSectionHeader icon={TrendingUp} title="Interest Levels" />
            {callStats?.by_interest && Object.keys(callStats.by_interest).length > 0 ? (
              <div className="space-y-3 flex-1">
                {Object.entries(callStats.by_interest).map(([level, count]) => (
                  <div key={level} className="flex items-center justify-between gap-3">
                    <span className={cn('badge shrink-0', getStatusColor(level))}>{level.replace(/_/g, ' ')}</span>
                    <span className="text-sm font-medium text-gray-700 dark:text-gray-300 whitespace-nowrap">
                      {count as number} calls
                    </span>
                  </div>
                ))}
              </div>
            ) : callStats?.by_status && Object.keys(callStats.by_status).length > 0 ? (
              <div className="space-y-3 flex-1">
                {Object.entries(callStats.by_status).map(([status, count]) => (
                  <div key={status} className="flex items-center justify-between gap-3">
                    <span className={cn('badge shrink-0', getStatusColor(status))}>{status.replace(/_/g, ' ')}</span>
                    <span className="text-sm font-medium text-gray-700 dark:text-gray-300 whitespace-nowrap">
                      {count as number} calls
                    </span>
                  </div>
                ))}
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-auto pt-1">Interest levels are set when AI completes a call.</p>
              </div>
            ) : (
              <p className="text-sm text-gray-400 dark:text-gray-500 text-center py-8 flex-1">
                No call data yet. Start a campaign to see interest levels.
              </p>
            )}
          </div>
        </div>

        <div className="card !p-4 sm:!p-5 border border-gray-100 dark:border-gray-700/80 shadow-sm rounded-2xl">
          <DashboardSectionHeader icon={Megaphone} title="Campaigns" />
          {campaigns.length > 0 ? (
            <div className="overflow-x-auto">
              <table className="w-full">
                <thead>
                  <tr className="border-b border-gray-100 dark:border-gray-700">
                    <th className="text-left text-[10px] font-semibold text-gray-400 uppercase tracking-wider pb-2.5 pt-0.5">
                      Name
                    </th>
                    <th className="text-left text-[10px] font-semibold text-gray-400 uppercase tracking-wider pb-2.5 pt-0.5">
                      Status
                    </th>
                    <th className="text-center text-[10px] font-semibold text-gray-400 uppercase tracking-wider pb-2.5 pt-0.5">
                      Calls
                    </th>
                    <th className="text-center text-[10px] font-semibold text-gray-400 uppercase tracking-wider pb-2.5 pt-0.5">
                      Meetings
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50 dark:divide-gray-800">
                  {campaigns.slice(0, 5).map((campaign) => (
                    <tr key={campaign.id}>
                      <td className="py-2.5 text-sm font-semibold text-gray-900 dark:text-white">{campaign.name}</td>
                      <td className="py-2.5">
                        <span className={cn('badge', getStatusColor(campaign.status))}>{campaign.status}</span>
                      </td>
                      <td className="py-2.5 text-sm text-gray-600 dark:text-gray-400 text-center tabular-nums">
                        {campaign.completed_calls}
                      </td>
                      <td className="py-2.5 text-sm text-gray-600 dark:text-gray-400 text-center tabular-nums">
                        {campaign.meetings_booked}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <p className="text-sm text-gray-400 dark:text-gray-500 text-center py-8">No campaigns yet. Create one to start calling.</p>
          )}
        </div>
      </div>

      <div className="lg:hidden">{activityPanel}</div>
        </div>

        <motion.aside
          initial={{ opacity: 0, y: 8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.35, delay: 0.05 }}
          className="hidden lg:flex flex-col gap-3 w-full min-w-0 lg:col-start-2 lg:sticky lg:top-4 lg:self-start"
        >
          {chatWidget}
          {activityPanel}
        </motion.aside>
      </div>

      {chatPreview && (
        <LiveChatModal
          projectId={chatPreview.projectId}
          conversationId={chatPreview.conversationId}
          onClose={() => setChatPreview(null)}
          recordsHref={`/app/chat/projects/${chatPreview.projectId}/records?conversation=${chatPreview.conversationId}&handoff=1`}
        />
      )}
    </div>
  );
}
