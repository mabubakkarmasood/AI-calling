import { useCallback, useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ClipboardList, Eye, Search } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';

interface UsageLogRow {
  usage_log_order_id: string | null;
  tenant_id: string;
  client_display: string;
  order_id: string;
  package_name: string;
  plan_slug: string;
  occurred_at: string | null;
  amount_usd: number | null;
  package_status?: 'active' | 'suspended' | null;
}

function statusBadge(status: UsageLogRow['package_status']) {
  if (status === 'active') {
    return (
      <span className="inline-flex px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300">
        Active
      </span>
    );
  }
  if (status === 'suspended') {
    return (
      <span className="inline-flex px-2 py-0.5 rounded-full text-xs font-medium bg-gray-200 text-gray-700 dark:bg-gray-700 dark:text-gray-300">
        Suspended
      </span>
    );
  }
  return <span className="text-xs text-gray-400">—</span>;
}

export default function AdminUsageLog() {
  const navigate = useNavigate();
  const [rows, setRows] = useState<UsageLogRow[]>([]);
  const [total, setTotal] = useState(0);
  const [listSource, setListSource] = useState<string>('');
  const [page, setPage] = useState(1);
  const [pageSize] = useState(50);
  const [qInput, setQInput] = useState('');
  const [q, setQ] = useState('');
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const t = window.setTimeout(() => setQ(qInput.trim()), 300);
    return () => window.clearTimeout(t);
  }, [qInput]);

  useEffect(() => {
    setPage(1);
  }, [q]);

  const load = useCallback((signal?: AbortSignal) => {
    setLoading(true);
    adminApi
      .listUsageLog({ q: q || undefined, page, page_size: pageSize })
      .then((res) => {
        if (signal?.aborted) return;
        const d = res.data as { rows?: UsageLogRow[]; total?: number; list_source?: string };
        setRows(d.rows || []);
        setTotal(typeof d.total === 'number' ? d.total : 0);
        setListSource(typeof d.list_source === 'string' ? d.list_source : '');
      })
      .catch(() => {
        if (signal?.aborted) return;
        toast.error('Failed to load usage log');
        setRows([]);
        setTotal(0);
      })
      .finally(() => {
        if (!signal?.aborted) setLoading(false);
      });
  }, [page, pageSize, q]);

  useEffect(() => {
    const ac = new AbortController();
    void load(ac.signal);
    return () => ac.abort();
  }, [load]);

  const totalPages = useMemo(() => Math.max(1, Math.ceil(total / pageSize)), [total, pageSize]);

  const openRow = (r: UsageLogRow) => {
    if (r.usage_log_order_id) {
      navigate(`/admin/usage-log/order/${r.usage_log_order_id}`);
    } else {
      navigate(`/admin/usage-log/${r.tenant_id}`);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <ClipboardList className="w-6 h-6" />
            Usage log
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 max-w-3xl">
            One row per order (Stripe invoice when connected). Amount and date are from the invoice. Open a row for
            frozen package pricing, catalog rates at purchase, and usage vs limits.
            {listSource === 'tenants_fallback' ? (
              <span className="block mt-1 text-amber-700/90 dark:text-amber-300/90">
                Stripe not configured — showing one row per account (current subscription) instead of invoices.
              </span>
            ) : null}
          </p>
        </div>
        <span className="text-sm text-gray-500 shrink-0">
          {total === 0 ? '0' : `${(page - 1) * pageSize + 1}–${Math.min(page * pageSize, total)}`} of {total}
        </span>
      </div>

      <div className="relative flex-1 min-w-[200px] max-w-md">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
        <input
          type="search"
          placeholder="Search client, order id, package…"
          value={qInput}
          onChange={(e) => setQInput(e.target.value)}
          className="w-full pl-10 pr-4 py-2 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl text-sm focus:ring-2 focus:ring-amber-500/30 focus:border-amber-500 outline-none"
        />
      </div>

      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm overflow-x-auto">
        {loading ? (
          <div className="flex items-center justify-center h-48">
            <div className="w-6 h-6 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
          </div>
        ) : (
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200 dark:border-gray-700">
                <th className="text-left py-3 px-4 font-medium text-gray-500">Client</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Order ID</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Package</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Status</th>
                <th className="text-left py-3 px-4 font-medium text-gray-500">Date</th>
                <th className="text-right py-3 px-4 font-medium text-gray-500">Amount</th>
                <th className="text-center py-3 px-4 font-medium text-gray-500 w-24">View</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r) => (
                <tr
                  key={r.usage_log_order_id ? `o-${r.usage_log_order_id}` : `t-${r.tenant_id}-${r.order_id}`}
                  role="button"
                  tabIndex={0}
                  onClick={() => openRow(r)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' || e.key === ' ') {
                      e.preventDefault();
                      openRow(r);
                    }
                  }}
                  className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition cursor-pointer"
                >
                  <td className="py-3 px-4 text-gray-900 dark:text-white font-medium">{r.client_display}</td>
                  <td className="py-3 px-4 font-mono text-xs text-gray-700 dark:text-gray-300 max-w-[180px] truncate" title={r.order_id}>
                    {r.order_id}
                  </td>
                  <td className="py-3 px-4 text-gray-800 dark:text-gray-200">{r.package_name || r.plan_slug}</td>
                  <td className="py-3 px-4">{statusBadge(r.package_status)}</td>
                  <td className="py-3 px-4 text-xs text-gray-600 dark:text-gray-400 whitespace-nowrap">
                    {r.occurred_at ? new Date(r.occurred_at).toLocaleString() : '—'}
                  </td>
                  <td className="py-3 px-4 text-right font-mono text-xs text-gray-800 dark:text-gray-200">
                    {r.amount_usd != null && r.amount_usd !== undefined ? `$${Number(r.amount_usd).toFixed(2)}` : '—'}
                  </td>
                  <td className="py-3 px-4 text-center">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        openRow(r);
                      }}
                      className="inline-flex items-center justify-center p-2 rounded-lg text-amber-600 hover:bg-amber-50 dark:hover:bg-amber-900/20"
                      aria-label="View usage detail"
                    >
                      <Eye className="w-4 h-4" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {!loading && rows.length === 0 && (
          <p className="text-center text-gray-500 py-12 text-sm">No rows match this search.</p>
        )}
      </div>

      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-3 text-sm">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="px-3 py-1.5 rounded-lg border border-gray-200 dark:border-gray-600 disabled:opacity-40"
          >
            Previous
          </button>
          <span className="text-gray-600 dark:text-gray-400">
            Page {page} / {totalPages}
          </span>
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="px-3 py-1.5 rounded-lg border border-gray-200 dark:border-gray-600 disabled:opacity-40"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
