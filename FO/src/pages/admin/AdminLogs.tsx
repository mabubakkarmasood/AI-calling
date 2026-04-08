import { useEffect, useState } from 'react';
import { Activity, ScrollText, ChevronDown, ChevronUp, Filter } from 'lucide-react';
import { adminApi } from '../../services/api';
import DataTable, { type Column } from '../../components/admin/DataTable';
import StatusBadge from '../../components/admin/StatusBadge';
import toast from 'react-hot-toast';

interface AuditEntry {
  id: string;
  admin_email: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  details: unknown;
  ip_address: string | null;
  created_at: string | null;
}

interface PlatformEvent {
  id: string;
  kind: 'call' | 'integration' | 'document';
  status: string;
  tenant_id: string;
  tenant_name: string;
  title: string;
  message: string;
  detail: Record<string, unknown>;
  created_at: string | null;
}

const KIND_LABEL: Record<string, string> = {
  '': 'All types',
  call: 'Calls',
  integration: 'Integrations',
  document: 'Documents',
};

const DAY_OPTIONS = [1, 7, 14, 30, 60, 90];

export default function AdminLogs() {
  const [activeTab, setActiveTab] = useState<'platform' | 'audit'>('platform');
  const [auditLogs, setAuditLogs] = useState<AuditEntry[]>([]);
  const [auditTotal, setAuditTotal] = useState(0);
  const [auditPage, setAuditPage] = useState(1);
  const [platformEvents, setPlatformEvents] = useState<PlatformEvent[]>([]);
  const [platformTotal, setPlatformTotal] = useState(0);
  const [platformPage, setPlatformPage] = useState(1);
  const [platformDays, setPlatformDays] = useState(7);
  const [platformKind, setPlatformKind] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [loadingAudit, setLoadingAudit] = useState(false);
  const [loadingPlatform, setLoadingPlatform] = useState(true);

  const fetchAudit = (p = auditPage) => {
    setLoadingAudit(true);
    adminApi.getAuditLogs({ page: p, page_size: 50 })
      .then(({ data }) => { setAuditLogs(data.logs); setAuditTotal(data.total); })
      .catch(() => toast.error('Failed to load audit logs'))
      .finally(() => setLoadingAudit(false));
  };

  useEffect(() => {
    if (activeTab === 'audit') fetchAudit(1);
  }, [activeTab]);

  useEffect(() => {
    if (activeTab !== 'platform') return;
    setLoadingPlatform(true);
    adminApi
      .getPlatformActivity({
        days: platformDays,
        page: platformPage,
        page_size: 50,
        kind: platformKind || undefined,
      })
      .then(({ data }) => {
        setPlatformEvents(data.events || []);
        setPlatformTotal(data.total ?? 0);
      })
      .catch(() => toast.error('Failed to load platform activity'))
      .finally(() => setLoadingPlatform(false));
  }, [activeTab, platformDays, platformKind, platformPage]);

  const auditColumns: Column<AuditEntry>[] = [
    { key: 'created_at', header: 'Time', render: (r) => r.created_at ? new Date(r.created_at).toLocaleString() : '-' },
    { key: 'admin_email', header: 'Admin', render: (r) => <span className="font-mono text-xs">{r.admin_email || '-'}</span> },
    { key: 'action', header: 'Action', render: (r) => <StatusBadge status={r.action} /> },
    { key: 'target_type', header: 'Target', render: (r) => <span className="text-xs">{r.target_type || '-'} {r.target_id ? `(${r.target_id.slice(0, 8)}…)` : ''}</span> },
    {
      key: 'details',
      header: 'Details',
      render: (r) =>
        r.details ? (
          <span className="text-xs text-gray-400 truncate max-w-xs block" title={JSON.stringify(r.details)}>
            {JSON.stringify(r.details).slice(0, 80)}
            {JSON.stringify(r.details).length > 80 ? '…' : ''}
          </span>
        ) : (
          '-'
        ),
    },
    { key: 'ip_address', header: 'IP', render: (r) => <span className="font-mono text-xs">{r.ip_address || '-'}</span> },
  ];

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Activity className="w-6 h-6 text-amber-500" /> Platform activity
        </h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 max-w-3xl">
          See what clients are doing on the platform (calls, integrations, documents) and review the admin audit trail.
          For failed calls, documents, and syncs, use the <strong className="font-medium text-gray-700 dark:text-gray-300">Errors</strong> item under Log in the sidebar.
        </p>
      </div>

      <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-1 w-fit">
        {(['platform', 'audit'] as const).map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setActiveTab(tab)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors flex items-center gap-2 ${
              activeTab === tab
                ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm'
                : 'text-gray-500'
            }`}
          >
            {tab === 'platform' ? <Activity className="w-4 h-4" /> : <ScrollText className="w-4 h-4" />}
            {tab === 'platform' ? 'Client activity' : 'Admin audit'}
          </button>
        ))}
      </div>

      {activeTab === 'platform' && (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-xs text-gray-400 font-medium uppercase tracking-wider">Period</span>
            <div className="flex flex-wrap gap-1">
                {DAY_OPTIONS.map((d) => (
                <button
                  key={d}
                  type="button"
                  onClick={() => {
                    setPlatformDays(d);
                    setPlatformPage(1);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-xs font-medium ${
                    platformDays === d
                      ? 'bg-amber-500 text-white'
                      : 'bg-gray-100 dark:bg-gray-800 text-gray-600 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-700'
                  }`}
                >
                  {d}d
                </button>
              ))}
            </div>
            <div className="flex items-center gap-2 ml-auto">
              <Filter className="w-3.5 h-3.5 text-gray-400" />
              <select
                value={platformKind}
                onChange={(e) => {
                  setPlatformKind(e.target.value);
                  setPlatformPage(1);
                }}
                className="text-sm rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 px-2 py-1"
              >
                {Object.entries(KIND_LABEL).map(([k, label]) => (
                  <option key={k || 'all'} value={k}>
                    {label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm overflow-hidden">
            {loadingPlatform && platformEvents.length === 0 ? (
              <div className="flex justify-center py-16">
                <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
              </div>
            ) : platformEvents.length === 0 ? (
              <p className="text-center py-16 text-gray-400 text-sm">No activity in this period.</p>
            ) : (
              <ul className="divide-y divide-gray-100 dark:divide-gray-700/80">
                {platformEvents.map((ev) => {
                  const open = expandedId === ev.id;
                  const kindColor =
                    ev.kind === 'call'
                      ? 'bg-blue-50 dark:bg-blue-900/20 text-blue-700 dark:text-blue-300'
                      : ev.kind === 'integration'
                        ? 'bg-violet-50 dark:bg-violet-900/20 text-violet-700 dark:text-violet-300'
                        : 'bg-emerald-50 dark:bg-emerald-900/20 text-emerald-700 dark:text-emerald-300';
                  const statusBad =
                    ev.status === 'failed' || ev.status === 'no_answer' || ev.status === 'busy';
                  return (
                    <li key={`${ev.kind}-${ev.id}`} className="px-4 py-3 hover:bg-gray-50/80 dark:hover:bg-gray-800/50">
                      <button
                        type="button"
                        onClick={() => setExpandedId(open ? null : ev.id)}
                        className="w-full text-left flex items-start gap-3"
                      >
                        <span className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-md shrink-0 ${kindColor}`}>
                          {ev.kind}
                        </span>
                        <div className="flex-1 min-w-0">
                          <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5">
                            <span className="font-medium text-gray-900 dark:text-white text-sm">{ev.title}</span>
                            <StatusBadge status={ev.status} />
                            {statusBad && <span className="text-[10px] text-red-500">Issue</span>}
                          </div>
                          <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5 truncate">{ev.message}</p>
                          <p className="text-[11px] text-gray-400 mt-1">
                            {ev.tenant_name}
                            <span className="mx-1">·</span>
                            {ev.created_at ? new Date(ev.created_at).toLocaleString() : '—'}
                          </p>
                        </div>
                        {open ? <ChevronUp className="w-4 h-4 text-gray-400 shrink-0" /> : <ChevronDown className="w-4 h-4 text-gray-400 shrink-0" />}
                      </button>
                      {open && (
                        <pre className="mt-2 ml-0 sm:ml-24 text-[10px] bg-gray-50 dark:bg-gray-900/50 p-3 rounded-lg overflow-x-auto text-gray-600 dark:text-gray-400 border border-gray-100 dark:border-gray-700">
                          {JSON.stringify(ev.detail, null, 2)}
                        </pre>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
            {platformTotal > 0 && Math.ceil(platformTotal / 50) > 1 && (
              <div className="px-4 py-3 border-t border-gray-100 dark:border-gray-700 flex justify-between items-center text-sm">
                <span className="text-gray-400">
                  Page {platformPage} of {Math.ceil(platformTotal / 50)} · {platformTotal} events
                </span>
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={platformPage <= 1}
                    onClick={() => setPlatformPage((p) => Math.max(1, p - 1))}
                    className="btn-secondary text-xs py-1 px-3 disabled:opacity-40"
                  >
                    Previous
                  </button>
                  <button
                    type="button"
                    disabled={platformPage >= Math.ceil(platformTotal / 50)}
                    onClick={() => setPlatformPage((p) => p + 1)}
                    className="btn-secondary text-xs py-1 px-3 disabled:opacity-40"
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === 'audit' && (
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm">
          <DataTable
            columns={auditColumns}
            data={auditLogs}
            loading={loadingAudit}
            page={auditPage}
            totalPages={Math.ceil(auditTotal / 50)}
            onPageChange={(p) => {
              setAuditPage(p);
              fetchAudit(p);
            }}
            emptyMessage="No admin audit entries yet"
          />
        </div>
      )}
    </div>
  );
}
