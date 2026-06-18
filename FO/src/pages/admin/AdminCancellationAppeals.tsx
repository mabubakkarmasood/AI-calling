import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { MessageCircle, Check, X, Loader2, RefreshCw, ExternalLink } from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';

type AppealRow = {
  id: string;
  tenant_id: string;
  tenant_name: string | null;
  user_email: string | null;
  reason: string;
  status: string;
  admin_note: string | null;
  decided_at: string | null;
  stripe_refund_id: string | null;
  stripe_charge_id: string | null;
  refund_amount_cents: number | null;
  settlement_accepted_at: string | null;
  funds_released_at: string | null;
  access_revoked_at: string | null;
  created_at: string | null;
  subscription_plan: string | null;
  plan_name?: string | null;
};

type Msg = {
  id: string;
  from_admin: boolean;
  body: string;
  created_at: string | null;
};

export default function AdminCancellationAppeals() {
  const navigate = useNavigate();
  const [appeals, setAppeals] = useState<AppealRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [filter, setFilter] = useState<string>('');
  const [sel, setSel] = useState<AppealRow | null>(null);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [msgBody, setMsgBody] = useState('');
  const [rejectNote, setRejectNote] = useState('');
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await adminApi.listCancellationAppeals(filter || undefined);
      setAppeals(data?.appeals || []);
    } catch {
      toast.error('Failed to load appeals');
    } finally {
      setLoading(false);
    }
  }, [filter]);

  useEffect(() => {
    void load();
  }, [load]);

  const openDetail = async (a: AppealRow) => {
    setSel(a);
    setMsgBody('');
    setRejectNote('');
    try {
      const { data } = await adminApi.getCancellationAppealDetail(a.id);
      setMsgs(data?.messages || []);
      if (data?.appeal) setSel(data.appeal as AppealRow);
    } catch {
      toast.error('Failed to load messages');
      setMsgs([]);
    }
  };

  const sendAdminMsg = async () => {
    if (!sel || !msgBody.trim()) return;
    setBusy(true);
    try {
      await adminApi.postCancellationAppealMessage(sel.id, msgBody.trim());
      setMsgBody('');
      const { data } = await adminApi.getCancellationAppealDetail(sel.id);
      setMsgs(data?.messages || []);
    } catch (e: unknown) {
      const d = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Failed to send');
    } finally {
      setBusy(false);
    }
  };

  const reject = async () => {
    if (!sel) return;
    setBusy(true);
    try {
      await adminApi.rejectCancellationAppeal(sel.id, rejectNote.trim() || undefined);
      toast.success('Appeal rejected');
      setSel(null);
      void load();
    } catch (e: unknown) {
      const d = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Reject failed');
    } finally {
      setBusy(false);
    }
  };

  const acceptContinue = async () => {
    if (!sel) return;
    setBusy(true);
    try {
      await adminApi.acceptCancellationAppealContinue(sel.id);
      toast.success('Opening settlement — refund and access are on the next page');
      const id = sel.id;
      setSel(null);
      void load();
      navigate(`/admin/cancellations/${id}/settlement`);
    } catch (e: unknown) {
      const d = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Could not start settlement');
    } finally {
      setBusy(false);
    }
  };

  const statusBadgeClass = (status: string) => {
    if (status === 'pending')
      return 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200';
    if (status === 'settlement')
      return 'bg-violet-100 text-violet-800 dark:bg-violet-900/40 dark:text-violet-200';
    if (status === 'accepted')
      return 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200';
    return 'bg-gray-200 text-gray-700 dark:bg-gray-700 dark:text-gray-200';
  };

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Cancellations</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Review appeals and chat with the customer. Accepting continues to a settlement page: remaining funds, Stripe refund,
            then revoke access.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <select
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            className="rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 px-3 py-2 text-sm"
          >
            <option value="">All statuses</option>
            <option value="pending">Pending</option>
            <option value="settlement">Settlement</option>
            <option value="accepted">Accepted</option>
            <option value="rejected">Rejected</option>
          </select>
          <button type="button" onClick={() => void load()} className="btn-secondary flex items-center gap-2">
            <RefreshCw className="w-4 h-4" /> Refresh
          </button>
        </div>
      </div>

      {loading ? (
        <div className="flex justify-center py-20">
          <Loader2 className="w-8 h-8 animate-spin text-primary-600" />
        </div>
      ) : (
        <div className="rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden bg-white dark:bg-gray-800/50">
          <table className="w-full text-left text-sm">
            <thead className="bg-gray-50 dark:bg-gray-900/50 text-xs uppercase text-gray-500">
              <tr>
                <th className="px-4 py-3">Tenant</th>
                <th className="px-4 py-3">User</th>
                <th className="px-4 py-3">Plan</th>
                <th className="px-4 py-3">Status</th>
                <th className="px-4 py-3">Created</th>
                <th className="px-4 py-3 w-40" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
              {appeals.map((a) => (
                <tr key={a.id} className="hover:bg-gray-50/80 dark:hover:bg-gray-900/30">
                  <td className="px-4 py-3 font-medium text-gray-900 dark:text-white">{a.tenant_name || a.tenant_id}</td>
                  <td className="px-4 py-3 text-gray-600 dark:text-gray-300">{a.user_email || '—'}</td>
                  <td className="px-4 py-3">{a.plan_name || a.subscription_plan || '—'}</td>
                  <td className="px-4 py-3">
                    <span className={`inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ${statusBadgeClass(a.status)}`}>
                      {a.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-gray-500 text-xs">
                    {a.created_at ? new Date(a.created_at).toLocaleString() : '—'}
                  </td>
                  <td className="px-4 py-3 space-x-2">
                    <button
                      type="button"
                      onClick={() => void openDetail(a)}
                      className="text-primary-600 hover:underline inline-flex items-center gap-1 text-xs font-medium"
                    >
                      <MessageCircle className="w-4 h-4" /> Open
                    </button>
                    {a.status === 'settlement' && (
                      <Link
                        to={`/admin/cancellations/${a.id}/settlement`}
                        className="text-violet-600 hover:underline inline-flex items-center gap-1 text-xs font-medium"
                      >
                        <ExternalLink className="w-4 h-4" /> Settlement
                      </Link>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {appeals.length === 0 && <p className="p-8 text-center text-gray-500">No appeals yet.</p>}
        </div>
      )}

      {sel && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50"
          onClick={() => !busy && setSel(null)}
        >
          <div
            className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto p-6 space-y-4"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex justify-between items-start gap-4">
              <div>
                <h2 className="text-lg font-bold text-gray-900 dark:text-white">Appeal detail</h2>
                <p className="text-xs text-gray-500 mt-1 font-mono">{sel.id}</p>
              </div>
              <button type="button" className="text-gray-500 hover:text-gray-800" onClick={() => !busy && setSel(null)}>
                ✕
              </button>
            </div>
            <div>
              <p className="text-xs font-semibold text-gray-500 uppercase">Reason</p>
              <p className="text-sm text-gray-800 dark:text-gray-200 whitespace-pre-wrap mt-1">{sel.reason}</p>
            </div>
            {sel.admin_note && (
              <div>
                <p className="text-xs font-semibold text-gray-500 uppercase">Admin note</p>
                <p className="text-sm text-gray-800 dark:text-gray-200 mt-1">{sel.admin_note}</p>
              </div>
            )}

            <div className="border border-gray-200 dark:border-gray-700 rounded-xl p-3 max-h-56 overflow-y-auto space-y-2">
              {msgs.map((m) => (
                <div key={m.id} className={`text-sm ${m.from_admin ? 'text-right' : 'text-left'}`}>
                  <span
                    className={`inline-block rounded-lg px-3 py-2 max-w-[85%] ${
                      m.from_admin ? 'bg-primary-100 dark:bg-primary-900/40 text-gray-900' : 'bg-gray-100 dark:bg-gray-800 text-gray-900'
                    }`}
                  >
                    {m.body}
                  </span>
                  <p className="text-[10px] text-gray-400 mt-0.5">{m.created_at ? new Date(m.created_at).toLocaleString() : ''}</p>
                </div>
              ))}
            </div>
            <div className="flex gap-2">
              <input
                type="text"
                value={msgBody}
                onChange={(e) => setMsgBody(e.target.value)}
                placeholder="Write a message to the customer…"
                className="flex-1 rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 px-3 py-2 text-sm"
                disabled={busy}
              />
              <button type="button" onClick={() => void sendAdminMsg()} disabled={busy || !msgBody.trim()} className="btn-primary">
                Send
              </button>
            </div>

            {sel.status === 'settlement' && (
              <div className="border-t border-gray-200 dark:border-gray-700 pt-4 space-y-3">
                <p className="text-sm text-gray-600 dark:text-gray-300">
                  This appeal is in settlement. Open the settlement page to issue a refund (if any) and revoke access.
                </p>
                <Link
                  to={`/admin/cancellations/${sel.id}/settlement`}
                  className="inline-flex items-center gap-2 btn-primary text-sm"
                >
                  <ExternalLink className="w-4 h-4" /> Go to settlement page
                </Link>
                {!sel.stripe_refund_id && (
                  <div className="grid gap-2 sm:grid-cols-1">
                    <p className="text-xs font-semibold text-gray-500 uppercase">Reject (no refund issued yet)</p>
                    <textarea
                      value={rejectNote}
                      onChange={(e) => setRejectNote(e.target.value)}
                      placeholder="Optional note to customer"
                      rows={2}
                      className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 px-3 py-2 text-sm"
                      disabled={busy}
                    />
                    <button
                      type="button"
                      onClick={() => void reject()}
                      disabled={busy}
                      className="btn-secondary flex items-center justify-center gap-2 text-red-700 border-red-200"
                    >
                      <X className="w-4 h-4" /> Reject appeal
                    </button>
                  </div>
                )}
              </div>
            )}

            {sel.status === 'pending' && (
              <div className="grid gap-4 sm:grid-cols-2 border-t border-gray-200 dark:border-gray-700 pt-4">
                <div>
                  <p className="text-xs font-semibold text-gray-500 uppercase mb-2">Reject</p>
                  <textarea
                    value={rejectNote}
                    onChange={(e) => setRejectNote(e.target.value)}
                    placeholder="Optional note to customer"
                    rows={3}
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 px-3 py-2 text-sm"
                    disabled={busy}
                  />
                  <button
                    type="button"
                    onClick={() => void reject()}
                    disabled={busy}
                    className="mt-2 w-full btn-secondary flex items-center justify-center gap-2 text-red-700 border-red-200"
                  >
                    <X className="w-4 h-4" /> Reject appeal
                  </button>
                </div>
                <div>
                  <p className="text-xs font-semibold text-gray-500 uppercase mb-2">Accept</p>
                  <p className="text-xs text-gray-500 mb-2">
                    Continues to the settlement workflow: review remaining refundable balance, optionally refund in Stripe, then
                    revoke tenant access when you explicitly confirm.
                  </p>
                  <button
                    type="button"
                    onClick={() => void acceptContinue()}
                    disabled={busy}
                    className="w-full btn-primary flex items-center justify-center gap-2 bg-emerald-600 hover:bg-emerald-700"
                  >
                    <Check className="w-4 h-4" /> Accept &amp; continue to settlement
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
