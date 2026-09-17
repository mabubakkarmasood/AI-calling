import { useCallback, useEffect, useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import {
  ArrowLeft,
  FileText,
  History,
  Loader2,
  MessageCircle,
  Phone,
  Table2,
  BarChart3,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import { cn } from '../../lib/utils';
import AdminDateRangePicker, { defaultDateRange } from '../../components/admin/AdminDateRangePicker';
import {
  DailyUsageChart,
  UsageSummaryChart,
  UsageSummaryTable,
  type DailyUsageRow,
  type UsageSummaryRow,
} from '../../components/admin/AdminChatUsageViews';
import type { AdminProjectCard } from '../../components/admin/AdminChatProjectCard';
import AdminChatRecordsPanel from '../../components/admin/AdminChatRecordsPanel';

type TabKey = 'support' | 'records' | 'knowledge-base' | 'whatsapp';

interface ProjectDetail {
  from_date: string;
  to_date: string;
  project: AdminProjectCard;
  summary_table: UsageSummaryRow[];
  daily: DailyUsageRow[];
  support: {
    company_name: string;
    company_description: string | null;
    agent_name: string;
    company_domain: string | null;
    agent_system_prompt: string | null;
    embed_enabled: boolean;
    embed_color: string | null;
    embed_template: string | null;
    embed_avatar: string | null;
    use_products_enabled: boolean;
    product_project_id: string | null;
  };
  records: {
    conversations_total: number;
    conversations_in_range: number;
    whatsapp_conversations: number;
    website_conversations: number;
    pending_handoffs: number;
    staff_unread_count: number;
  };
  knowledge_base: {
    document_count: number;
    knowledge_base_type: string;
  };
  whatsapp: {
    whatsapp_enabled: boolean;
    whatsapp_configured: boolean;
    phone_number_id: string | null;
    blocked_numbers_count: number;
  };
  embed_color?: string;
}

const TABS: { key: TabKey; label: string; icon: typeof MessageCircle }[] = [
  { key: 'support', label: 'Support', icon: MessageCircle },
  { key: 'records', label: 'Chat Records', icon: History },
  { key: 'knowledge-base', label: 'Knowledge Base', icon: FileText },
  { key: 'whatsapp', label: 'WhatsApp', icon: Phone },
];

function InfoRow({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex flex-col sm:flex-row sm:justify-between gap-1 py-2 border-b border-gray-100 dark:border-gray-800 last:border-0">
      <span className="text-xs uppercase text-gray-400">{label}</span>
      <span className="text-sm text-gray-900 dark:text-white text-right max-w-xl break-words">{value}</span>
    </div>
  );
}

export default function AdminChatPanelProjectDetail() {
  const { tenantId, projectId } = useParams<{ tenantId: string; projectId: string }>();
  const [searchParams, setSearchParams] = useSearchParams();
  const defaults = defaultDateRange();
  const [from, setFrom] = useState(searchParams.get('from') || defaults.from);
  const [to, setTo] = useState(searchParams.get('to') || defaults.to);
  const [data, setData] = useState<ProjectDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [tab, setTab] = useState<TabKey>('support');
  const [viewMode, setViewMode] = useState<'table' | 'graph'>('table');

  const load = useCallback(async () => {
    if (!tenantId || !projectId || !from || !to) return;
    setLoading(true);
    try {
      const { data: res } = await adminApi.getChatPanelProjectDetail(tenantId, projectId, from, to);
      setData(res);
      setSearchParams({ from, to }, { replace: true });
    } catch {
      toast.error('Failed to load project');
    } finally {
      setLoading(false);
    }
  }, [tenantId, projectId, from, to, setSearchParams]);

  useEffect(() => {
    void load();
  }, [tenantId, projectId]);

  if (loading) {
    return (
      <div className="flex justify-center py-16">
        <Loader2 className="w-8 h-8 animate-spin text-amber-500" />
      </div>
    );
  }

  if (!data) {
    return <p className="text-gray-500">Project not found.</p>;
  }

  const p = data.project;

  return (
    <div className="space-y-6">
      <div className="flex flex-col lg:flex-row lg:items-start lg:justify-between gap-4">
        <div>
          <Link
            to={`/admin/panel/chat/clients/${tenantId}?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`}
            className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-700 mb-2"
          >
            <ArrowLeft className="w-4 h-4" /> Back to client
          </Link>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{p.company_name}</h1>
          <p className="text-sm text-gray-500">Agent: {p.agent_name}</p>
        </div>
        <AdminDateRangePicker
          from={from}
          to={to}
          onFromChange={setFrom}
          onToChange={setTo}
          onLoad={load}
          loading={loading}
        />
      </div>

      <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80 p-5 space-y-4">
        <div className="flex items-center justify-between flex-wrap gap-2">
          <h3 className="font-semibold">Project usage ({from} → {to})</h3>
          <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-lg p-0.5">
            <button
              type="button"
              onClick={() => setViewMode('table')}
              className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium ${
                viewMode === 'table' ? 'bg-white dark:bg-gray-700 shadow-sm' : 'text-gray-500'
              }`}
            >
              <Table2 className="w-3.5 h-3.5" /> Table
            </button>
            <button
              type="button"
              onClick={() => setViewMode('graph')}
              className={`inline-flex items-center gap-1 px-3 py-1.5 rounded-md text-xs font-medium ${
                viewMode === 'graph' ? 'bg-white dark:bg-gray-700 shadow-sm' : 'text-gray-500'
              }`}
            >
              <BarChart3 className="w-3.5 h-3.5" /> Graph
            </button>
          </div>
        </div>
        {viewMode === 'table' ? (
          <UsageSummaryTable rows={data.summary_table} />
        ) : (
          <UsageSummaryChart rows={data.summary_table} />
        )}
        <DailyUsageChart daily={data.daily} />
      </div>

      <nav className="flex flex-wrap gap-2 border-b border-gray-200 dark:border-gray-700 pb-1">
        {TABS.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={cn(
              'inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium rounded-t-lg border-b-2 -mb-px transition-colors',
              tab === t.key
                ? 'border-amber-500 text-amber-700 dark:text-amber-300 bg-amber-50/50 dark:bg-amber-900/20'
                : 'border-transparent text-gray-500 hover:text-gray-800',
            )}
          >
            <t.icon className="w-4 h-4" />
            {t.label}
          </button>
        ))}
      </nav>

      <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80 p-5">
        {tab === 'support' && (
          <div className="space-y-1">
            <InfoRow label="Company" value={data.support.company_name} />
            <InfoRow label="Domain" value={data.support.company_domain || '—'} />
            <InfoRow label="Agent" value={data.support.agent_name} />
            <InfoRow label="Description" value={data.support.company_description || '—'} />
            <InfoRow label="Embed enabled" value={data.support.embed_enabled ? 'Yes' : 'No'} />
            <InfoRow label="Embed color" value={data.support.embed_color || '—'} />
            <InfoRow label="Template" value={data.support.embed_template || '—'} />
            <InfoRow label="Products enabled" value={data.support.use_products_enabled ? 'Yes' : 'No'} />
            <InfoRow
              label="System prompt"
              value={
                data.support.agent_system_prompt ? (
                  <span className="text-xs whitespace-pre-wrap block text-left max-h-40 overflow-y-auto">
                    {data.support.agent_system_prompt}
                  </span>
                ) : (
                  '—'
                )
              }
            />
          </div>
        )}

        {tab === 'records' && tenantId && projectId && (
          <AdminChatRecordsPanel
            tenantId={tenantId}
            projectId={projectId}
            embedColor={data.embed_color || data.support.embed_color || undefined}
          />
        )}

        {tab === 'knowledge-base' && (
          <div className="space-y-1">
            <InfoRow label="KB type" value={data.knowledge_base.knowledge_base_type} />
            <InfoRow label="Documents" value={data.knowledge_base.document_count} />
          </div>
        )}

        {tab === 'whatsapp' && (
          <div className="space-y-1">
            <InfoRow label="WhatsApp enabled" value={data.whatsapp.whatsapp_enabled ? 'Yes' : 'No'} />
            <InfoRow label="Configured" value={data.whatsapp.whatsapp_configured ? 'Yes' : 'No'} />
            <InfoRow label="Phone number ID" value={data.whatsapp.phone_number_id || '—'} />
            <InfoRow label="Blocked numbers" value={data.whatsapp.blocked_numbers_count} />
          </div>
        )}

      </div>
    </div>
  );
}
