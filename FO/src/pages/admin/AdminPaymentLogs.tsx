import { useEffect, useMemo, useState } from 'react';
import {
  CreditCard, Search, Filter, X, Eye, RotateCcw, Wallet, AlertCircle,
} from 'lucide-react';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import AdminPagination from '../../components/admin/AdminPagination';
import toast from 'react-hot-toast';

const PAGE_SIZE = 50;

type TabKey = 'payment' | 'refund';

interface PaymentRow {
  id: string;
  order_id: string;
  tenant_id: string;
  name: string;
  first_name: string;
  last_name: string;
  total_amount: number;
  captured_amount: number;
  currency: string;
  status: string;
  plugin_name: string;
  billing_reason?: string | null;
  invoice_number?: string | null;
  hosted_invoice_url?: string | null;
  date: string | null;
}

interface RefundRow {
  id: string;
  order_id: string;
  tenant_id: string | null;
  name: string;
  first_name: string;
  last_name: string;
  amount: number;
  currency: string;
  refund_type: string;
  status: string;
  plugin_name: string;
  reason: string | null;
  failure_reason: string | null;
  stripe_refund_id: string;
  stripe_invoice_id: string | null;
  date: string | null;
}

const PAYMENT_STATUS_OPTIONS = [
  'Paid', 'UnPaid', 'Pending', 'Authorized', 'Refunded',
  'Paid Manually', 'Cancelled', 'Cash Refund', 'Partial Refund',
];
const REFUND_STATUS_OPTIONS = ['Success', 'Failed', 'Pending'];

function PaymentStatusPill({ status }: { status: string }) {
  const k = status.toLowerCase();
  const cls =
    k === 'paid' ? 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-300'
    : k === 'paid manually' ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-300'
    : k === 'unpaid' ? 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300'
    : k === 'pending' ? 'bg-violet-100 text-violet-800 dark:bg-violet-900/30 dark:text-violet-300'
    : k === 'authorized' ? 'bg-sky-100 text-sky-700 dark:bg-sky-900/30 dark:text-sky-300'
    : k === 'refunded' ? 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-300'
    : k === 'partial refund' ? 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-300'
    : k === 'cash refund' ? 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-300'
    : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-300';
  return <span className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium ${cls}`}>{status}</span>;
}

function RowSkeleton({ cols }: { cols: number }) {
  return (
    <tr>
      {Array.from({ length: cols }).map((_, i) => (
        <td key={i} className="py-3 px-4">
          <div className="h-3 bg-gray-200 dark:bg-gray-700/60 rounded animate-pulse" />
        </td>
      ))}
    </tr>
  );
}

export default function AdminPaymentLogs() {
  const [tab, setTab] = useState<TabKey>('payment');
  const [showFilters, setShowFilters] = useState(false);

  // Payment tab state
  const [paymentRows, setPaymentRows] = useState<PaymentRow[]>([]);
  const [paymentLoading, setPaymentLoading] = useState(false);
  const [paymentSearch, setPaymentSearch] = useState('');
  const [paymentSearchDebounced, setPaymentSearchDebounced] = useState('');
  const [paymentStatus, setPaymentStatus] = useState<string>('');
  const [paymentTotal, setPaymentTotal] = useState(0);
  const [paymentPage, setPaymentPage] = useState(1);
  const [stripeWarning, setStripeWarning] = useState(false);

  // Refund tab state
  const [refundRows, setRefundRows] = useState<RefundRow[]>([]);
  const [refundLoading, setRefundLoading] = useState(false);
  const [refundSearch, setRefundSearch] = useState('');
  const [refundSearchDebounced, setRefundSearchDebounced] = useState('');
  const [refundStatus, setRefundStatus] = useState<string>('');
  const [refundTotal, setRefundTotal] = useState(0);
  const [refundPage, setRefundPage] = useState(1);
  const [refundReasonModal, setRefundReasonModal] = useState<RefundRow | null>(null);

  useEffect(() => {
    const t = window.setTimeout(() => setPaymentSearchDebounced(paymentSearch.trim()), 300);
    return () => window.clearTimeout(t);
  }, [paymentSearch]);

  useEffect(() => {
    const t = window.setTimeout(() => setRefundSearchDebounced(refundSearch.trim()), 300);
    return () => window.clearTimeout(t);
  }, [refundSearch]);

  useEffect(() => {
    setPaymentPage(1);
  }, [paymentStatus, paymentSearchDebounced]);

  useEffect(() => {
    setRefundPage(1);
  }, [refundStatus, refundSearchDebounced]);

  // Load on tab switch
  useEffect(() => {
    if (tab !== 'payment') return;
    setPaymentLoading(true);
    adminApi
      .listPayments({
        status: paymentStatus || undefined,
        search: paymentSearchDebounced || undefined,
        page: paymentPage,
        page_size: PAGE_SIZE,
      })
      .then(({ data }) => {
        setPaymentRows(data.items || []);
        setPaymentTotal(data.total || 0);
        setStripeWarning(!data.stripe_available);
      })
      .catch(() => toast.error('Failed to load payments'))
      .finally(() => setPaymentLoading(false));
  }, [tab, paymentStatus, paymentSearchDebounced, paymentPage]);

  useEffect(() => {
    if (tab !== 'refund') return;
    setRefundLoading(true);
    adminApi
      .listRefunds({
        status: refundStatus || undefined,
        search: refundSearchDebounced || undefined,
        page: refundPage,
        page_size: PAGE_SIZE,
      })
      .then(({ data }) => {
        setRefundRows(data.items || []);
        setRefundTotal(data.total || 0);
      })
      .catch(() => toast.error('Failed to load refunds'))
      .finally(() => setRefundLoading(false));
  }, [tab, refundStatus, refundSearchDebounced, refundPage]);

  const paymentTotalPages = Math.max(1, Math.ceil(paymentTotal / PAGE_SIZE));
  const refundTotalPages = Math.max(1, Math.ceil(refundTotal / PAGE_SIZE));

  const filterCount = useMemo(() => {
    if (tab === 'payment') return (paymentStatus ? 1 : 0);
    return (refundStatus ? 1 : 0);
  }, [tab, paymentStatus, refundStatus]);

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-1 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <CreditCard className="w-6 h-6" /> Payment List
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            List of payment &amp; refund details.
          </p>
        </div>
        <span className="text-sm text-gray-500 shrink-0">
          {tab === 'payment'
            ? `${paymentTotal.toLocaleString()} payment${paymentTotal === 1 ? '' : 's'}`
            : `${refundTotal.toLocaleString()} refund${refundTotal === 1 ? '' : 's'}`}
        </span>
      </div>

      {stripeWarning && (
        <div className="rounded-xl border border-amber-200/70 dark:border-amber-700/60 bg-amber-50/70 dark:bg-amber-900/20 px-4 py-3 text-sm text-amber-900 dark:text-amber-200 flex items-start gap-2">
          <AlertCircle className="w-4 h-4 shrink-0 mt-0.5" />
          <span>
            Stripe API not reachable from this server. Set <code className="font-mono">STRIPE_SECRET_KEY</code> in the backend
            <code className="font-mono"> .env</code> so payments and refunds can be loaded live.
          </span>
        </div>
      )}

      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm overflow-hidden">
        {/* Tabs */}
        <div className="grid grid-cols-2 border-b border-gray-200 dark:border-gray-700">
          {([
            { k: 'payment', label: 'Payment', icon: Wallet },
            { k: 'refund', label: 'Refund', icon: RotateCcw },
          ] as const).map(({ k, label, icon: Ic }) => (
            <button
              key={k}
              type="button"
              onClick={() => setTab(k)}
              className={`flex items-center justify-center gap-2 py-3 text-sm font-medium transition-colors ${
                tab === k
                  ? 'text-amber-700 dark:text-amber-300 border-b-2 border-amber-500'
                  : 'text-gray-500 hover:text-gray-700 dark:text-gray-400 dark:hover:text-gray-200'
              }`}
            >
              <Ic className="w-4 h-4" /> {label}
            </button>
          ))}
        </div>

        {/* Filter bar */}
        <div className="flex flex-wrap items-center gap-3 px-4 py-3 border-b border-gray-100 dark:border-gray-700/60">
          <div className="relative flex-1 min-w-[220px] max-w-sm">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
            <input
              type="text"
              placeholder="Search"
              value={tab === 'payment' ? paymentSearch : refundSearch}
              onChange={(e) => (tab === 'payment' ? setPaymentSearch(e.target.value) : setRefundSearch(e.target.value))}
              className="w-full pl-10 pr-4 py-2 bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-xl text-sm focus:ring-2 focus:ring-amber-500/30 focus:border-amber-500 outline-none"
            />
          </div>
          <button
            type="button"
            onClick={() => setShowFilters((v) => !v)}
            className={`inline-flex items-center gap-2 px-3 py-2 rounded-xl border text-sm transition-colors ${
              showFilters
                ? 'border-amber-500 text-amber-700 dark:text-amber-300 bg-amber-50/60 dark:bg-amber-900/20'
                : 'border-gray-200 dark:border-gray-700 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-800'
            }`}
          >
            <Filter className="w-4 h-4" /> Filters{filterCount > 0 ? ` (${filterCount})` : ''}
          </button>
          {filterCount > 0 && (
            <button
              type="button"
              onClick={() => {
                if (tab === 'payment') {
                  setPaymentStatus('');
                  setPaymentSearch('');
                } else {
                  setRefundStatus('');
                  setRefundSearch('');
                }
              }}
              className="text-xs text-amber-600 hover:text-amber-700 font-medium"
            >
              Clear filters
            </button>
          )}
        </div>

        <div className="flex">
          {showFilters && (
            <aside className="w-60 shrink-0 border-r border-gray-100 dark:border-gray-700/60 p-4 space-y-4 bg-gray-50/60 dark:bg-gray-900/30">
              <div className="flex items-center justify-between">
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Filters</h3>
                <button
                  type="button"
                  className="text-gray-400 hover:text-gray-700 dark:hover:text-gray-200"
                  onClick={() => setShowFilters(false)}
                >
                  <X className="w-4 h-4" />
                </button>
              </div>
              <div>
                <p className="text-xs font-semibold text-gray-700 dark:text-gray-300 mb-2">
                  {tab === 'payment' ? 'Payment Status' : 'Refund Status'}
                </p>
                <ul className="space-y-1.5">
                  {(tab === 'payment' ? PAYMENT_STATUS_OPTIONS : REFUND_STATUS_OPTIONS).map((s) => {
                    const checked = tab === 'payment' ? paymentStatus === s : refundStatus === s;
                    return (
                      <li key={s}>
                        <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-200 cursor-pointer">
                          <input
                            type="radio"
                            checked={checked}
                            onChange={() => {
                              if (tab === 'payment') setPaymentStatus(s);
                              else setRefundStatus(s);
                            }}
                            className="text-amber-500 focus:ring-amber-500"
                          />
                          {s}
                        </label>
                      </li>
                    );
                  })}
                </ul>
                <button
                  type="button"
                  onClick={() => (tab === 'payment' ? setPaymentStatus('') : setRefundStatus(''))}
                  className="mt-3 text-xs text-gray-500 hover:text-amber-700"
                >
                  Reset
                </button>
              </div>
            </aside>
          )}

          <div className="flex-1 overflow-x-auto">
            {tab === 'payment' && !paymentLoading && paymentTotal > 0 && (
              <div className="px-4 pt-4">
                <AdminPagination
                  page={paymentPage}
                  totalPages={paymentTotalPages}
                  total={paymentTotal}
                  pageSize={PAGE_SIZE}
                  onPageChange={setPaymentPage}
                  loading={paymentLoading}
                />
              </div>
            )}
            {tab === 'refund' && !refundLoading && refundTotal > 0 && (
              <div className="px-4 pt-4">
                <AdminPagination
                  page={refundPage}
                  totalPages={refundTotalPages}
                  total={refundTotal}
                  pageSize={PAGE_SIZE}
                  onPageChange={setRefundPage}
                  loading={refundLoading}
                />
              </div>
            )}
            {tab === 'payment' ? (
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-200 dark:border-gray-700 bg-gray-50/60 dark:bg-gray-900/40">
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Order Id</th>
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Name</th>
                    <th className="text-right py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Total Amount</th>
                    <th className="text-right py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Captured Amount</th>
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Status</th>
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Plugin Name</th>
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Date</th>
                  </tr>
                </thead>
                <tbody>
                  {paymentLoading ? (
                    Array.from({ length: 6 }).map((_, i) => <RowSkeleton key={i} cols={7} />)
                  ) : paymentRows.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="text-center py-12 text-gray-400">No payments yet.</td>
                    </tr>
                  ) : (
                    paymentRows.map((p) => (
                      <tr
                        key={p.id}
                        className="border-b border-gray-100 dark:border-gray-800 hover:bg-amber-50/40 dark:hover:bg-amber-900/10 transition"
                      >
                        <td className="py-3 px-4 font-mono text-xs text-gray-700 dark:text-gray-300 max-w-[180px] truncate" title={p.order_id}>{p.order_id}</td>
                        <td className="py-3 px-4 text-gray-900 dark:text-white">{p.name}</td>
                        <td className="py-3 px-4 text-right font-mono">${p.total_amount.toFixed(2)}</td>
                        <td className="py-3 px-4 text-right font-mono">${p.captured_amount.toFixed(2)}</td>
                        <td className="py-3 px-4"><PaymentStatusPill status={p.status} /></td>
                        <td className="py-3 px-4 text-gray-700 dark:text-gray-300">{p.plugin_name}</td>
                        <td className="py-3 px-4 text-xs text-gray-500 whitespace-nowrap">
                          {p.date ? new Date(p.date).toLocaleDateString('en-GB') : '—'}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            ) : (
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-gray-200 dark:border-gray-700 bg-gray-50/60 dark:bg-gray-900/40">
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Order Id</th>
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Name</th>
                    <th className="text-right py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Amount</th>
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Refund Type</th>
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Status</th>
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Plugin Name</th>
                    <th className="text-left py-3 px-4 font-semibold text-sky-700 dark:text-sky-300">Date</th>
                    <th className="text-center py-3 px-4 font-semibold text-sky-700 dark:text-sky-300 w-16">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {refundLoading ? (
                    Array.from({ length: 6 }).map((_, i) => <RowSkeleton key={i} cols={8} />)
                  ) : refundRows.length === 0 ? (
                    <tr>
                      <td colSpan={8} className="text-center py-12 text-gray-400">No refunds yet.</td>
                    </tr>
                  ) : (
                    refundRows.map((r) => (
                      <tr
                        key={r.id}
                        className="border-b border-gray-100 dark:border-gray-800 hover:bg-amber-50/40 dark:hover:bg-amber-900/10 transition"
                      >
                        <td className="py-3 px-4 font-mono text-xs text-gray-700 dark:text-gray-300 max-w-[180px] truncate" title={r.order_id}>{r.order_id}</td>
                        <td className="py-3 px-4 text-gray-900 dark:text-white">{r.name}</td>
                        <td className="py-3 px-4 text-right font-mono">${r.amount.toFixed(2)}</td>
                        <td className="py-3 px-4 text-gray-700 dark:text-gray-300">{r.refund_type}</td>
                        <td className="py-3 px-4"><StatusBadge status={r.status === 'Success' ? 'success' : r.status === 'Failed' ? 'failed' : 'pending'} /></td>
                        <td className="py-3 px-4 text-gray-700 dark:text-gray-300">{r.plugin_name}</td>
                        <td className="py-3 px-4 text-xs text-gray-500 whitespace-nowrap">
                          {r.date ? new Date(r.date).toLocaleDateString('en-GB') : '—'}
                        </td>
                        <td className="py-3 px-4 text-center">
                          <button
                            type="button"
                            className="p-1.5 rounded-lg text-sky-600 dark:text-sky-400 hover:bg-sky-50 dark:hover:bg-sky-900/30 transition"
                            title="View refund reason"
                            onClick={() => setRefundReasonModal(r)}
                          >
                            <Eye className="w-4 h-4" />
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            )}
          </div>
        </div>
      </div>

      {refundReasonModal && (
        <div className="fixed inset-0 bg-black/40 flex items-center justify-center p-4 z-50" onClick={() => setRefundReasonModal(null)}>
          <div
            className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl border border-gray-200 dark:border-gray-700 w-full max-w-md p-5 space-y-3"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-start justify-between">
              <h3 className="text-base font-semibold text-gray-900 dark:text-white">Refund details</h3>
              <button
                type="button"
                className="text-gray-400 hover:text-gray-700 dark:hover:text-gray-200"
                onClick={() => setRefundReasonModal(null)}
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <dl className="text-sm space-y-2">
              <div className="flex justify-between gap-4">
                <dt className="text-gray-500">Order Id</dt>
                <dd className="font-mono text-xs text-gray-900 dark:text-white truncate" title={refundReasonModal.order_id}>{refundReasonModal.order_id}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-gray-500">Customer</dt>
                <dd className="text-gray-900 dark:text-white">{refundReasonModal.name}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-gray-500">Amount</dt>
                <dd className="font-mono">${refundReasonModal.amount.toFixed(2)} {refundReasonModal.currency}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-gray-500">Type</dt>
                <dd>{refundReasonModal.refund_type}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-gray-500">Status</dt>
                <dd>{refundReasonModal.status}</dd>
              </div>
              <div className="pt-2 border-t border-gray-100 dark:border-gray-700">
                <p className="text-gray-500 mb-1">Reason</p>
                <p className="text-gray-900 dark:text-gray-100 break-words">
                  {refundReasonModal.reason || refundReasonModal.failure_reason || 'No reason recorded in Stripe.'}
                </p>
              </div>
            </dl>
          </div>
        </div>
      )}
    </div>
  );
}
