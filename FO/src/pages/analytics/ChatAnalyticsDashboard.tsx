import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import {
  AlertCircle,
  BarChart3,
  Download,
  ExternalLink,
  Globe,
  Loader2,
  MessageSquare,
  Phone,
  RefreshCw,
  Search,
  Settings,
  Sparkles,
  TrendingUp,
  Users,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { chatAnalysisApi, chatProjectApi } from '../../services/api';
import AdminPagination from '../../components/admin/AdminPagination';
import KeywordSearchersModal from '../../components/analytics/KeywordSearchersModal';
import { cn } from '../../lib/utils';
import { useThemeStore } from '../../store/themeStore';
import type { ChatProject } from '../../types';

type RangePreset = '1m' | '30m' | '1h' | '1w' | '2w' | '1mo' | 'all' | 'custom';
type ChannelFilter = 'all' | 'embed' | 'whatsapp';

const RANGE_OPTIONS: { id: RangePreset; label: string }[] = [
  { id: '1m', label: '1 min' },
  { id: '30m', label: '30 min' },
  { id: '1h', label: '1 hour' },
  { id: '1w', label: '1 week' },
  { id: '2w', label: '2 weeks' },
  { id: '1mo', label: '1 month' },
  { id: 'all', label: 'All time' },
];

const TYPE_COLORS: Record<string, string> = {
  shop: '#8b5cf6',
  faq: '#06b6d4',
  chat: '#64748b',
  handoff: '#f59e0b',
};

const CHANNEL_COLORS: Record<string, string> = {
  whatsapp: '#22c55e',
  embed: '#3b82f6',
};

const TIMEZONES = [
  'UTC',
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'Europe/London',
  'Europe/Paris',
  'Asia/Dubai',
  'Asia/Karachi',
  'Asia/Kolkata',
  'Asia/Singapore',
  'Australia/Sydney',
];

const REASON_CHART_COLORS: Record<string, string> = {
  no_catalog_match: '#ef4444',
  catalog_match_not_shown: '#f59e0b',
  fix_not_configured: '#8b5cf6',
  fix_configured: '#22c55e',
  no_catalog_connected: '#64748b',
};

function refreshMsForRange(preset: RangePreset): number {
  if (preset === '1m') return 30_000;
  if (preset === '30m' || preset === '1h') return 60_000;
  return 300_000;
}

function engineBadge(engine: string, label: string) {
  const cls =
    engine === 'ai_ready'
      ? 'bg-violet-100 text-violet-800 dark:bg-violet-900/40 dark:text-violet-300'
      : engine === 'collecting'
        ? 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300'
        : 'bg-gray-100 text-gray-700 dark:bg-gray-800 dark:text-gray-300';
  return (
    <span className={`inline-flex px-2.5 py-1 rounded-full text-xs font-medium ${cls}`}>{label}</span>
  );
}

interface DashboardPayload {
  project_id: string;
  project_name: string;
  range_preset: string;
  from: string;
  to: string;
  refreshed_at: string;
  overview: Record<string, unknown>;
  keywords: {
    keywords: Record<string, unknown>[];
    total: number;
    page: number;
    page_size: number;
    total_pages: number;
  };
  conversation_types: {
    conversation_types: Record<string, number>;
    conversation_types_pct: Record<string, number>;
    channel_split: Record<string, number>;
    daily_series: { date: string; shop: number; faq: number; chat: number; handoff: number }[];
  };
  zero_result_keywords: { keyword: string; count: number }[];
  recommended_actions: { type: string; title: string; detail: string }[];
  predictions: Record<string, unknown>;
  ml_panel: Record<string, unknown>;
  health?: {
    analytics_events_total: number;
    ai_messages_total: number;
    conversations_total: number;
    needs_backfill: boolean;
    backfill_auto?: boolean;
    created_events?: number;
    skipped_existing?: number;
  };
}

export default function ChatAnalyticsDashboard() {
  const [searchParams, setSearchParams] = useSearchParams();
  const isDark = useThemeStore((s) => s.theme === 'dark');

  const [projects, setProjects] = useState<ChatProject[]>([]);
  const [loadingProjects, setLoadingProjects] = useState(true);
  const [projectId, setProjectId] = useState(searchParams.get('project') || '');
  const [range, setRange] = useState<RangePreset>((searchParams.get('range') as RangePreset) || '1w');
  const [channel, setChannel] = useState<ChannelFilter>('all');
  const [customFrom, setCustomFrom] = useState('');
  const [customTo, setCustomTo] = useState('');
  const [dashboard, setDashboard] = useState<DashboardPayload | null>(null);
  const [loading, setLoading] = useState(false);
  const [kwPage, setKwPage] = useState(1);
  const [zeroAuditPage, setZeroAuditPage] = useState(1);
  const ZERO_AUDIT_PAGE_SIZE = 10;
  const [selectedKeyword, setSelectedKeyword] = useState<string | null>(null);
  const [searchersKeyword, setSearchersKeyword] = useState<string | null>(null);
  const [termProducts, setTermProducts] = useState<
    { product_id: string; count: number; title?: string | null; product_url?: string | null }[]
  >([]);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [settings, setSettings] = useState<Record<string, unknown> | null>(null);
  const [training, setTraining] = useState(false);
  const [backfilling, setBackfilling] = useState(false);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  const backfillToastShown = useRef(false);
  const [trainSchedule, setTrainSchedule] = useState({
    schedule: 'daily',
    train_time: '02:00',
    timezone: 'UTC',
  });
  const [zeroAudit, setZeroAudit] = useState<Record<string, unknown> | null>(null);
  const [relevance, setRelevance] = useState<Record<string, unknown> | null>(null);
  const [insightsLoading, setInsightsLoading] = useState(false);
  const [relevanceBackfilling, setRelevanceBackfilling] = useState(false);

  const channelParam = channel === 'all' ? undefined : channel;

  const insightsParams = useMemo(() => {
    const params: Record<string, string> = {};
    if (range === 'custom' && customFrom && customTo) {
      params.from = new Date(customFrom).toISOString();
      params.to = new Date(customTo).toISOString();
    } else if (range !== 'custom') {
      params.range = range;
    }
    if (channelParam) params.channel = channelParam;
    return params;
  }, [range, customFrom, customTo, channelParam]);

  const zeroAuditParams = useMemo(() => {
    const params: Record<string, string | number> = {
      page: zeroAuditPage,
      page_size: ZERO_AUDIT_PAGE_SIZE,
    };
    if (range === 'custom' && customFrom && customTo) {
      params.from = new Date(customFrom).toISOString();
      params.to = new Date(customTo).toISOString();
    } else if (range !== 'custom') {
      params.range = range;
    }
    if (channelParam) params.channel = channelParam;
    return params;
  }, [range, customFrom, customTo, channelParam, zeroAuditPage]);

  const dashboardParams = useMemo(() => {
    const params: Record<string, string | number> = {
      keyword_page: kwPage,
      keyword_page_size: 25,
    };
    if (range === 'custom' && customFrom && customTo) {
      params.from = new Date(customFrom).toISOString();
      params.to = new Date(customTo).toISOString();
    } else if (range !== 'custom') {
      params.range = range;
    }
    if (channelParam) params.channel = channelParam;
    return params;
  }, [range, customFrom, customTo, channelParam, kwPage]);

  useEffect(() => {
    chatProjectApi
      .list({ page_size: 100 })
      .then(({ data }) => {
        const list = data.projects || [];
        setProjects(list);
        if (!projectId && list.length > 0) {
          setProjectId(list[0].id);
        }
      })
      .catch(() => toast.error('Failed to load chat projects'))
      .finally(() => setLoadingProjects(false));
  }, []);

  useEffect(() => {
    const next = new URLSearchParams(searchParams);
    if (projectId) next.set('project', projectId);
    if (range) next.set('range', range);
    setSearchParams(next, { replace: true });
  }, [projectId, range]);

  const loadDashboard = useCallback(async (silent = false) => {
    if (!projectId) return;
    if (!silent) setLoading(true);
    setInsightsLoading(true);
    try {
      const [dashRes, auditRes, relRes] = await Promise.all([
        chatAnalysisApi.dashboard(projectId, dashboardParams),
        chatAnalysisApi.zeroResultAudit(projectId, zeroAuditParams),
        chatAnalysisApi.relevance(projectId, insightsParams),
      ]);
      const data = dashRes.data as DashboardPayload;
      setDashboard(data);
      setZeroAudit(auditRes.data as Record<string, unknown>);
      setRelevance(relRes.data as Record<string, unknown>);
      const panel = data.ml_panel;
      if (panel) {
        setTrainSchedule({
          schedule: String(panel.train_schedule || 'daily'),
          train_time: String(panel.train_time || '02:00'),
          timezone: String(panel.train_timezone || 'UTC'),
        });
      }
      setLastRefresh(new Date());
    } catch {
      if (!silent) toast.error('Failed to load analytics dashboard');
    } finally {
      if (!silent) setLoading(false);
      setInsightsLoading(false);
    }
  }, [projectId, dashboardParams, insightsParams, zeroAuditParams]);

  useEffect(() => {
    setZeroAuditPage(1);
  }, [projectId, range, customFrom, customTo, channelParam]);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  useEffect(() => {
    if (!projectId) return;
    const ms = refreshMsForRange(range);
    const id = window.setInterval(() => loadDashboard(true), ms);
    return () => window.clearInterval(id);
  }, [projectId, range, loadDashboard]);

  useEffect(() => {
    if (!projectId || !selectedKeyword) {
      setTermProducts([]);
      return;
    }
    chatAnalysisApi
      .termProducts(projectId, selectedKeyword)
      .then(({ data }) =>
        setTermProducts((data as { products: typeof termProducts }).products || []),
      )
      .catch(() => setTermProducts([]));
  }, [projectId, selectedKeyword]);

  useEffect(() => {
    if (!dashboard?.health?.backfill_auto || backfillToastShown.current) return;
    const created = dashboard.health.created_events ?? 0;
    if (created > 0) {
      backfillToastShown.current = true;
      toast.success(`Imported ${created.toLocaleString()} chat events from history`);
    }
  }, [dashboard?.health]);

  useEffect(() => {
    backfillToastShown.current = false;
  }, [projectId]);

  const searchersRangeParams = useMemo(() => {
    const params: Record<string, string | undefined> = {};
    if (range !== 'custom') params.range = range;
    if (channelParam) params.channel = channelParam;
    return params;
  }, [range, channelParam]);

  const loadSettings = useCallback(async () => {
    if (!projectId) return;
    const { data } = await chatAnalysisApi.settings(projectId);
    setSettings(data as Record<string, unknown>);
  }, [projectId]);

  useEffect(() => {
    if (settingsOpen) loadSettings();
  }, [settingsOpen, loadSettings]);

  const overview = dashboard?.overview as Record<string, unknown> | undefined;
  const health = dashboard?.health;
  const ml = dashboard?.ml_panel as Record<string, unknown> | undefined;
  const types = dashboard?.conversation_types;

  const timeSeries = (overview?.time_series as { period: string; events: number }[]) || [];
  const typePieData = types
    ? Object.entries(types.conversation_types || {}).map(([name, value]) => ({
        name: name.charAt(0).toUpperCase() + name.slice(1),
        value,
        fill: TYPE_COLORS[name] || '#94a3b8',
      }))
    : [];

  const channelPieData = types
    ? Object.entries(types.channel_split || {}).map(([name, value]) => ({
        name: name === 'whatsapp' ? 'WhatsApp' : name === 'embed' ? 'Website' : name,
        value,
        fill: CHANNEL_COLORS[name] || '#94a3b8',
      }))
    : [];

  const tooltipStyle = {
    backgroundColor: isDark ? '#1f2937' : '#fff',
    border: `1px solid ${isDark ? '#374151' : '#e5e7eb'}`,
    borderRadius: 8,
    fontSize: 12,
  };

  const handleTrainNow = async () => {
    if (!projectId) return;
    setTraining(true);
    try {
      const { data } = await chatAnalysisApi.trainNow(projectId);
      toast.success(`Training queued (${(data as { estimate?: string }).estimate || '5–15 min'})`);
      loadDashboard(true);
    } catch (err: unknown) {
      const msg = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(msg || 'Could not start training');
    } finally {
      setTraining(false);
    }
  };

  const handleScheduleSave = async () => {
    if (!projectId) return;
    try {
      await chatAnalysisApi.updateTrainSchedule(projectId, trainSchedule);
      toast.success('Training schedule saved');
      loadDashboard(true);
    } catch {
      toast.error('Failed to save schedule');
    }
  };

  const handleSettingsSave = async () => {
    if (!projectId || !settings) return;
    try {
      await chatAnalysisApi.updateSettings(projectId, {
        analytics_hybrid_enabled: settings.analytics_hybrid_enabled,
        analytics_geo_enabled: settings.analytics_geo_enabled,
        analytics_external_market_enabled: settings.analytics_external_market_enabled,
        analytics_retention_days: settings.analytics_retention_days,
        analytics_force_rules_only: settings.analytics_force_rules_only,
      });
      toast.success('Settings saved');
      loadDashboard(true);
    } catch {
      toast.error('Failed to save settings');
    }
  };

  const handleBackfill = async () => {
    if (!projectId) return;
    setBackfilling(true);
    try {
      const { data } = await chatAnalysisApi.backfill(projectId);
      const status = (data as { status?: string; created_events?: number }).status;
      if (status === 'queued') {
        toast.success('Import queued — refresh in a minute');
        window.setTimeout(() => loadDashboard(true), 8000);
      } else {
        const n = (data as { created_events?: number }).created_events ?? 0;
        toast.success(n > 0 ? `Imported ${n} events from chat history` : 'Chat history already imported');
        await loadDashboard(true);
      }
    } catch {
      toast.error('Failed to import chat history');
    } finally {
      setBackfilling(false);
    }
  };

  const handleRelevanceBackfill = async () => {
    if (!projectId) return;
    setRelevanceBackfilling(true);
    try {
      const { data } = await chatAnalysisApi.relevanceBackfill(projectId, insightsParams);
      const updated = (data as { updated?: number }).updated ?? 0;
      toast.success(
        updated > 0 ? `Refreshed relevance scores for ${updated} searches` : 'All searches already scored',
      );
      await loadDashboard(true);
    } catch {
      toast.error('Failed to refresh relevance scores');
    } finally {
      setRelevanceBackfilling(false);
    }
  };

  const relevanceHasData = Number(relevance?.shop_searches_with_products) > 0;

  const handleExport = async () => {
    if (!projectId) return;
    try {
      const { data } = await chatAnalysisApi.exportCsv(projectId, 'keywords');
      const url = URL.createObjectURL(new Blob([data as BlobPart], { type: 'text/csv' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `chat-keywords-${projectId}.csv`;
      a.click();
      URL.revokeObjectURL(url);
    } catch {
      toast.error('Export failed');
    }
  };

  if (loadingProjects) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <Loader2 className="w-10 h-10 text-primary-500 animate-spin" />
        <p className="text-sm text-gray-400">Loading analytics…</p>
      </div>
    );
  }

  if (projects.length === 0) {
    return (
      <div className="max-w-lg mx-auto mt-16 text-center space-y-4">
        <BarChart3 className="w-12 h-12 mx-auto text-gray-300" />
        <h1 className="text-xl font-semibold text-gray-900 dark:text-white">Chat Intelligence</h1>
        <p className="text-gray-500">Create a chat project first to view keyword and conversation analytics.</p>
        <Link to="/chat" className="btn-primary inline-flex">
          Go to Chat Agents
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6 pb-10">
      <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <BarChart3 className="w-7 h-7 text-primary-500" />
            Chat Intelligence
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Keyword trends, conversation types, and ML predictions — aggregated across all searchers.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <select
            value={projectId}
            onChange={(e) => {
              setProjectId(e.target.value);
              setKwPage(1);
            }}
            className="input py-2 min-w-[200px]"
            aria-label="Chat project"
          >
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.company_name}
              </option>
            ))}
          </select>
          <button type="button" onClick={() => loadDashboard()} className="btn-secondary flex items-center gap-1.5" disabled={loading}>
            <RefreshCw className={cn('w-4 h-4', loading && 'animate-spin')} />
            Refresh
          </button>
          <button type="button" onClick={handleExport} className="btn-secondary flex items-center gap-1.5">
            <Download className="w-4 h-4" />
            Export
          </button>
          <button type="button" onClick={() => setSettingsOpen((v) => !v)} className="btn-secondary flex items-center gap-1.5">
            <Settings className="w-4 h-4" />
            Settings
          </button>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {RANGE_OPTIONS.map((r) => (
          <button
            key={r.id}
            type="button"
            onClick={() => {
              setRange(r.id);
              setKwPage(1);
            }}
            className={cn(
              'px-3 py-1.5 rounded-lg text-sm font-medium transition-colors',
              range === r.id
                ? 'bg-primary-600 text-white'
                : 'bg-gray-100 text-gray-700 hover:bg-gray-200 dark:bg-gray-800 dark:text-gray-300 dark:hover:bg-gray-700',
            )}
          >
            {r.label}
          </button>
        ))}
        <select
          value={channel}
          onChange={(e) => setChannel(e.target.value as ChannelFilter)}
          className="input py-1.5 text-sm ml-auto"
        >
          <option value="all">All channels</option>
          <option value="whatsapp">WhatsApp only</option>
          <option value="embed">Website only</option>
        </select>
        {lastRefresh && (
          <span className="text-xs text-gray-400 w-full sm:w-auto">
            Updated {lastRefresh.toLocaleTimeString()} · auto-refresh every {refreshMsForRange(range) / 1000}s
          </span>
        )}
      </div>

      {settingsOpen && settings && (
        <div className="card space-y-4 border-primary-200 dark:border-primary-800">
          <h3 className="font-semibold text-gray-900 dark:text-white">Analysis settings</h3>
          <div className="grid sm:grid-cols-2 gap-5 text-sm">
            {[
              {
                key: 'analytics_hybrid_enabled',
                label: 'Hybrid rules + ML scoring',
                note: 'When on, intent scores blend rule-based behavior (shop searches, handoffs) with LightGBM ML predictions. High scores can flag hot leads on WhatsApp chats once ML is trained.',
              },
              {
                key: 'analytics_geo_enabled',
                label: 'Geo enrichment on events',
                note: 'When on, for website embed chats the system looks up the visitor’s IP and attaches country / region / city to analytics events.',
              },
              {
                key: 'analytics_external_market_enabled',
                label: 'External market data',
                note: 'When on, keyword analytics can include outside trend data (e.g. market interest index) so you can compare chat searches to wider market demand.',
              },
              {
                key: 'analytics_force_rules_only',
                label: 'Force rules-only (disable ML)',
                note: 'When on, LightGBM is disabled for this project and all scoring uses rules only — even if you have 500+ WhatsApp numbers and a trained model.',
              },
            ].map(({ key, label, note }) => (
              <div key={key} className="space-y-1.5">
                <label className="flex items-start gap-2 font-medium text-gray-900 dark:text-white cursor-pointer">
                  <input
                    type="checkbox"
                    className="mt-0.5 rounded border-gray-300"
                    checked={Boolean(settings[key])}
                    onChange={(e) => setSettings({ ...settings, [key]: e.target.checked })}
                  />
                  {label}
                </label>
                <p className="text-xs text-gray-500 dark:text-gray-400 pl-6 leading-relaxed">{note}</p>
              </div>
            ))}
            <div className="space-y-1.5 sm:col-span-2">
              <label className="block font-medium text-gray-900 dark:text-white">
                Retention days (analytics events)
              </label>
              <input
                type="number"
                min={30}
                max={365}
                className="input max-w-[140px]"
                value={Number(settings.analytics_retention_days) || 90}
                onChange={(e) => setSettings({ ...settings, analytics_retention_days: Number(e.target.value) })}
              />
              <p className="text-xs text-gray-500 dark:text-gray-400 leading-relaxed">
                How long analytics events are kept for this project (30–365 days). Older rows are purged nightly. This does not affect live chat messages in Chat Records.
              </p>
            </div>
          </div>
          <button type="button" onClick={handleSettingsSave} className="btn-primary">
            Save settings
          </button>
        </div>
      )}

      {loading && !dashboard ? (
        <div className="flex justify-center py-20">
          <Loader2 className="w-10 h-10 animate-spin text-primary-500" />
        </div>
      ) : overview ? (
        <>
          {health?.backfill_auto && (health.created_events ?? 0) > 0 && !health.needs_backfill && (
            <div className="card border-emerald-200 dark:border-emerald-900/50 bg-emerald-50/80 dark:bg-emerald-950/20 text-sm text-emerald-800 dark:text-emerald-200">
              Automatically imported {(health.created_events ?? 0).toLocaleString()} analytics events from existing
              chat history. New chats will appear here as they happen.
            </div>
          )}

          {health?.needs_backfill && (
            <div className="card border-amber-200 dark:border-amber-900/50 bg-amber-50/80 dark:bg-amber-950/20">
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                <div>
                  <p className="font-medium text-amber-900 dark:text-amber-200">Syncing chat history…</p>
                  <p className="text-sm text-amber-800/80 dark:text-amber-300/80 mt-1">
                    {health.ai_messages_total.toLocaleString()} AI replies in Chat Records —{' '}
                    {health.analytics_events_total.toLocaleString()} in analytics so far. Import runs automatically;
                    use Sync now if the dashboard still looks empty.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => void handleBackfill()}
                  disabled={backfilling}
                  className="btn-secondary shrink-0 flex items-center gap-2"
                >
                  {backfilling ? <Loader2 className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
                  Sync now
                </button>
              </div>
            </div>
          )}

          <div className="grid grid-cols-2 lg:grid-cols-5 gap-4">
            {[
              { label: 'Total events', value: overview.total_events, icon: MessageSquare },
              { label: 'Unique searchers', value: overview.unique_searchers, icon: Users },
              { label: 'Shop searches', value: (overview.conversation_types as Record<string, number>)?.shop, icon: Search },
              { label: 'Handoffs', value: overview.handoff_events, icon: Phone },
              { label: 'Zero results', value: overview.zero_result_events, icon: AlertCircle },
            ].map(({ label, value, icon: Icon }) => (
              <div key={label} className="card p-4">
                <div className="flex items-center gap-2 text-gray-500 text-xs mb-1">
                  <Icon className="w-3.5 h-3.5" />
                  {label}
                </div>
                <p className="text-2xl font-bold text-gray-900 dark:text-white">{Number(value) || 0}</p>
              </div>
            ))}
          </div>

          <div className="grid lg:grid-cols-3 gap-4">
            <div className="card lg:col-span-2">
              <h3 className="font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-2">
                <TrendingUp className="w-5 h-5 text-gray-400" />
                Volume over time
              </h3>
              <p className="text-xs text-gray-400 mb-4">Granularity adapts to selected range</p>
              {timeSeries.length > 0 ? (
                <ResponsiveContainer width="100%" height={280}>
                  <AreaChart data={timeSeries}>
                    <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#374151' : '#f0f0f0'} />
                    <XAxis dataKey="period" tick={{ fontSize: 11, fill: isDark ? '#9ca3af' : '#6b7280' }} />
                    <YAxis tick={{ fontSize: 11, fill: isDark ? '#9ca3af' : '#6b7280' }} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Area type="monotone" dataKey="events" stroke="#8b5cf6" fill="#8b5cf6" fillOpacity={0.25} />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-[280px] flex items-center justify-center text-sm text-gray-400">No events in this range</div>
              )}
            </div>

            <div className="card">
              <h3 className="font-semibold text-gray-900 dark:text-white mb-4">Live trending (24h)</h3>
              <ul className="space-y-2 max-h-[280px] overflow-y-auto pr-3 [scrollbar-gutter:stable]">
                {((overview.live_trending_24h as { keyword: string; count_24h: number }[]) || []).slice(0, 12).map((t) => (
                  <li key={t.keyword} className="grid grid-cols-[minmax(0,1fr)_auto] gap-3 items-center text-sm">
                    <span className="truncate text-gray-800 dark:text-gray-200">{t.keyword}</span>
                    <span className="shrink-0 tabular-nums font-medium text-violet-600 text-right">{t.count_24h}</span>
                  </li>
                ))}
                {!(overview.live_trending_24h as unknown[])?.length && (
                  <li className="text-sm text-gray-400">No trending terms yet</li>
                )}
              </ul>
            </div>
          </div>

          <div className="grid md:grid-cols-2 gap-4">
            <div className="card">
              <h3 className="font-semibold text-gray-900 dark:text-white mb-4">Conversation types</h3>
              {typePieData.length > 0 ? (
                <ResponsiveContainer width="100%" height={240}>
                  <PieChart>
                    <Pie data={typePieData} innerRadius={50} outerRadius={90} dataKey="value" paddingAngle={2}>
                      {typePieData.map((e, i) => (
                        <Cell key={i} fill={e.fill} />
                      ))}
                    </Pie>
                    <Tooltip contentStyle={tooltipStyle} />
                    <Legend iconSize={8} formatter={(v) => <span className="text-xs">{v}</span>} />
                  </PieChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-[240px] flex items-center justify-center text-sm text-gray-400">No data</div>
              )}
            </div>
            <div className="card">
              <h3 className="font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
                <Globe className="w-4 h-4" />
                Channel split
              </h3>
              {channelPieData.length > 0 ? (
                <ResponsiveContainer width="100%" height={240}>
                  <BarChart data={channelPieData} layout="vertical">
                    <CartesianGrid strokeDasharray="3 3" stroke={isDark ? '#374151' : '#f0f0f0'} />
                    <XAxis type="number" tick={{ fontSize: 11 }} />
                    <YAxis type="category" dataKey="name" width={80} tick={{ fontSize: 11 }} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="value" radius={4}>
                      {channelPieData.map((e, i) => (
                        <Cell key={i} fill={e.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              ) : (
                <div className="h-[240px] flex items-center justify-center text-sm text-gray-400">No data</div>
              )}
            </div>
          </div>

          <div className="card">
            <div className="flex items-center justify-between mb-4">
              <h3 className="font-semibold text-gray-900 dark:text-white">Top keywords</h3>
              <span className="text-xs text-gray-400">{dashboard?.keywords.total || 0} terms</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-left text-gray-500 border-b border-gray-200 dark:border-gray-700">
                    <th className="pb-2 pr-4">Keyword</th>
                    <th className="pb-2 pr-4">Searches</th>
                    <th className="pb-2 pr-4">Unique people</th>
                    <th className="pb-2 pr-4">Shop %</th>
                    <th className="pb-2 pr-4">Zero</th>
                    <th className="pb-2">Score</th>
                  </tr>
                </thead>
                <tbody>
                  {(dashboard?.keywords.keywords || []).map((row) => {
                    const kw = row as Record<string, unknown>;
                    const count = Number(kw.count) || 0;
                    const shop = Number(kw.shop_count) || 0;
                    return (
                      <tr
                        key={String(kw.keyword)}
                        className={cn(
                          'border-b border-gray-100 dark:border-gray-800 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-800/50',
                          selectedKeyword === kw.keyword && 'bg-primary-50 dark:bg-primary-900/20',
                        )}
                        onClick={() => setSelectedKeyword(String(kw.keyword))}
                      >
                        <td className="py-2.5 pr-4 font-medium text-gray-900 dark:text-white">{String(kw.keyword)}</td>
                        <td className="py-2.5 pr-4">{count}</td>
                        <td className="py-2.5 pr-4">
                          <button
                            type="button"
                            className="text-primary-600 dark:text-primary-400 hover:underline font-medium"
                            onClick={(e) => {
                              e.stopPropagation();
                              setSearchersKeyword(String(kw.keyword));
                            }}
                          >
                            {Number(kw.unique_searchers) || 0}
                          </button>
                        </td>
                        <td className="py-2.5 pr-4">{count ? Math.round((100 * shop) / count) : 0}%</td>
                        <td className="py-2.5 pr-4">{Number(kw.zero_results) || 0}</td>
                        <td className="py-2.5">{Math.round(Number(kw.score) || 0)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {selectedKeyword && (
              <div className="mt-4 p-4 rounded-lg bg-gray-50 dark:bg-gray-800/50">
                <p className="text-sm font-medium mb-3">
                  Products shown for &ldquo;{selectedKeyword}&rdquo;
                </p>
                {termProducts.length > 0 ? (
                  <ul className="text-sm space-y-2">
                    {termProducts.map((p) => (
                      <li key={p.product_id} className="flex flex-wrap items-start justify-between gap-2 border-b border-gray-100 dark:border-gray-800 pb-2 last:border-0">
                        <div className="min-w-0 flex-1">
                          <p className="font-medium text-gray-900 dark:text-white">
                            {p.title || p.product_id}
                          </p>
                          {p.product_url ? (
                            <a
                              href={p.product_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 text-xs text-primary-600 dark:text-primary-400 hover:underline mt-0.5 break-all"
                            >
                              <ExternalLink className="w-3 h-3 shrink-0" />
                              {p.product_url}
                            </a>
                          ) : (
                            <p className="text-xs text-gray-400 mt-0.5">
                              No store link — add <span className="font-mono">store_url</span> or catalog checkout URL on this product.
                            </p>
                          )}
                        </div>
                        <span className="text-gray-500 shrink-0 text-xs">{p.count}× shown</span>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-gray-400">No product linkage recorded</p>
                )}
              </div>
            )}
            {(dashboard?.keywords.total_pages || 0) > 1 && (
              <AdminPagination
                page={kwPage}
                totalPages={dashboard?.keywords.total_pages || 1}
                total={dashboard?.keywords.total || 0}
                pageSize={25}
                onPageChange={setKwPage}
              />
            )}
          </div>

          <div className="card space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                  <AlertCircle className="w-4 h-4 text-amber-500" />
                  Zero-result diagnostics
                </h3>
                <p className="text-xs text-gray-500 mt-1">
                  Failed searches checked against your catalog — why nothing was shown and what to fix.
                </p>
              </div>
              {insightsLoading && <Loader2 className="w-4 h-4 animate-spin text-gray-400" />}
            </div>

            {zeroAudit && zeroAudit.catalog_connected === false && (
              <p className="text-sm text-amber-600 dark:text-amber-400">
                Catalog is not connected to this chat project — connect a product catalog to run diagnostics.
              </p>
            )}

            {(zeroAudit?.chart as { label: string; count: number; reason: string }[])?.length > 0 && (
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={(zeroAudit?.chart as { label: string; count: number; reason: string }[]) || []}
                    layout="vertical"
                    margin={{ left: 8, right: 16 }}
                  >
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis type="number" tick={{ fontSize: 11 }} />
                    <YAxis type="category" dataKey="label" width={180} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="count" name="Failed searches" radius={[0, 4, 4, 0]}>
                      {((zeroAudit?.chart as { reason: string }[]) || []).map((entry, i) => (
                        <Cell key={i} fill={REASON_CHART_COLORS[entry.reason] || '#94a3b8'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}

            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-sm">
                <thead>
                  <tr className="text-left text-xs uppercase text-gray-400 border-b border-gray-200 dark:border-gray-700">
                    <th className="py-2 pr-3">Failed search</th>
                    <th className="py-2 pr-3">Times</th>
                    <th className="py-2 pr-3">Catalog matches</th>
                    <th className="py-2 pr-3">Reason</th>
                    <th className="py-2">Sample products / queries</th>
                  </tr>
                </thead>
                <tbody>
                  {((zeroAudit?.items as Record<string, unknown>[]) || []).map((row) => (
                    <tr key={String(row.keyword)} className="border-b border-gray-100 dark:border-gray-800">
                      <td className="py-2.5 pr-3 font-medium">{String(row.keyword)}</td>
                      <td className="py-2.5 pr-3 tabular-nums">{Number(row.zero_count) || 0}</td>
                      <td className="py-2.5 pr-3 tabular-nums">{Number(row.catalog_match_count) || 0}</td>
                      <td className="py-2.5 pr-3 text-xs text-gray-600 dark:text-gray-300 max-w-[200px]">
                        {String(row.reason_label)}
                      </td>
                      <td className="py-2.5 text-xs text-gray-500 max-w-[280px]">
                        {((row.catalog_sample_products as string[]) || []).length > 0 ? (
                          <span className="line-clamp-2" title={((row.catalog_sample_products as string[]) || []).join(' · ')}>
                            {((row.catalog_sample_products as string[]) || []).slice(0, 2).join(' · ')}
                          </span>
                        ) : (
                          ((row.sample_queries as string[]) || [])[0] || '—'
                        )}
                      </td>
                    </tr>
                  ))}
                  {!((zeroAudit?.items as unknown[]) || []).length && (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-gray-400">
                        No zero-result searches in this period
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            {Number(zeroAudit?.total_items || 0) > ZERO_AUDIT_PAGE_SIZE && (
              <AdminPagination
                page={Number(zeroAudit?.page) || zeroAuditPage}
                totalPages={Math.max(
                  1,
                  Math.ceil(Number(zeroAudit?.total_items || 0) / ZERO_AUDIT_PAGE_SIZE),
                )}
                total={Number(zeroAudit?.total_items || 0)}
                pageSize={ZERO_AUDIT_PAGE_SIZE}
                onPageChange={setZeroAuditPage}
                loading={insightsLoading}
              />
            )}
            {projectId && (
              <Link
                to="/chat/catalogs"
                className="inline-flex items-center gap-1 text-xs text-primary-600 hover:underline"
              >
                Fix in Catalog Dictionary <ExternalLink className="w-3 h-3" />
              </Link>
            )}
          </div>

          <div className="card space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                  <Search className="w-4 h-4 text-violet-500" />
                  Search relevance
                </h3>
                <p className="text-xs text-gray-500 mt-1">
                  How well shown products match what the customer asked (target ≥70%).
                </p>
              </div>
              <div className="flex flex-col items-end gap-2">
                <div className="text-right">
                  {relevanceHasData ? (
                    <>
                      <p className="text-2xl font-bold text-gray-900 dark:text-white tabular-nums">
                        {Number(relevance?.overall_avg_relevance_pct) || 0}%
                      </p>
                      <p className="text-xs text-gray-400">Overall avg relevance</p>
                    </>
                  ) : (
                    <>
                      <p className="text-lg font-medium text-gray-400">No shop data yet</p>
                      <p className="text-xs text-gray-400">Score appears after product searches</p>
                    </>
                  )}
                </div>
                <button
                  type="button"
                  onClick={handleRelevanceBackfill}
                  disabled={relevanceBackfilling || insightsLoading}
                  className="inline-flex items-center gap-1.5 text-xs text-violet-600 hover:text-violet-700 disabled:opacity-50"
                >
                  {relevanceBackfilling ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <RefreshCw className="w-3.5 h-3.5" />
                  )}
                  Refresh scores
                </button>
              </div>
            </div>

            {relevanceHasData ? (
              <>
            <div className="grid sm:grid-cols-3 gap-3 text-sm">
              <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3">
                <span className="text-xs text-gray-400">Good matches (≥70%)</span>
                <p className="font-semibold tabular-nums">{Number(relevance?.good_match_rate_pct) || 0}%</p>
              </div>
              <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3">
                <span className="text-xs text-gray-400">Shop searches scored</span>
                <p className="font-semibold tabular-nums">{Number(relevance?.shop_searches_with_products) || 0}</p>
              </div>
              <div className="rounded-lg border border-gray-200 dark:border-gray-700 p-3">
                <span className="text-xs text-gray-400">Target</span>
                <p className="font-semibold tabular-nums">{Number(relevance?.target_relevance_pct) || 70}%</p>
              </div>
            </div>

            {((relevance?.daily_series as { date: string; avg_relevance_pct: number }[]) || []).length > 0 && (
              <div className="h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={(relevance?.daily_series as Record<string, unknown>[]) || []}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="date" tick={{ fontSize: 10 }} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Area
                      type="monotone"
                      dataKey="avg_relevance_pct"
                      name="Avg relevance %"
                      stroke="#8b5cf6"
                      fill="#8b5cf6"
                      fillOpacity={0.2}
                    />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}

            {((relevance?.chart_keywords as { keyword: string; avg_relevance_pct: number }[]) || []).length > 0 && (
              <div className="h-48">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={(relevance?.chart_keywords as Record<string, unknown>[]) || []}>
                    <CartesianGrid strokeDasharray="3 3" opacity={0.2} />
                    <XAxis dataKey="keyword" tick={{ fontSize: 9 }} interval={0} angle={-25} textAnchor="end" height={60} />
                    <YAxis domain={[0, 100]} tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Bar dataKey="avg_relevance_pct" name="Avg relevance %" fill="#8b5cf6" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}

            <div className="overflow-x-auto">
              <table className="w-full min-w-[520px] text-sm">
                <thead>
                  <tr className="text-left text-xs uppercase text-gray-400 border-b border-gray-200 dark:border-gray-700">
                    <th className="py-2 pr-3">Keyword / query</th>
                    <th className="py-2 pr-3">Searches</th>
                    <th className="py-2 pr-3">Avg relevance</th>
                    <th className="py-2">Low matches</th>
                  </tr>
                </thead>
                <tbody>
                  {((relevance?.keywords as Record<string, unknown>[]) || []).slice(0, 15).map((row) => (
                    <tr key={String(row.keyword)} className="border-b border-gray-100 dark:border-gray-800">
                      <td className="py-2.5 pr-3">{String(row.keyword)}</td>
                      <td className="py-2.5 pr-3 tabular-nums">{Number(row.searches) || 0}</td>
                      <td className="py-2.5 pr-3">
                        <span
                          className={cn(
                            'tabular-nums font-medium',
                            Number(row.avg_relevance_pct) >= 70
                              ? 'text-green-600 dark:text-green-400'
                              : Number(row.avg_relevance_pct) >= 50
                                ? 'text-amber-600'
                                : 'text-red-600',
                          )}
                        >
                          {Number(row.avg_relevance_pct) || 0}%
                        </span>
                      </td>
                      <td className="py-2.5 tabular-nums text-gray-500">{Number(row.low_relevance_count) || 0}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
              </>
            ) : (
              <p className="text-sm text-gray-400 py-4 text-center">
                No shop searches with products in this period. Use &quot;Refresh scores&quot; after importing chat
                history, or wait for new customer searches.
              </p>
            )}
          </div>

          <div className="card">
            <h3 className="font-semibold text-gray-900 dark:text-white mb-1">Recommended actions</h3>
              <p className="text-xs text-gray-500 mb-3">
                Suggestions from zero-result terms (add SKUs) and high WhatsApp handoff rates (review FAQ).
              </p>
              <ul className="space-y-3 text-sm">
                {(dashboard?.recommended_actions || []).slice(0, 5).map((a, i) => (
                  <li key={i}>
                    <p className="font-medium text-gray-900 dark:text-white">{a.title}</p>
                    <p className="text-gray-500 text-xs mt-0.5">{a.detail}</p>
                  </li>
                ))}
                {!dashboard?.recommended_actions?.length && <li className="text-gray-400">No actions yet</li>}
            </ul>
          </div>

          {ml && (
            <div className="card border-violet-200 dark:border-violet-900/50">
              <div className="flex flex-wrap items-start justify-between gap-4 mb-4">
                <div>
                  <h3 className="font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                    <Sparkles className="w-5 h-5 text-violet-500" />
                    LightGBM intent model
                  </h3>
                  <p className="text-xs text-gray-500 mt-1">
                    Training uses all historical data — independent of the dashboard time filter above.
                  </p>
                </div>
                {engineBadge(String(ml.engine || overview.engine), String(ml.engine_label || overview.engine_label))}
              </div>

              <div className="mb-4">
                <div className="flex justify-between text-xs text-gray-500 mb-1">
                  <span>Unique WhatsApp numbers for ML gate</span>
                  <span>
                    {Number(ml.unique_numbers) || 0} / {Number(ml.threshold) || 500}
                  </span>
                </div>
                <div className="h-2 rounded-full bg-gray-200 dark:bg-gray-700 overflow-hidden">
                  <div
                    className="h-full bg-violet-500 transition-all"
                    style={{ width: `${Math.min(100, Number(ml.progress_pct) || 0)}%` }}
                  />
                </div>
                {(Number(ml.unique_numbers_chats) || 0) > (Number(ml.unique_numbers_analytics) || 0) && (
                  <p className="text-xs text-gray-500 mt-2">
                    {Number(ml.unique_numbers_chats)} in Chat Records; {Number(ml.unique_numbers_analytics)} synced to
                    analytics. History import runs automatically — refresh if this stays at 0.
                  </p>
                )}
              </div>

              <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3 text-sm mb-4">
                <div>
                  <p className="text-gray-500 text-xs">Status</p>
                  <p className="font-medium capitalize">{String(ml.train_status || 'idle')}</p>
                </div>
                <div>
                  <p className="text-gray-500 text-xs">Active version</p>
                  <p className="font-medium">{ml.active_model_version ? `v${ml.active_model_version}` : 'Not trained yet'}</p>
                </div>
                <div>
                  <p className="text-gray-500 text-xs">Last train</p>
                  <p className="font-medium text-xs">
                    {ml.last_train_finished_at
                      ? new Date(String(ml.last_train_finished_at)).toLocaleString()
                      : 'Never'}
                  </p>
                </div>
                <div>
                  <p className="text-gray-500 text-xs">Estimate</p>
                  <p className="font-medium">{String(ml.train_duration_estimate || '5–15 min')}</p>
                </div>
              </div>

              {Boolean(ml.last_train_message) && (
                <p className="text-xs text-gray-500 mb-4">{String(ml.last_train_message)}</p>
              )}

              <div className="flex flex-wrap gap-2 items-end">
                <button
                  type="button"
                  className="btn-primary"
                  disabled={!ml.can_train_now || training}
                  onClick={handleTrainNow}
                >
                  {training ? 'Queueing…' : 'Train now'}
                </button>
                {Number(ml.cooldown_remaining_minutes) > 0 && (
                  <span className="text-xs text-amber-600">
                    Cooldown: {Number(ml.cooldown_remaining_minutes)} min
                  </span>
                )}
              </div>

              <div className="mt-4 pt-4 border-t border-gray-200 dark:border-gray-700 grid sm:grid-cols-3 gap-3">
                <label className="text-sm">
                  Schedule
                  <select
                    className="input mt-1 w-full"
                    value={trainSchedule.schedule}
                    onChange={(e) => setTrainSchedule((s) => ({ ...s, schedule: e.target.value }))}
                  >
                    <option value="off">Off</option>
                    <option value="daily">Daily</option>
                    <option value="weekly">Weekly</option>
                  </select>
                </label>
                <label className="text-sm">
                  Time (local)
                  <input
                    type="time"
                    className="input mt-1 w-full"
                    value={trainSchedule.train_time}
                    onChange={(e) => setTrainSchedule((s) => ({ ...s, train_time: e.target.value }))}
                  />
                </label>
                <label className="text-sm">
                  Timezone
                  <select
                    className="input mt-1 w-full"
                    value={trainSchedule.timezone}
                    onChange={(e) => setTrainSchedule((s) => ({ ...s, timezone: e.target.value }))}
                  >
                    {TIMEZONES.map((tz) => (
                      <option key={tz} value={tz}>
                        {tz}
                      </option>
                    ))}
                  </select>
                </label>
                <button type="button" className="btn-secondary sm:col-span-3 w-fit" onClick={handleScheduleSave}>
                  Save train schedule
                </button>
              </div>
            </div>
          )}
        </>
      ) : null}

      {searchersKeyword && projectId && (
        <KeywordSearchersModal
          projectId={projectId}
          keyword={searchersKeyword}
          rangeParams={searchersRangeParams}
          onClose={() => setSearchersKeyword(null)}
        />
      )}
    </div>
  );
}
