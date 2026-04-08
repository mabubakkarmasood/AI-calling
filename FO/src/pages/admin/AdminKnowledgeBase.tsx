import { useEffect, useState } from 'react';
import { FileText, Database, ArrowLeft, Search, Users, X, AlertCircle, CheckCircle, Clock } from 'lucide-react';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import StatCard from '../../components/admin/StatCard';
import toast from 'react-hot-toast';

interface TenantKBStat {
  tenant_id: string; tenant_name: string; total_documents: number;
  ready: number; processing: number; failed: number; total_chunks: number;
}

interface DocRow {
  id: string; tenant_id: string; tenant_name: string; filename: string;
  file_type: string; file_size: number | null; status: string;
  knowledge_base_type: string; chunk_count: number;
  error_message: string | null; created_at: string | null;
}

interface DocDetail {
  id: string; tenant_id: string; tenant_name: string; filename: string;
  file_type: string; file_size: number | null; status: string;
  knowledge_base_type: string; chunk_count: number;
  error_message: string | null; created_at: string | null; updated_at: string | null;
}

interface KBStats { total_documents: number; by_status: Record<string, number>; top_tenants: any[] }

const DOC_STATUSES = ['', 'uploaded', 'processing', 'ready', 'failed'];
type View = 'tenants' | 'documents';

function formatSize(bytes: number | null) {
  if (!bytes) return '-';
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)}MB`;
}

export default function AdminKnowledgeBase() {
  const [view, setView] = useState<View>('tenants');
  const [tenantStats, setTenantStats] = useState<TenantKBStat[]>([]);
  const [selectedTenant, setSelectedTenant] = useState<TenantKBStat | null>(null);
  const [docs, setDocs] = useState<DocRow[]>([]);
  const [selectedDoc, setSelectedDoc] = useState<DocDetail | null>(null);
  const [showDetailModal, setShowDetailModal] = useState(false);
  const [stats, setStats] = useState<KBStats | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [tenantSearch, setTenantSearch] = useState('');
  const [loadingTenants, setLoadingTenants] = useState(true);
  const [loadingDocs, setLoadingDocs] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const pageSize = 50;

  useEffect(() => {
    Promise.all([
      adminApi.getKBByTenant(),
      adminApi.getKBStats(),
    ]).then(([byTenantRes, statsRes]) => {
      setTenantStats(byTenantRes.data);
      setStats(statsRes.data);
    }).catch(() => toast.error('Failed to load')).finally(() => setLoadingTenants(false));
  }, []);

  const loadDocs = (tenantId: string, p = 1) => {
    setLoadingDocs(true);
    adminApi.listKBDocuments({
      tenant_id: tenantId,
      status: statusFilter || undefined,
      q: search || undefined,
      page: p, page_size: pageSize,
    })
      .then(({ data }) => { setDocs(data.documents); setTotal(data.total); })
      .catch(() => toast.error('Failed to load documents'))
      .finally(() => setLoadingDocs(false));
  };

  const openDocDetail = (docId: string) => {
    setLoadingDetail(true);
    setShowDetailModal(true);
    adminApi.getKBDocumentDetail(docId)
      .then(({ data }) => setSelectedDoc(data))
      .catch(() => toast.error('Failed to load document'))
      .finally(() => setLoadingDetail(false));
  };

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    setSearch(searchInput.trim());
    if (selectedTenant) loadDocs(selectedTenant.tenant_id, 1);
  };

  useEffect(() => {
    if (view === 'documents' && selectedTenant) loadDocs(selectedTenant.tenant_id);
  }, [statusFilter, search]);

  const filteredTenants = tenantStats.filter(t =>
    !tenantSearch || t.tenant_name.toLowerCase().includes(tenantSearch.toLowerCase())
  );

  if (view === 'tenants') {
    return (
      <div className="space-y-6">
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Database className="w-6 h-6" /> Knowledge Base
        </h1>

        {stats && (
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatCard label="Total Documents" value={stats.total_documents} icon={FileText} color="from-blue-500 to-cyan-500" />
            <StatCard label="Ready" value={stats.by_status['ready'] || 0} icon={CheckCircle} color="from-emerald-500 to-teal-500" />
            <StatCard label="Processing" value={stats.by_status['processing'] || 0} icon={Clock} color="from-amber-500 to-orange-500" />
            <StatCard label="Failed" value={stats.by_status['failed'] || 0} icon={AlertCircle} color="from-red-500 to-rose-500" />
          </div>
        )}

        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={tenantSearch} onChange={(e) => setTenantSearch(e.target.value)} placeholder="Search tenants..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 outline-none" />
        </div>

        {loadingTenants ? (
          <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
        ) : (
          <div className="grid gap-3">
            {filteredTenants.map((t) => (
              <button key={t.tenant_id} onClick={() => { setSelectedTenant(t); setView('documents'); loadDocs(t.tenant_id); }}
                className="w-full text-left bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-5 shadow-sm hover:border-amber-300 dark:hover:border-amber-600 hover:shadow-md transition">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-blue-500 to-cyan-600 flex items-center justify-center">
                      <Database className="w-4 h-4 text-white" />
                    </div>
                    <div>
                      <p className="font-semibold text-gray-900 dark:text-white">{t.tenant_name}</p>
                      <p className="text-xs text-gray-400">{t.total_chunks.toLocaleString()} total chunks</p>
                    </div>
                  </div>
                  <div className="flex gap-3 text-center">
                    <div><p className="text-xl font-bold text-gray-900 dark:text-white">{t.total_documents}</p><p className="text-xs text-gray-400">Total</p></div>
                    <div><p className="text-xl font-bold text-emerald-600">{t.ready}</p><p className="text-xs text-gray-400">Ready</p></div>
                    {t.processing > 0 && <div><p className="text-xl font-bold text-amber-500">{t.processing}</p><p className="text-xs text-gray-400">Processing</p></div>}
                    {t.failed > 0 && <div><p className="text-xl font-bold text-red-500">{t.failed}</p><p className="text-xs text-gray-400">Failed</p></div>}
                  </div>
                </div>
              </button>
            ))}
            {filteredTenants.length === 0 && <p className="text-center py-8 text-gray-400">No knowledge base data found</p>}
          </div>
        )}
      </div>
    );
  }

  // Documents view
  return (
    <div className="space-y-6">
      <div className="flex items-center gap-4">
        <button onClick={() => setView('tenants')} className="p-2 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-xl transition"><ArrowLeft className="w-5 h-5" /></button>
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <Database className="w-5 h-5" /> {selectedTenant?.tenant_name}
          </h1>
          <p className="text-sm text-gray-400">Click a document to see full details</p>
        </div>
        <span className="ml-auto text-sm text-gray-500">{total} documents</span>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <form onSubmit={handleSearch} className="relative max-w-sm flex-1">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={searchInput} onChange={(e) => setSearchInput(e.target.value)} placeholder="Search files..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 outline-none" />
        </form>
        <div className="flex gap-1.5">
          {DOC_STATUSES.map((s) => (
            <button key={s} onClick={() => { setStatusFilter(s); setPage(1); if (selectedTenant) loadDocs(selectedTenant.tenant_id, 1); }}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${statusFilter === s ? 'bg-amber-500 text-white border-amber-500' : 'border-gray-200 dark:border-gray-700 text-gray-500'}`}>
              {s || 'All'}
            </button>
          ))}
        </div>
      </div>

      {loadingDocs ? (
        <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
      ) : (
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-gray-200 dark:border-gray-700">
              <th className="text-left py-3 px-4 font-medium text-gray-500">File</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Type</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Size</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Status</th>
              <th className="text-right py-3 px-4 font-medium text-gray-500">Chunks</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Created</th>
            </tr></thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id} onClick={() => openDocDetail(d.id)}
                  className="border-b border-gray-100 dark:border-gray-800 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-800/50 transition">
                  <td className="py-3 px-4">
                    <p className="font-medium text-gray-900 dark:text-white truncate max-w-xs">{d.filename}</p>
                    {d.error_message && <p className="text-xs text-red-500 truncate max-w-xs">{d.error_message}</p>}
                  </td>
                  <td className="py-3 px-4"><span className="uppercase text-xs font-mono px-2 py-0.5 rounded bg-gray-100 dark:bg-gray-700">{d.file_type}</span></td>
                  <td className="py-3 px-4 text-gray-500">{formatSize(d.file_size)}</td>
                  <td className="py-3 px-4"><StatusBadge status={d.status} /></td>
                  <td className="py-3 px-4 text-right font-mono text-gray-600 dark:text-gray-400">{d.chunk_count}</td>
                  <td className="py-3 px-4 text-xs text-gray-400">{d.created_at ? new Date(d.created_at).toLocaleDateString() : '-'}</td>
                </tr>
              ))}
              {docs.length === 0 && <tr><td colSpan={6} className="text-center py-8 text-gray-400">No documents found</td></tr>}
            </tbody>
          </table>
          {Math.ceil(total / pageSize) > 1 && (
            <div className="flex justify-between items-center p-4 border-t border-gray-200 dark:border-gray-700">
              <span className="text-sm text-gray-500">Page {page} of {Math.ceil(total / pageSize)}</span>
              <div className="flex gap-2">
                <button onClick={() => { const p = page - 1; setPage(p); if (selectedTenant) loadDocs(selectedTenant.tenant_id, p); }} disabled={page <= 1} className="px-3 py-1 rounded-lg border text-sm disabled:opacity-30">Prev</button>
                <button onClick={() => { const p = page + 1; setPage(p); if (selectedTenant) loadDocs(selectedTenant.tenant_id, p); }} disabled={page >= Math.ceil(total / pageSize)} className="px-3 py-1 rounded-lg border text-sm disabled:opacity-30">Next</button>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Document Detail Modal */}
      {showDetailModal && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" onClick={() => setShowDetailModal(false)}>
          <div className="bg-white dark:bg-gray-900 rounded-2xl p-6 w-full max-w-lg shadow-2xl" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-start justify-between mb-4">
              <h2 className="text-lg font-bold text-gray-900 dark:text-white">Document Detail</h2>
              <button onClick={() => setShowDetailModal(false)} className="p-1 hover:bg-gray-100 dark:hover:bg-gray-800 rounded-lg"><X className="w-5 h-5" /></button>
            </div>
            {loadingDetail ? (
              <div className="flex justify-center py-8"><div className="w-6 h-6 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
            ) : selectedDoc && (
              <div className="space-y-3">
                <div>
                  <p className="text-xs text-gray-400 mb-0.5">Filename</p>
                  <p className="font-semibold text-gray-900 dark:text-white break-all">{selectedDoc.filename}</p>
                </div>
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div><p className="text-xs text-gray-400">Status</p><StatusBadge status={selectedDoc.status} /></div>
                  <div><p className="text-xs text-gray-400">File Type</p><span className="font-mono uppercase">{selectedDoc.file_type}</span></div>
                  <div><p className="text-xs text-gray-400">Size</p><p>{formatSize(selectedDoc.file_size)}</p></div>
                  <div><p className="text-xs text-gray-400">Chunks</p><p className="font-bold">{selectedDoc.chunk_count}</p></div>
                  <div><p className="text-xs text-gray-400">KB Type</p><p className="capitalize">{selectedDoc.knowledge_base_type?.replace('_', ' ')}</p></div>
                  <div><p className="text-xs text-gray-400">Tenant</p><p>{selectedDoc.tenant_name}</p></div>
                  <div><p className="text-xs text-gray-400">Created</p><p>{selectedDoc.created_at ? new Date(selectedDoc.created_at).toLocaleString() : '-'}</p></div>
                  {selectedDoc.updated_at && <div><p className="text-xs text-gray-400">Updated</p><p>{new Date(selectedDoc.updated_at).toLocaleString()}</p></div>}
                </div>
                {selectedDoc.error_message && (
                  <div className="p-3 bg-red-50 dark:bg-red-900/20 rounded-xl">
                    <p className="text-xs font-semibold text-red-600 mb-1">Error</p>
                    <p className="text-sm text-red-700 dark:text-red-400">{selectedDoc.error_message}</p>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
