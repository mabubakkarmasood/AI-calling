import { useEffect, useState } from 'react';
import { AlertTriangle, AlertCircle, FileText, Plug, Phone, ChevronDown, ChevronUp, Search, X } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';

interface ErrorItem {
  id: string;
  category: 'call' | 'document' | 'integration';
  severity: 'error' | 'warning';
  tenant_id: string;
  tenant_name: string;
  title: string;
  message: string;
  detail: Record<string, any>;
  created_at: string | null;
}

interface ErrorSummary {
  errors: ErrorItem[];
  total: number;
  page: number;
  page_size: number;
  counts: { calls: number; documents: number; integrations: number; total: number };
  period_days: number;
}

const CATEGORY_ICONS = {
  call: Phone,
  document: FileText,
  integration: Plug,
};

const CATEGORY_COLORS = {
  call: 'text-red-500 bg-red-50 dark:bg-red-900/20',
  document: 'text-orange-500 bg-orange-50 dark:bg-orange-900/20',
  integration: 'text-yellow-500 bg-yellow-50 dark:bg-yellow-900/20',
};

const DAY_OPTIONS = [1, 7, 14, 30, 60, 90];

export default function AdminErrors() {
  const [data, setData] = useState<ErrorSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [days, setDays] = useState(7);
  const [category, setCategory] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const pageSize = 50;

  const load = (d: number, cat: string, p: number) => {
    setLoading(true);
    adminApi.getErrors({ days: d, category: cat || undefined, page: p, page_size: pageSize })
      .then(({ data: res }) => setData(res))
      .catch(() => toast.error('Failed to load errors'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(days, category, page); }, [days, category, page]);

  const filtered = data?.errors.filter((e) => {
    if (!search) return true;
    const q = search.toLowerCase();
    return e.tenant_name.toLowerCase().includes(q) || e.message.toLowerCase().includes(q) || e.title.toLowerCase().includes(q);
  }) || [];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <AlertTriangle className="w-6 h-6 text-red-500" /> System Errors
          </h1>
          <p className="text-sm text-gray-400 mt-0.5">Failed calls, document processing errors, integration failures</p>
        </div>
      </div>

      {/* Period selector */}
      <div className="flex items-center gap-2 flex-wrap">
        <span className="text-xs text-gray-400 font-medium">Last:</span>
        {DAY_OPTIONS.map((d) => (
          <button key={d} onClick={() => { setDays(d); setPage(1); }}
            className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${days === d ? 'bg-amber-500 text-white border-amber-500' : 'border-gray-200 dark:border-gray-700 text-gray-500 hover:bg-gray-50'}`}>
            {d === 1 ? '24h' : `${d}d`}
          </button>
        ))}
      </div>

      {/* Counts */}
      {data && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <button onClick={() => { setCategory(''); setPage(1); }}
            className={`p-4 rounded-2xl border text-center transition ${!category ? 'border-amber-400 bg-amber-50 dark:bg-amber-900/20' : 'border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80'}`}>
            <AlertCircle className="w-5 h-5 mx-auto mb-1 text-amber-500" />
            <p className="text-2xl font-bold text-gray-900 dark:text-white">{data.counts.total}</p>
            <p className="text-xs text-gray-400">All Errors</p>
          </button>
          {(['calls', 'documents', 'integrations'] as const).map((cat) => {
            const catKey = cat === 'calls' ? 'call' : cat === 'documents' ? 'document' : 'integration';
            const Icon = CATEGORY_ICONS[catKey as keyof typeof CATEGORY_ICONS];
            return (
              <button key={cat} onClick={() => { setCategory(catKey); setPage(1); }}
                className={`p-4 rounded-2xl border text-center transition ${category === catKey ? 'border-amber-400 bg-amber-50 dark:bg-amber-900/20' : 'border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80'}`}>
                <Icon className={`w-5 h-5 mx-auto mb-1 ${category === catKey ? 'text-amber-500' : 'text-gray-400'}`} />
                <p className="text-2xl font-bold text-gray-900 dark:text-white">{data.counts[cat]}</p>
                <p className="text-xs text-gray-400 capitalize">{cat}</p>
              </button>
            );
          })}
        </div>
      )}

      {/* Search */}
      <div className="relative max-w-sm">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
        <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search tenant, message..."
          className="w-full pl-10 pr-8 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 outline-none" />
        {search && <button onClick={() => setSearch('')} className="absolute right-3 top-1/2 -translate-y-1/2"><X className="w-3 h-3 text-gray-400" /></button>}
      </div>

      {loading ? (
        <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
      ) : (
        <div className="space-y-2">
          {filtered.map((err) => {
            const Icon = CATEGORY_ICONS[err.category];
            const isExpanded = expandedId === err.id;
            return (
              <div key={`${err.category}-${err.id}`}
                className={`bg-white dark:bg-gray-800/80 rounded-2xl border shadow-sm overflow-hidden transition ${err.severity === 'error' ? 'border-red-200 dark:border-red-900/40' : 'border-yellow-200 dark:border-yellow-900/40'}`}>
                <button className="w-full text-left p-4" onClick={() => setExpandedId(isExpanded ? null : err.id)}>
                  <div className="flex items-start gap-3">
                    <div className={`p-2 rounded-xl flex-shrink-0 ${CATEGORY_COLORS[err.category]}`}>
                      <Icon className="w-4 h-4" />
                    </div>
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap mb-1">
                        <span className="text-xs font-semibold text-gray-500 uppercase">{err.category}</span>
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase ${err.severity === 'error' ? 'bg-red-100 text-red-600 dark:bg-red-900/30' : 'bg-yellow-100 text-yellow-600 dark:bg-yellow-900/30'}`}>{err.severity}</span>
                        <span className="text-xs px-2 py-0.5 rounded-full bg-gray-100 dark:bg-gray-700 text-gray-500">{err.tenant_name}</span>
                      </div>
                      <p className="font-semibold text-gray-900 dark:text-white text-sm">{err.title}</p>
                      <p className="text-xs text-gray-400 mt-0.5 truncate">{err.message}</p>
                    </div>
                    <div className="flex-shrink-0 flex items-center gap-3">
                      <span className="text-xs text-gray-400">{err.created_at ? new Date(err.created_at).toLocaleString() : '-'}</span>
                      {isExpanded ? <ChevronUp className="w-4 h-4 text-gray-400" /> : <ChevronDown className="w-4 h-4 text-gray-400" />}
                    </div>
                  </div>
                </button>
                {isExpanded && (
                  <div className="px-4 pb-4 pt-0">
                    <div className="ml-11 p-3 bg-gray-50 dark:bg-gray-900/50 rounded-xl">
                      <h4 className="text-xs font-semibold text-gray-500 mb-2">Details</h4>
                      <dl className="grid grid-cols-2 gap-2 text-xs">
                        {Object.entries(err.detail).filter(([, v]) => v != null && v !== '').map(([k, v]) => (
                          <div key={k} className={typeof v === 'string' && v.length > 80 ? 'col-span-2' : ''}>
                            <dt className="text-gray-400 font-medium capitalize">{k.replace(/_/g, ' ')}</dt>
                            <dd className="text-gray-700 dark:text-gray-300 mt-0.5">
                              {typeof v === 'string' && v.length > 80
                                ? <pre className="whitespace-pre-wrap break-words font-sans max-h-32 overflow-y-auto">{v}</pre>
                                : String(v)}
                            </dd>
                          </div>
                        ))}
                      </dl>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
          {filtered.length === 0 && (
            <div className="text-center py-12">
              <AlertCircle className="w-10 h-10 text-gray-300 mx-auto mb-3" />
              <p className="text-gray-400">No errors in the last {days} day{days !== 1 ? 's' : ''}</p>
            </div>
          )}
        </div>
      )}

      {data && Math.ceil(data.total / pageSize) > 1 && (
        <div className="flex justify-between items-center">
          <span className="text-sm text-gray-500">Page {page} of {Math.ceil(data.total / pageSize)} ({data.total} total)</span>
          <div className="flex gap-2">
            <button onClick={() => setPage(p => p - 1)} disabled={page <= 1} className="px-3 py-1.5 rounded-lg border text-sm disabled:opacity-30">Prev</button>
            <button onClick={() => setPage(p => p + 1)} disabled={page >= Math.ceil(data.total / pageSize)} className="px-3 py-1.5 rounded-lg border text-sm disabled:opacity-30">Next</button>
          </div>
        </div>
      )}
    </div>
  );
}
