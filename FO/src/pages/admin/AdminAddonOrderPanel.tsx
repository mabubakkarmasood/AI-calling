import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { ArrowLeft, Layers, ReceiptText } from 'lucide-react';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import toast from 'react-hot-toast';

interface AddonOrderDetail {
  order_type: 'addon';
  tenant: { id: string; name: string };
  client: { first_name: string; last_name: string; display_name: string };
  order: {
    id: string;
    order_no: string;
    addon_name: string;
    addon_slug: string;
    feature_key: string;
    pack_quantity: number;
    credit_amount: number;
    unit: string;
    occurred_at: string | null;
    amount_usd: number | null;
    payment_status: string;
    stripe_session_id: string;
    status: string;
  };
}

export default function AdminAddonOrderPanel({
  addonOrderId,
  listPath,
}: {
  tenantId?: string;
  addonOrderId: string;
  listPath: string;
}) {
  const [data, setData] = useState<AddonOrderDetail | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    adminApi
      .getAddonOrderDetail(addonOrderId)
      .then((res) => setData(res.data as AddonOrderDetail))
      .catch(() => toast.error('Failed to load add-on order'))
      .finally(() => setLoading(false));
  }, [addonOrderId]);

  if (loading) {
    return (
      <div className="flex justify-center py-24">
        <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }

  if (!data) {
    return (
      <div className="p-8 text-center">
        <p className="text-gray-500">Add-on order not found.</p>
        <Link to={listPath} className="text-sm text-amber-600 hover:underline mt-2 inline-block">
          Back to orders
        </Link>
      </div>
    );
  }

  const { tenant, client, order } = data;
  const occurred = order.occurred_at ? new Date(order.occurred_at).toLocaleString() : '—';

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="flex items-center gap-3">
        <Link
          to={listPath}
          className="inline-flex items-center gap-1.5 text-sm text-gray-500 hover:text-gray-800 dark:hover:text-gray-200"
        >
          <ArrowLeft className="w-4 h-4" /> Back to orders
        </Link>
      </div>

      <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/40 p-6 shadow-sm space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <Layers className="w-5 h-5 text-amber-500" />
              <h1 className="text-xl font-bold text-gray-900 dark:text-white">Add-on order</h1>
              <span className="text-xs px-2 py-0.5 rounded-full bg-violet-100 dark:bg-violet-900/40 text-violet-700 dark:text-violet-300 font-medium">
                One-time add-on
              </span>
            </div>
            <p className="text-sm text-gray-500 mt-1">
              {client.display_name} · {tenant.name}
            </p>
          </div>
          <StatusBadge status={order.payment_status || 'Paid'} />
        </div>

        <p className="text-sm text-gray-600 dark:text-gray-400 bg-slate-50 dark:bg-gray-800/60 rounded-lg px-3 py-2 border border-gray-100 dark:border-gray-700">
          This is a <strong>one-time add-on purchase</strong>. Credits were added to the customer&apos;s add-on balance
          and appear under the active subscription in <strong>Usage log</strong>.
        </p>

        <div className="grid sm:grid-cols-2 gap-4 pt-2">
          <div>
            <p className="text-[10px] font-semibold uppercase text-gray-400">Add-on pack</p>
            <p className="font-semibold text-gray-900 dark:text-white mt-0.5">{order.addon_name}</p>
            <p className="text-xs text-gray-500 font-mono mt-0.5">{order.addon_slug}</p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-gray-400">Amount paid</p>
            <p className="font-semibold text-gray-900 dark:text-white mt-0.5">
              {order.amount_usd != null ? `$${Number(order.amount_usd).toFixed(2)}` : '—'}
            </p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-gray-400">Credits granted</p>
            <p className="font-semibold text-emerald-700 dark:text-emerald-300 mt-0.5">
              +{order.credit_amount.toLocaleString()} {order.unit}
            </p>
            {order.pack_quantity > 0 && order.pack_quantity !== order.credit_amount && (
              <p className="text-xs text-gray-500">Pack size: {order.pack_quantity.toLocaleString()}</p>
            )}
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-gray-400">Module</p>
            <p className="text-sm text-gray-700 dark:text-gray-300 mt-0.5 font-mono">{order.feature_key}</p>
          </div>
          <div>
            <p className="text-[10px] font-semibold uppercase text-gray-400">Date</p>
            <p className="text-sm text-gray-700 dark:text-gray-300 mt-0.5">{occurred}</p>
          </div>
          <div className="sm:col-span-2">
            <p className="text-[10px] font-semibold uppercase text-gray-400 flex items-center gap-1">
              <ReceiptText className="w-3 h-3" /> Stripe session
            </p>
            <p className="text-xs font-mono text-gray-600 dark:text-gray-400 mt-0.5 break-all">{order.stripe_session_id}</p>
          </div>
        </div>
      </div>
    </div>
  );
}
