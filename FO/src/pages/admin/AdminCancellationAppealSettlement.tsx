import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import { ArrowLeft, Loader2, RefreshCw } from 'lucide-react';
import { adminApi } from '../../services/api';
import { buildUsageLogPurchaseSummaryStrip } from './adminPlanUsageHelpers';
import { UsageLogFrozenEconomicsPanel } from './UsageLogFrozenEconomicsPanel';

type AppealSummary = {
  id: string;
  tenant_id: string;
  tenant_name: string | null;
  user_email: string | null;
  reason: string;
  status: string;
  stripe_refund_id: string | null;
  stripe_charge_id: string | null;
  refund_amount_cents: number | null;
  settlement_accepted_at: string | null;
  funds_released_at: string | null;
  access_revoked_at: string | null;
  decided_at: string | null;
  subscription_plan: string | null;
  plan_name?: string | null;
};

type UsageLogMirrorPayload = {
  error?: string;
  purchased_snapshot?: Record<string, unknown> | null;
  pricing_at_purchase?: {
    list_price_monthly?: number | null;
    effective_price_monthly?: number | null;
    billing_period_months?: number | null;
    currency?: string | null;
  } | null;
  invoice_amount_usd?: number | null;
  invoice_currency?: string | null;
  sum_used_cents_est?: number | null;
  sum_remaining_cents_est?: number | null;
  economics_note?: string | null;
};

type SettlementPayload = {
  status: string;
  settlement_accepted_at: string | null;
  funds_released_at: string | null;
  access_revoked_at: string | null;
  stripe_refund_id: string | null;
  stripe_charge_id: string | null;
  refund_amount_cents: number | null;
  settlement_remaining_snapshot: Record<string, unknown> | null;
  remaining_refundable_cents: number;
  latest_invoice_amount_paid_cents?: number | null;
  usage_log_mirror?: UsageLogMirrorPayload | null;
};

function formatMoney(cents: number) {
  return (cents / 100).toLocaleString(undefined, { style: 'currency', currency: 'USD' });
}

/** USD string like "300.98" → cents; empty → undefined (full refund). */
function parseRefundUsdToCents(raw: string): { cents?: number; error?: string } {
  const t = raw.trim().replace(/,/g, '');
  if (!t) return {};
  const n = Number(t);
  if (!Number.isFinite(n) || n < 0) {
    return { error: 'Enter a valid dollar amount (e.g. 300.98) or leave empty for a full refund.' };
  }
  const cents = Math.round(n * 100);
  if (cents < 1) {
    return { error: 'Partial refund must be at least $0.01, or leave empty for a full refund.' };
  }
  return { cents };
}

export default function AdminCancellationAppealSettlement() {
  const { appealId } = useParams<{ appealId: string }>();
  const navigate = useNavigate();
  const [appeal, setAppeal] = useState<AppealSummary | null>(null);
  const [settlement, setSettlement] = useState<SettlementPayload | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [refundAmountUsd, setRefundAmountUsd] = useState('');
  const [confirmRevoke, setConfirmRevoke] = useState(false);

  const load = useCallback(async () => {
    if (!appealId) return;
    setLoading(true);
    try {
      const { data } = await adminApi.getCancellationAppealSettlement(appealId);
      setAppeal(data?.appeal ?? null);
      setSettlement(data?.settlement ?? null);
    } catch (e: unknown) {
      const d = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Failed to load settlement');
      setAppeal(null);
      setSettlement(null);
    } finally {
      setLoading(false);
    }
  }, [appealId]);

  useEffect(() => {
    void load();
  }, [load]);

  const usageMirror = settlement?.usage_log_mirror;
  const purchaseSummaryFromMirror = useMemo(() => {
    if (!usageMirror || typeof usageMirror !== 'object' || usageMirror.error) return null;
    const ps = usageMirror.purchased_snapshot;
    const pr = usageMirror.pricing_at_purchase;
    return buildUsageLogPurchaseSummaryStrip(
      ps && typeof ps === 'object' ? ps : null,
      pr && typeof pr === 'object'
        ? {
            list_price_monthly: pr.list_price_monthly,
            effective_price_monthly: pr.effective_price_monthly,
            billing_period_months: pr.billing_period_months,
            currency: pr.currency,
          }
        : null,
      usageMirror.invoice_amount_usd ?? undefined,
      usageMirror.invoice_currency || 'USD',
    );
  }, [usageMirror]);

  const completeFundsNoRefund = async () => {
    if (!appealId) return;
    setBusy(true);
    try {
      const { data } = await adminApi.completeCancellationAppealFundsNoRefund(appealId);
      setAppeal(data?.appeal ?? null);
      toast.success('Section 2 complete — no refund issued');
      await load();
    } catch (e: unknown) {
      const d = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Could not complete section 2');
    } finally {
      setBusy(false);
    }
  };

  const issueRefund = async () => {
    if (!appealId) return;
    const cap = settlement?.remaining_refundable_cents ?? 0;
    if (cap <= 0) {
      toast.error('Nothing refundable in Stripe — use “Complete section 2 (no refund)” instead.');
      return;
    }
    setBusy(true);
    try {
      const raw = refundAmountUsd.trim();
      const parsed = parseRefundUsdToCents(raw);
      if (parsed.error) {
        toast.error(parsed.error);
        setBusy(false);
        return;
      }
      const cents = parsed.cents;
      if (cents !== undefined && cents > cap) {
        toast.error(`Refund cannot exceed remaining refundable (${formatMoney(cap)}).`);
        setBusy(false);
        return;
      }
      const { data } = await adminApi.releaseCancellationAppealFunds(appealId, cents);
      setAppeal(data?.appeal ?? null);
      toast.success('Stripe refund issued — section 2 complete');
      await load();
    } catch (e: unknown) {
      const d = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Refund failed');
    } finally {
      setBusy(false);
    }
  };

  const revokeAccess = async () => {
    if (!appealId || !confirmRevoke) return;
    setBusy(true);
    try {
      const { data } = await adminApi.revokeCancellationAppealAccess(appealId);
      setAppeal(data?.appeal ?? null);
      toast.success('Access revoked and subscription aligned');
      await load();
    } catch (e: unknown) {
      const d = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Revoke access failed');
    } finally {
      setBusy(false);
    }
  };

  if (!appealId) {
    return (
      <div className="w-full min-w-0 space-y-4">
        <p className="text-gray-600">Missing appeal id.</p>
        <Link to="/admin/cancellations" className="text-primary-600 mt-2 inline-block">
          Back to cancellations
        </Link>
      </div>
    );
  }

  const fundsDone = Boolean(appeal?.funds_released_at);
  const accessDone = Boolean(appeal?.access_revoked_at);
  const remaining = settlement?.remaining_refundable_cents ?? 0;
  const snap = settlement?.settlement_remaining_snapshot;
  const invPaid =
    typeof snap?.latest_invoice_amount_paid_cents === 'number'
      ? snap.latest_invoice_amount_paid_cents
      : settlement?.latest_invoice_amount_paid_cents ?? null;

  return (
    <div className="w-full min-w-0 space-y-8">
      <div className="flex flex-wrap items-center gap-4">
        <button
          type="button"
          onClick={() => navigate('/admin/cancellations')}
          className="btn-secondary flex items-center gap-2 text-sm"
        >
          <ArrowLeft className="w-4 h-4" /> Cancellations
        </button>
        <button type="button" onClick={() => void load()} disabled={loading || busy} className="btn-secondary flex items-center gap-2 text-sm">
          <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      {loading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="w-8 h-8 animate-spin text-primary-600" />
        </div>
      ) : !appeal || !settlement ? (
        <p className="text-gray-600">Could not load this settlement. It may not be in settlement yet.</p>
      ) : (
        <>
          <div>
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Appeal settlement</h1>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 font-mono">{appeal.id}</p>
            <p className="text-sm mt-2">
              <span className="text-gray-500">Tenant:</span>{' '}
              <span className="font-medium text-gray-900 dark:text-white">{appeal.tenant_name || appeal.tenant_id}</span>
              {appeal.user_email && (
                <>
                  {' '}
                  <span className="text-gray-500">·</span> {appeal.user_email}
                </>
              )}
              {(appeal.plan_name || appeal.subscription_plan) && (
                <>
                  {' '}
                  <span className="text-gray-500">·</span>{' '}
                  <span className="font-medium">Plan cancelled: {appeal.plan_name || appeal.subscription_plan}</span>
                </>
              )}
            </p>
            <div className="mt-3">
              <p className="text-xs font-semibold text-gray-500 uppercase">Reason</p>
              <p className="text-sm text-gray-800 dark:text-gray-200 whitespace-pre-wrap mt-1">{appeal.reason}</p>
            </div>
          </div>

          <section className="rounded-xl border border-gray-200 dark:border-gray-700 p-5 space-y-4 bg-white dark:bg-gray-800/40">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">1. Remaining funds</h2>
            <div className="space-y-3">
              <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-200">Stripe (refund ceiling)</h3>
              <p className="text-sm text-gray-600 dark:text-gray-300">
                Latest paid invoice charge balance in Stripe — this is the hard limit for refunds in section 2.
              </p>
              <ul className="text-sm space-y-1 text-gray-800 dark:text-gray-200">
                <li>
                  <span className="text-gray-500">Remaining refundable (Stripe):</span>{' '}
                  <strong>{formatMoney(remaining)}</strong>
                </li>
                {invPaid != null && (
                  <li>
                    <span className="text-gray-500">Latest paid invoice (amount_paid):</span>{' '}
                    {formatMoney(invPaid)}
                  </li>
                )}
                {typeof snap?.stripe_charge_id === 'string' && (
                  <li>
                    <span className="text-gray-500">Charge:</span> <code className="text-xs">{snap.stripe_charge_id}</code>
                  </li>
                )}
              </ul>
            </div>

            {usageMirror && typeof usageMirror === 'object' && usageMirror.error ? (
              <p className="text-xs text-amber-800 dark:text-amber-200">
                Usage log mirror could not be loaded: {String(usageMirror.error)}
              </p>
            ) : null}

            {usageMirror && !usageMirror.error ? (
              <UsageLogFrozenEconomicsPanel
                purchaseSummary={purchaseSummaryFromMirror}
                sumUsedCentsEst={usageMirror.sum_used_cents_est}
                sumRemainingCentsEst={usageMirror.sum_remaining_cents_est}
              />
            ) : null}

            {usageMirror && !usageMirror.error && usageMirror.economics_note ? (
              <p className="text-[11px] text-gray-500 dark:text-gray-400 leading-relaxed">{usageMirror.economics_note}</p>
            ) : null}
          </section>

          <section className="rounded-xl border border-gray-200 dark:border-gray-700 p-5 space-y-3 bg-white dark:bg-gray-800/40">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">2. Release funds</h2>
            <p className="text-sm text-gray-600 dark:text-gray-300">
              Use <strong>Complete section 2 (no refund)</strong> when you are not refunding through Stripe here. Use{' '}
              <strong>Issue refund</strong> only when you want money returned — leave the amount empty for a full refund, or
              enter a partial amount in <strong>USD</strong> (e.g. <span className="font-mono">300.98</span>).
            </p>
            {fundsDone ? (
              <p className="text-sm text-emerald-700 dark:text-emerald-300">
                Completed
                {appeal.stripe_refund_id
                  ? ` — refund ${appeal.stripe_refund_id}${appeal.refund_amount_cents != null ? ` — ${formatMoney(appeal.refund_amount_cents)} recorded` : ''}.`
                  : ' — no refund issued (section 2 marked complete).'}
              </p>
            ) : (
              <div className="flex flex-col gap-4">
                {remaining > 0 ? (
                  <div className="w-full max-w-xl space-y-1">
                    <label htmlFor="refund-usd" className="text-xs font-medium text-gray-600 dark:text-gray-300">
                      Refund amount (USD) — optional for partial refund
                    </label>
                    <input
                      id="refund-usd"
                      type="text"
                      inputMode="decimal"
                      autoComplete="off"
                      value={refundAmountUsd}
                      onChange={(e) => setRefundAmountUsd(e.target.value)}
                      placeholder="Leave empty for full refund"
                      className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 px-3 py-2 text-sm font-mono tabular-nums"
                      disabled={busy}
                    />
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      Max refundable: {formatMoney(remaining)}
                    </p>
                  </div>
                ) : (
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Nothing refundable in Stripe for this charge — complete section 2 with no refund.
                  </p>
                )}
                <div className="flex flex-col gap-2 sm:flex-row sm:flex-wrap">
                  <button
                    type="button"
                    onClick={() => void completeFundsNoRefund()}
                    disabled={busy}
                    className="btn-secondary shrink-0 w-full sm:w-auto"
                  >
                    Complete section 2 (no refund)
                  </button>
                  {remaining > 0 ? (
                    <button
                      type="button"
                      onClick={() => void issueRefund()}
                      disabled={busy}
                      className="btn-primary shrink-0 w-full sm:w-auto"
                    >
                      Issue refund &amp; complete section 2
                    </button>
                  ) : null}
                </div>
              </div>
            )}
          </section>

          <section className="rounded-xl border border-gray-200 dark:border-gray-700 p-5 space-y-3 bg-white dark:bg-gray-800/40">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">3. Cancel access</h2>
            <p className="text-sm text-gray-600 dark:text-gray-300">
              Cancels the Stripe subscription if still active, turns off <strong>all app services</strong> (calls, campaigns,
              leads, integrations, etc.), and marks the appeal accepted. On their next login the customer sees the{' '}
              <strong>packages page only</strong> — not the dashboard — until they subscribe again. You can complete this
              without section 2 if you are refunding separately in Stripe.
            </p>
            {accessDone ? (
              <p className="text-sm text-emerald-700 dark:text-emerald-300">
                Completed — all services cut off. Customer will see packages only on next login (or immediately if already
                logged in).
              </p>
            ) : (
              <>
                <label className="flex items-center gap-2 text-sm text-gray-800 dark:text-gray-200">
                  <input
                    type="checkbox"
                    checked={confirmRevoke}
                    onChange={(e) => setConfirmRevoke(e.target.checked)}
                    disabled={busy}
                  />
                  I confirm revoking app access and cancelling the subscription for this tenant.
                </label>
                <button
                  type="button"
                  onClick={() => void revokeAccess()}
                  disabled={busy || !confirmRevoke}
                  className="btn-secondary border-red-300 text-red-800 dark:text-red-200"
                >
                  Revoke access &amp; finalize appeal
                </button>
              </>
            )}
          </section>
        </>
      )}
    </div>
  );
}
