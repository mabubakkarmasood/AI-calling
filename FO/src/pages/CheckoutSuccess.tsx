import { useEffect, useRef, useState } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { CheckCircle, ArrowRight, Package, LayoutDashboard, AlertTriangle, Loader2, RotateCw } from 'lucide-react';
import { useAuthStore } from '../store/authStore';
import { authApi, billingApi } from '../services/api';
import { clearPlanFeaturesCache } from '../hooks/usePlanFeatures';
import type { User } from '../types';

type VerifyState =
  | { kind: 'verifying' }
  | { kind: 'paid'; plan: string }
  | { kind: 'unpaid'; reason: string }
  | { kind: 'forbidden'; reason: string }
  | { kind: 'expired'; reason: string }
  | { kind: 'error'; reason: string };

export default function CheckoutSuccess() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const updateUser = useAuthStore((s) => s.updateUser);
  const planNameParam = searchParams.get('name') || 'your package';
  const planSlugParam = searchParams.get('plan') || '';
  const sessionId = (searchParams.get('session_id') || '').trim();

  const [state, setState] = useState<VerifyState>({ kind: 'verifying' });
  /** Bumps to re-run verification (Retry). */
  const [verifyAttempt, setVerifyAttempt] = useState(0);
  /**
   * Tracks which attempt number has already completed (not just started).
   * Initialized to -1 so attempt 0 always runs on first mount.
   *
   * React Strict Mode runs effects twice (mount → cleanup → remount).
   * We cannot block the effect from STARTING (that breaks the second Strict-Mode run
   * which is the one that actually stays mounted). Instead we block based on COMPLETION:
   * once an attempt finishes successfully, subsequent effects for the same attempt skip.
   * The Retry button increments verifyAttempt, so the new attempt number never matches
   * the completed ref and the retry always goes through.
   */
  const verifyCompletedAttemptRef = useRef(-1);

  /** Records "landed on success return URL" once — not the same as paid; verify runs next. */
  const arrivalLoggedRef = useRef(false);
  useEffect(() => {
    if (arrivalLoggedRef.current) return;
    arrivalLoggedRef.current = true;
    void billingApi
      .checkoutJourney({
        step: 'stripe_returned_success',
        plan_slug: planSlugParam || undefined,
        // stripe_session_id is stored as a top-level field so the backend log filter
        // can match this entry to the correct order via session ID lookup.
        stripe_session_id: sessionId || undefined,
        note: sessionId
          ? `User reached our checkout success page (return URL). session_id=${sessionId.slice(0, 60)} — payment not confirmed until verify-checkout-session succeeds.`
          : 'User reached our checkout success page (return URL) without session_id — payment not confirmed until verify.',
      })
      .catch(() => {});
  }, [planSlugParam, sessionId]);

  useEffect(() => {
    if (!sessionId) {
      setState({
        kind: 'error',
        reason:
          'We could not find a Stripe session id in the URL. If you were just charged, your billing page will reflect it within a minute.',
      });
      return;
    }

    // Skip if this exact attempt already completed (guards against React Strict Mode double-run).
    // We check AFTER the async call succeeds (see below), not before starting — this way
    // the second Strict-Mode run can still proceed if the first was cancelled mid-flight.
    if (verifyCompletedAttemptRef.current === verifyAttempt) return;

    setState({ kind: 'verifying' });
    let cancelled = false;
    (async () => {
      try {
        const { data } = await billingApi.verifyCheckoutSession(sessionId);
        if (cancelled) return;
        if (!data?.ok) {
          setState({ kind: 'error', reason: 'Verification did not return success.' });
          return;
        }
        // Mark this attempt done before touching state so a concurrent Strict-Mode
        // re-run that finishes after us becomes a no-op.
        verifyCompletedAttemptRef.current = verifyAttempt;
        try {
          const me = await authApi.getMe();
          if (!cancelled && me?.data) {
            clearPlanFeaturesCache();
            updateUser(me.data as User);
          }
        } catch {
          /* verify already applied server-side; dashboard refresh may still reconcile */
        }
        if (cancelled) return;
        setState({ kind: 'paid', plan: data.plan || planSlugParam });
      } catch (err: unknown) {
        if (cancelled) return;
        const status = (err as { response?: { status?: number } })?.response?.status;
        const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
        const reason =
          (typeof detail === 'string' && detail) ||
          'We could not confirm this Stripe checkout session. If money was taken, support will reconcile it shortly.';
        if (status === 402) setState({ kind: 'unpaid', reason });
        else if (status === 403) setState({ kind: 'forbidden', reason });
        else if (status === 410) setState({ kind: 'expired', reason });
        else setState({ kind: 'error', reason });
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [sessionId, planSlugParam, updateUser, verifyAttempt]);

  const isPaid = state.kind === 'paid';

  return (
    <div className="min-h-screen bg-gradient-to-br from-emerald-50 via-white to-indigo-50/30 dark:from-gray-950 dark:via-gray-900 dark:to-emerald-950/10 flex items-center justify-center px-4">
      <div className="max-w-md w-full text-center space-y-6">
        {/* Status icon */}
        <div className="flex justify-center">
          <div className="relative">
            {state.kind === 'verifying' && (
              <div className="relative flex h-20 w-20 items-center justify-center rounded-full bg-gradient-to-br from-indigo-500 to-purple-600 shadow-xl shadow-indigo-300/30 dark:shadow-indigo-900/50">
                <Loader2 className="w-10 h-10 text-white animate-spin" />
              </div>
            )}
            {isPaid && (
              <>
                <div className="absolute inset-0 rounded-full bg-emerald-400/20 animate-ping" />
                <div className="relative flex h-20 w-20 items-center justify-center rounded-full bg-gradient-to-br from-emerald-500 to-teal-600 shadow-xl shadow-emerald-300/30 dark:shadow-emerald-900/50">
                  <CheckCircle className="w-10 h-10 text-white" />
                </div>
              </>
            )}
            {state.kind !== 'verifying' && !isPaid && (
              <div className="relative flex h-20 w-20 items-center justify-center rounded-full bg-gradient-to-br from-red-500 to-orange-600 shadow-xl shadow-red-300/30 dark:shadow-red-900/50">
                <AlertTriangle className="w-10 h-10 text-white" />
              </div>
            )}
          </div>
        </div>

        {state.kind === 'verifying' && (
          <div className="space-y-2">
            <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Confirming your payment…</h1>
            <p className="text-gray-600 dark:text-gray-300">
              Asking Stripe to verify the session before unlocking <strong className="text-indigo-600 dark:text-indigo-400">{planNameParam}</strong>. This usually takes a couple of seconds.
            </p>
          </div>
        )}

        {isPaid && (
          <>
            <div className="space-y-2">
              <h1 className="text-3xl font-bold text-gray-900 dark:text-white">You're all set!</h1>
              <p className="text-gray-600 dark:text-gray-300">
                Your subscription to{' '}
                <strong className="text-indigo-600 dark:text-indigo-400">{planNameParam}</strong> is now active.
              </p>
            </div>

            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5 text-left space-y-3">
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                <Package className="w-4 h-4 text-indigo-500" /> What happens next
              </h3>
              <ul className="space-y-2.5 text-sm text-gray-600 dark:text-gray-300">
                <li className="flex items-start gap-2">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400 text-[10px] font-bold">1</span>
                  Your package features are unlocked now that Stripe confirmed payment
                </li>
                <li className="flex items-start gap-2">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400 text-[10px] font-bold">2</span>
                  A confirmation email with your invoice is on its way
                </li>
                <li className="flex items-start gap-2">
                  <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400 text-[10px] font-bold">3</span>
                  Manage your subscription anytime from the Billing page
                </li>
              </ul>
            </div>

            <div className="flex flex-col sm:flex-row gap-3 justify-center pt-2">
              <button
                onClick={async () => {
                  try {
                    const { data: me } = await authApi.getMe();
                    if (me) {
                      clearPlanFeaturesCache();
                      updateUser(me as User);
                    }
                  } catch {
                    /* proceed — verify already upgraded tenant server-side */
                  }
                  navigate('/app');
                }}
                className="flex items-center justify-center gap-2 px-6 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-sm transition-colors shadow-lg shadow-indigo-300/30 dark:shadow-indigo-900/50"
              >
                <LayoutDashboard className="w-4 h-4" />
                Go to Dashboard
              </button>
              <button
                onClick={() => navigate('/billing?success=1')}
                className="flex items-center justify-center gap-2 px-6 py-3 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 font-medium text-sm hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >
                View Billing
                <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </>
        )}

        {state.kind !== 'verifying' && !isPaid && (
          <>
            <div className="space-y-2">
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
                {state.kind === 'unpaid' && 'Stripe has not confirmed this payment'}
                {state.kind === 'forbidden' && 'This Stripe session is not yours'}
                {state.kind === 'expired' && 'Stripe session expired'}
                {state.kind === 'error' && 'We could not confirm this checkout'}
              </h1>
              <p className="text-gray-600 dark:text-gray-300">{state.reason}</p>
            </div>

            <div className="rounded-2xl border border-amber-200/80 dark:border-amber-900/40 bg-amber-50/70 dark:bg-amber-950/20 p-4 text-left text-sm text-amber-800 dark:text-amber-200">
              No package was activated. If money was taken on Stripe, your billing page will catch up automatically once
              Stripe sends us the webhook. You can also retry the checkout from the package page.
            </div>

            <div className="flex flex-col sm:flex-row gap-3 justify-center pt-2">
              <button
                onClick={() => {
                  setState({ kind: 'verifying' });
                  setVerifyAttempt((n) => n + 1);
                }}
                className="flex items-center justify-center gap-2 px-6 py-3 rounded-xl bg-indigo-600 hover:bg-indigo-700 text-white font-semibold text-sm transition-colors"
              >
                <RotateCw className="w-4 h-4" /> Retry verification
              </button>
              <button
                onClick={() => navigate('/billing')}
                className="flex items-center justify-center gap-2 px-6 py-3 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-gray-700 dark:text-gray-300 font-medium text-sm hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >
                Open Billing <ArrowRight className="w-4 h-4" />
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
