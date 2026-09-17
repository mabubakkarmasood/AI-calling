import { Link } from 'react-router-dom';
import { Layers, PauseCircle } from 'lucide-react';

export interface AddonPurchaseRow {
  id: string;
  addon_name: string;
  addon_slug: string;
  feature_key: string;
  credit_amount: number;
  unit?: string;
  amount_usd?: number | null;
  occurred_at?: string | null;
  stripe_session_id?: string | null;
  entitlement_id?: string | null;
}

export interface AddonModuleRow {
  feature_key: string;
  label: string;
  unit: string;
  purchased_total: number;
  balance_remaining: number;
  used: number;
  usage_events?: number;
  purchases?: AddonPurchaseRow[];
}

export interface AddonUsagePanel {
  entitlement_id?: string | null;
  stripe_subscription_id?: string | null;
  subscription_active?: boolean;
  addons_paused?: boolean;
  consumption_order?: string;
  purchases: AddonPurchaseRow[];
  modules: AddonModuleRow[];
}

function fmtNum(n: number | undefined | null): string {
  if (n == null || Number.isNaN(n)) return '—';
  return Number(n).toLocaleString();
}

export function UsageLogAddonSection({
  addonUsage,
  orderLinkTo,
}: {
  addonUsage: AddonUsagePanel | null | undefined;
  /** Build link for purchase row; defaults to admin order detail. Pass `null` to hide column. */
  orderLinkTo?: ((purchaseId: string) => string) | null;
}) {
  if (!addonUsage) return null;

  const purchases = Array.isArray(addonUsage.purchases) ? addonUsage.purchases : [];
  const modules = Array.isArray(addonUsage.modules) ? addonUsage.modules : [];
  const hasContent = purchases.length > 0 || modules.length > 0;

  if (!hasContent) return null;

  const paused = Boolean(addonUsage.addons_paused);
  const resolveOrderLink =
    orderLinkTo === null
      ? null
      : orderLinkTo ?? ((id: string) => `/admin/billing/subscriptions?addon_order=${id}`);

  return (
    <div className="rounded-2xl border border-violet-200/80 dark:border-violet-800/60 bg-white dark:bg-gray-800/50 shadow-md overflow-hidden ring-1 ring-violet-500/[0.06] dark:ring-violet-400/[0.08]">
      <div className="border-b border-violet-100 dark:border-violet-900/40 px-5 py-4 bg-violet-50/70 dark:bg-violet-950/25 flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
            <Layers className="w-4 h-4 text-violet-500" />
            Add-on credits (this subscription)
          </h3>
          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
            Package allowance is consumed first, then add-on balance. Add-on usage is tracked on this subscription
            entitlement — not as separate usage log orders.
          </p>
        </div>
        {paused ? (
          <span className="inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full bg-amber-100 dark:bg-amber-900/40 text-amber-800 dark:text-amber-200">
            <PauseCircle className="w-3.5 h-3.5" />
            Add-ons paused
          </span>
        ) : (
          <span className="inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full bg-emerald-100 dark:bg-emerald-900/40 text-emerald-800 dark:text-emerald-200">
            Active
          </span>
        )}
      </div>

      {paused && (
        <p className="text-xs text-amber-800 dark:text-amber-200 bg-amber-50/80 dark:bg-amber-950/30 px-5 py-2.5 border-b border-amber-100 dark:border-amber-900/40">
          Subscription is inactive or cancelled — add-on balances are kept but cannot be used until the customer renews
          their package.
        </p>
      )}

      {modules.length > 0 && (
        <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-700/80">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400 mb-3">Usage by module</p>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[480px] border-collapse text-sm">
              <thead>
                <tr className="bg-slate-50 dark:bg-gray-900/50">
                  <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-500 border border-gray-200 dark:border-gray-600">
                    Module
                  </th>
                  <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase text-gray-500 border border-gray-200 dark:border-gray-600">
                    Purchased
                  </th>
                  <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase text-gray-500 border border-gray-200 dark:border-gray-600">
                    Used (add-on)
                  </th>
                  <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase text-gray-500 border border-gray-200 dark:border-gray-600">
                    Remaining
                  </th>
                </tr>
              </thead>
              <tbody>
                {modules.map((m, i) => (
                  <tr
                    key={m.feature_key}
                    className={
                      i % 2 === 0
                        ? 'bg-white dark:bg-gray-800/30'
                        : 'bg-slate-50/70 dark:bg-gray-800/50'
                    }
                  >
                    <td className="px-3 py-2 border border-gray-200/80 dark:border-gray-600">
                      <p className="font-medium text-gray-900 dark:text-white text-sm">{m.label}</p>
                      <p className="text-[10px] font-mono text-gray-400">{m.feature_key}</p>
                    </td>
                    <td className="px-3 py-2 text-right font-mono tabular-nums border border-gray-200/80 dark:border-gray-600">
                      {fmtNum(m.purchased_total)} {m.unit}
                    </td>
                    <td className="px-3 py-2 text-right font-mono tabular-nums text-violet-700 dark:text-violet-300 border border-gray-200/80 dark:border-gray-600">
                      {fmtNum(m.used)} {m.unit}
                    </td>
                    <td className="px-3 py-2 text-right font-mono tabular-nums text-emerald-700 dark:text-emerald-300 border border-gray-200/80 dark:border-gray-600">
                      {fmtNum(m.balance_remaining)} {m.unit}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {purchases.length > 0 && (
        <div className="px-5 py-4">
          <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400 mb-3">Add-on purchases</p>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[520px] border-collapse text-sm">
              <thead>
                <tr className="bg-slate-50 dark:bg-gray-900/50">
                  <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-500 border border-gray-200 dark:border-gray-600">
                    Pack
                  </th>
                  <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase text-gray-500 border border-gray-200 dark:border-gray-600">
                    Credits
                  </th>
                  <th className="px-3 py-2 text-right text-[11px] font-semibold uppercase text-gray-500 border border-gray-200 dark:border-gray-600">
                    Paid
                  </th>
                  <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-500 border border-gray-200 dark:border-gray-600">
                    Date
                  </th>
                  {resolveOrderLink && (
                    <th className="px-3 py-2 text-left text-[11px] font-semibold uppercase text-gray-500 border border-gray-200 dark:border-gray-600">
                      Order
                    </th>
                  )}
                </tr>
              </thead>
              <tbody>
                {purchases.map((p, i) => (
                  <tr
                    key={p.id}
                    className={
                      i % 2 === 0
                        ? 'bg-white dark:bg-gray-800/30'
                        : 'bg-slate-50/70 dark:bg-gray-800/50'
                    }
                  >
                    <td className="px-3 py-2 border border-gray-200/80 dark:border-gray-600">
                      <p className="font-medium text-gray-900 dark:text-white">{p.addon_name}</p>
                      <p className="text-[10px] font-mono text-gray-400">{p.addon_slug}</p>
                    </td>
                    <td className="px-3 py-2 text-right font-mono tabular-nums border border-gray-200/80 dark:border-gray-600">
                      +{fmtNum(p.credit_amount)} {p.unit || 'units'}
                    </td>
                    <td className="px-3 py-2 text-right font-mono tabular-nums border border-gray-200/80 dark:border-gray-600">
                      {p.amount_usd != null ? `$${Number(p.amount_usd).toFixed(2)}` : '—'}
                    </td>
                    <td className="px-3 py-2 text-xs text-gray-600 dark:text-gray-300 border border-gray-200/80 dark:border-gray-600">
                      {p.occurred_at ? new Date(p.occurred_at).toLocaleString() : '—'}
                    </td>
                    {resolveOrderLink && (
                      <td className="px-3 py-2 border border-gray-200/80 dark:border-gray-600">
                        <Link
                          to={resolveOrderLink(p.id)}
                          className="text-xs text-violet-600 dark:text-violet-400 hover:underline font-mono"
                        >
                          View order
                        </Link>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}
