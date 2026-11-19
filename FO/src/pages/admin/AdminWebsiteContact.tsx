import { useEffect, useState } from 'react';
import {
  Globe,
  Mail,
  Search,
  X,
  ChevronDown,
  ChevronUp,
  Loader2,
  Archive,
  Inbox,
  RefreshCw,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';

export type WebsiteContactSubmission = {
  id: string;
  name: string;
  email: string;
  company: string | null;
  topic: string;
  message: string;
  status: string;
  source_path: string | null;
  ip_address: string | null;
  created_at: string | null;
  read_at: string | null;
};

const TOPIC_LABELS: Record<string, string> = {
  sales: 'Sales & demo',
  support: 'Support',
  partnership: 'Partnership',
  other: 'Other',
};

function formatWhen(iso: string | null) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function ReadStatusTag({ status }: { status: string }) {
  if (status === 'archived') {
    return (
      <span className="text-[10px] uppercase font-bold px-1.5 py-0.5 rounded bg-gray-200 text-gray-700 dark:bg-gray-700 dark:text-gray-300">
        Archived
      </span>
    );
  }
  if (status === 'new') {
    return (
      <span className="text-[10px] uppercase font-bold px-1.5 py-0.5 rounded bg-amber-100 text-amber-800 dark:bg-amber-900/50 dark:text-amber-200">
        Unread
      </span>
    );
  }
  return (
    <span className="text-[10px] uppercase font-bold px-1.5 py-0.5 rounded bg-emerald-50 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-200">
      Read
    </span>
  );
}

export default function AdminWebsiteContact() {
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [submissions, setSubmissions] = useState<WebsiteContactSubmission[]>([]);
  const [total, setTotal] = useState(0);
  const [unread, setUnread] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState('');
  const [search, setSearch] = useState('');
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const pageSize = 50;

  const load = (opts?: { background?: boolean; notify?: boolean }) => {
    if (opts?.background) {
      setRefreshing(true);
    } else {
      setLoading(true);
    }
    adminApi
      .listWebsiteContactSubmissions({
        page,
        page_size: pageSize,
        status: statusFilter || undefined,
        q: search.trim() || undefined,
      })
      .then(({ data }) => {
        setSubmissions(data.submissions || []);
        setTotal(data.total ?? 0);
        setUnread(data.unread ?? 0);
        if (opts?.notify) toast.success('Refreshed');
      })
      .catch(() => toast.error('Failed to load contact messages'))
      .finally(() => {
        setLoading(false);
        setRefreshing(false);
      });
  };

  useEffect(() => {
    load();
  }, [page, statusFilter]);

  const openRow = async (id: string) => {
    const isClosing = expandedId === id;
    setExpandedId((prev) => (prev === id ? null : id));
    if (isClosing) return;

    const row = submissions.find((s) => s.id === id);
    if (row && row.status === 'new') {
      try {
        const { data } = await adminApi.getWebsiteContactSubmission(id);
        setSubmissions((list) => list.map((s) => (s.id === id ? { ...s, ...data } : s)));
        setUnread((u) => Math.max(0, u - 1));
      } catch {
        /* ignore */
      }
    }
  };

  const setStatus = async (id: string, status: string) => {
    const prior = submissions.find((s) => s.id === id)?.status;
    try {
      const { data } = await adminApi.updateWebsiteContactSubmission(id, status);
      setSubmissions((list) => list.map((s) => (s.id === id ? { ...s, ...data } : s)));
      if (prior === 'new' && status !== 'new') {
        setUnread((u) => Math.max(0, u - 1));
      } else if (prior !== 'new' && status === 'new') {
        setUnread((u) => u + 1);
      }
      if (status === 'archived') toast.success('Archived');
    } catch {
      toast.error('Update failed');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <Globe className="w-6 h-6 text-amber-500" /> Contact Us
          </h1>
          <p className="text-sm text-gray-400 mt-0.5">Messages submitted from the marketing site contact form</p>
        </div>
        <button
          type="button"
          onClick={() => load({ background: true, notify: true })}
          disabled={loading || refreshing}
          className="btn-secondary text-sm flex items-center gap-2 px-4 py-2"
        >
          <RefreshCw className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`} />
          Refresh
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800">
          <Inbox className="w-4 h-4 text-amber-600" />
          <span className="text-sm font-medium text-amber-800 dark:text-amber-200">{unread} unread</span>
        </div>
        <div className="flex gap-1">
          {[
            { id: '', label: 'All' },
            { id: 'new', label: 'Unread' },
            { id: 'read', label: 'Read' },
            { id: 'archived', label: 'Archived' },
          ].map((f) => (
            <button
              key={f.id || 'all'}
              type="button"
              onClick={() => {
                setStatusFilter(f.id);
                setPage(1);
              }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                statusFilter === f.id
                  ? 'bg-amber-500 text-white border-amber-500'
                  : 'border-gray-200 dark:border-gray-700 text-gray-500 hover:bg-gray-50 dark:hover:bg-gray-800'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex gap-2 max-w-md">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && (setPage(1), load())}
            placeholder="Search name, email, message…"
            className="w-full pl-10 pr-8 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm outline-none focus:ring-2 focus:ring-amber-500/30"
          />
          {search && (
            <button type="button" onClick={() => setSearch('')} className="absolute right-3 top-1/2 -translate-y-1/2">
              <X className="w-3 h-3 text-gray-400" />
            </button>
          )}
        </div>
        <button type="button" onClick={() => load()} className="btn-secondary text-sm px-4">
          Search
        </button>
      </div>

      {loading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="w-8 h-8 animate-spin text-amber-500" />
        </div>
      ) : submissions.length === 0 ? (
        <div className="text-center py-16 text-gray-400 border border-dashed border-gray-200 dark:border-gray-700 rounded-2xl">
          <Mail className="w-10 h-10 mx-auto mb-2 opacity-50" />
          <p>No messages yet</p>
        </div>
      ) : (
        <div className="border border-gray-200 dark:border-gray-700 rounded-2xl overflow-hidden bg-white dark:bg-gray-800/80">
          {submissions.map((row) => {
            const expanded = expandedId === row.id;
            return (
              <div
                key={row.id}
                className={`border-b border-gray-100 dark:border-gray-700 last:border-0 ${
                  row.status === 'new' ? 'bg-amber-50/40 dark:bg-amber-950/20' : ''
                }`}
              >
                <button
                  type="button"
                  onClick={() => openRow(row.id)}
                  className="w-full text-left px-4 py-3 flex items-start gap-3 hover:bg-gray-50 dark:hover:bg-gray-900/40 transition-colors"
                >
                  <div className="flex-1 min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`font-medium ${
                          row.status === 'new'
                            ? 'text-gray-900 dark:text-white'
                            : 'text-gray-700 dark:text-gray-200'
                        }`}
                      >
                        {row.name}
                      </span>
                      <ReadStatusTag status={row.status} />
                      <span className="text-xs text-gray-400">{TOPIC_LABELS[row.topic] || row.topic}</span>
                    </div>
                    <p className="text-sm text-gray-500 truncate">{row.email}</p>
                    <p className="text-xs text-gray-400 mt-0.5">{formatWhen(row.created_at)}</p>
                  </div>
                  {expanded ? (
                    <ChevronUp className="w-4 h-4 text-gray-400 flex-shrink-0 mt-1" />
                  ) : (
                    <ChevronDown className="w-4 h-4 text-gray-400 flex-shrink-0 mt-1" />
                  )}
                </button>
                {expanded && (
                  <div className="px-4 pb-4 pt-0 space-y-3 border-t border-gray-100 dark:border-gray-700/80 bg-gray-50/50 dark:bg-gray-900/20">
                    <div className="grid sm:grid-cols-2 gap-2 text-sm">
                      <p>
                        <span className="text-gray-400">Email: </span>
                        <a href={`mailto:${row.email}`} className="text-amber-700 dark:text-amber-300">
                          {row.email}
                        </a>
                      </p>
                      {row.company && (
                        <p>
                          <span className="text-gray-400">Company: </span>
                          {row.company}
                        </p>
                      )}
                      {row.source_path && (
                        <p className="text-xs text-gray-400 sm:col-span-2">From: {row.source_path}</p>
                      )}
                    </div>
                    <p className="text-sm text-gray-800 dark:text-gray-200 whitespace-pre-wrap">{row.message}</p>
                    <div className="flex flex-wrap gap-2">
                      {row.status === 'new' && (
                        <button
                          type="button"
                          onClick={() => setStatus(row.id, 'read')}
                          className="text-xs px-3 py-1.5 rounded-lg border border-emerald-200 dark:border-emerald-800 text-emerald-800 dark:text-emerald-200 hover:bg-emerald-50 dark:hover:bg-emerald-900/20"
                        >
                          Mark as read
                        </button>
                      )}
                      {row.status === 'read' && (
                        <button
                          type="button"
                          onClick={() => setStatus(row.id, 'new')}
                          className="text-xs px-3 py-1.5 rounded-lg border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-200 hover:bg-amber-50 dark:hover:bg-amber-900/20"
                        >
                          Mark as unread
                        </button>
                      )}
                      {row.status !== 'archived' && (
                        <button
                          type="button"
                          onClick={() => setStatus(row.id, 'archived')}
                          className="inline-flex items-center gap-1 text-xs px-3 py-1.5 rounded-lg border border-gray-200 dark:border-gray-600 hover:bg-gray-100 dark:hover:bg-gray-800"
                        >
                          <Archive className="w-3 h-3" /> Archive
                        </button>
                      )}
                      {row.status === 'archived' && (
                        <button
                          type="button"
                          onClick={() => setStatus(row.id, 'read')}
                          className="text-xs px-3 py-1.5 rounded-lg border border-gray-200 dark:border-gray-600"
                        >
                          Restore to read
                        </button>
                      )}
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {total > pageSize && (
        <div className="flex justify-center gap-2">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => p - 1)}
            className="btn-secondary text-sm disabled:opacity-40"
          >
            Previous
          </button>
          <span className="text-sm text-gray-500 self-center">
            Page {page} of {Math.ceil(total / pageSize)}
          </span>
          <button
            type="button"
            disabled={page * pageSize >= total}
            onClick={() => setPage((p) => p + 1)}
            className="btn-secondary text-sm disabled:opacity-40"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
