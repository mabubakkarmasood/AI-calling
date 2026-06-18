import { Loader2, X } from 'lucide-react';
import {
  catalogLabel,
  limitUsedMetrics,
  mergeBuilderLinesForDisplay,
  type BuilderLineSnap,
  type CurrentUsageRow,
} from '../../pages/admin/adminPlanUsageHelpers';

export interface TenantOrderDetail {
  client?: { display_name?: string };
  order: {
    order_no?: string;
    package_name?: string;
    occurred_at?: string | null;
    amount_usd?: number | null;
    payment_status?: string;
    package_status?: string;
    ended_at?: string | null;
  };
  pricing_at_purchase?: {
    billing_period_months?: number | null;
    effective_price_monthly?: number | null;
  };
  plan?: {
    features?: string[];
    feature_limits?: Record<string, { value: number; unit: string }>;
    max_calls_per_month?: number;
    max_documents?: number;
    builder_line_items?: BuilderLineSnap[];
  };
  purchased?: {
    builder_line_items?: BuilderLineSnap[];
    feature_limits?: Record<string, { value: number; unit: string }>;
  };
  current_usage: CurrentUsageRow;
}

interface OrderDetailModalProps {
  open: boolean;
  loading: boolean;
  detail: TenantOrderDetail | null;
  onClose: () => void;
}

function fmtDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

function statusBadge(status: string | undefined) {
  const s = (status || '').toLowerCase();
  if (s === 'active') {
    return (
      <span className="inline-flex px-2 py-0.5 rounded-full text-xs font-medium bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300">
        Active
      </span>
    );
  }
  if (s === 'suspended') {
    return (
      <span className="inline-flex px-2 py-0.5 rounded-full text-xs font-medium bg-gray-200 text-gray-700 dark:bg-gray-700 dark:text-gray-300">
        Suspended
      </span>
    );
  }
  return <span className="text-xs text-gray-400">—</span>;
}

export default function OrderDetailModal({ open, loading, detail, onClose }: OrderDetailModalProps) {
  if (!open) return null;

  const plan = detail?.plan || {};
  const purchased = detail?.purchased || {};
  const featureLimits = purchased.feature_limits || plan.feature_limits || {};
  const features = plan.features || [];
  const purchasedLines = mergeBuilderLinesForDisplay(
    (purchased.builder_line_items || plan.builder_line_items || []) as BuilderLineSnap[],
    [],
  );
  const planCap = {
    max_calls_per_month: plan.max_calls_per_month ?? 0,
    max_documents: plan.max_documents ?? 0,
  };
  const cu = detail?.current_usage;

  return (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4 bg-black/50" onClick={onClose}>
      <div
        className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl max-w-3xl w-full border border-gray-200 dark:border-gray-700 max-h-[90vh] flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-800 flex justify-between items-start gap-3 shrink-0">
          <div>
            <h2 className="font-semibold text-gray-900 dark:text-white">Order details</h2>
            {detail?.order?.package_name && (
              <p className="text-sm text-gray-500 mt-0.5">{detail.order.package_name}</p>
            )}
          </div>
          <button type="button" onClick={onClose} className="p-1 text-gray-400 hover:text-gray-700 dark:hover:text-gray-200">
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="overflow-auto p-5 flex-1 min-h-0 space-y-5">
          {loading && (
            <div className="flex justify-center py-12">
              <Loader2 className="w-8 h-8 animate-spin text-primary-600" />
            </div>
          )}
          {!loading && detail && (
            <>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-3 text-sm">
                <div>
                  <p className="text-xs text-gray-500">Order #</p>
                  <p className="font-medium text-gray-900 dark:text-white">{detail.order.order_no || '—'}</p>
                </div>
                <div>
                  <p className="text-xs text-gray-500">Date</p>
                  <p className="font-medium text-gray-900 dark:text-white">{fmtDate(detail.order.occurred_at)}</p>
                </div>
                <div>
                  <p className="text-xs text-gray-500">Amount</p>
                  <p className="font-medium text-gray-900 dark:text-white">
                    {detail.order.amount_usd != null ? `$${detail.order.amount_usd.toFixed(2)}` : '—'}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-gray-500">Payment</p>
                  <p className="font-medium capitalize text-gray-900 dark:text-white">
                    {detail.order.payment_status || '—'}
                  </p>
                </div>
                <div>
                  <p className="text-xs text-gray-500">Package status</p>
                  <div className="mt-0.5">{statusBadge(detail.order.package_status)}</div>
                </div>
                {detail.client?.display_name && (
                  <div>
                    <p className="text-xs text-gray-500">Client</p>
                    <p className="font-medium text-gray-900 dark:text-white">{detail.client.display_name}</p>
                  </div>
                )}
              </div>

              {cu && features.length > 0 && (
                <div>
                  <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-2">Features &amp; usage</h3>
                  <div className="overflow-x-auto rounded-xl border border-gray-200 dark:border-gray-700">
                    <table className="min-w-full text-sm">
                      <thead className="bg-gray-50 dark:bg-gray-800/80 text-left text-xs uppercase text-gray-500">
                        <tr>
                          <th className="px-3 py-2">Feature</th>
                          <th className="px-3 py-2">Limit</th>
                          <th className="px-3 py-2">Used</th>
                          <th className="px-3 py-2">Remaining</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                        {features.map((fk) => {
                          const m = limitUsedMetrics(fk, featureLimits, purchasedLines, cu, planCap);
                          if (m.limitNum <= 0 && m.usedNum == null) return null;
                          return (
                            <tr key={fk}>
                              <td className="px-3 py-2 font-medium text-gray-900 dark:text-white">{catalogLabel(fk)}</td>
                              <td className="px-3 py-2 text-gray-600 dark:text-gray-300">{m.limit}</td>
                              <td className="px-3 py-2 text-gray-600 dark:text-gray-300">{m.used}</td>
                              <td className="px-3 py-2 text-gray-600 dark:text-gray-300">{m.remaining}</td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </>
          )}
        </div>

        <div className="px-5 py-4 border-t border-gray-100 dark:border-gray-800 flex justify-end shrink-0">
          <button type="button" className="btn-secondary" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  );
}
