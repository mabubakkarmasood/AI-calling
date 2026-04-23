import { useEffect, useLayoutEffect } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import { CheckCircle, ArrowRight, Package, LayoutDashboard } from 'lucide-react';
import { useAuthStore } from '../store/authStore';
import { authApi } from '../services/api';
import { clearPlanFeaturesCache } from '../hooks/usePlanFeatures';
import type { User } from '../types';
import {
  mergeUserAfterHostedCheckout,
  setPendingCheckoutPlanSlug,
  clearPendingCheckoutPlanSlug,
} from '../utils/checkoutPlanMerge';

export default function CheckoutSuccess() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const updateUser = useAuthStore((s) => s.updateUser);
  const planName = searchParams.get('name') || 'your package';
  const planSlug = searchParams.get('plan') || '';

  // Before paint / child navigation: persist plan so Layout's getMe() merge always sees it.
  useLayoutEffect(() => {
    if (planSlug) setPendingCheckoutPlanSlug(planSlug);
  }, [planSlug]);

  useEffect(() => {
    let cancelled = false;
    const sync = async () => {
      const maxAttempts = 36;
      const delayMs = 1200;
      for (let attempt = 0; attempt < maxAttempts; attempt++) {
        if (cancelled) return;
        try {
          const { data } = await authApi.getMe();
          if (data) {
            clearPlanFeaturesCache();
            const merged = mergeUserAfterHostedCheckout(data as User, planSlug);
            updateUser(merged);
            const server = (data.subscription_plan ?? 'free').toLowerCase();
            const want = (planSlug ?? '').trim().toLowerCase();
            if (!want) return;
            if (server === want) {
              clearPendingCheckoutPlanSlug();
              return;
            }
          }
        } catch {
          /* retry — webhook may not have updated the tenant yet */
        }
        await new Promise((r) => setTimeout(r, delayMs));
      }
    };
    void sync();
    return () => {
      cancelled = true;
    };
  }, [planSlug, updateUser]);

  return (
    <div className="min-h-screen bg-gradient-to-br from-emerald-50 via-white to-indigo-50/30 dark:from-gray-950 dark:via-gray-900 dark:to-emerald-950/10 flex items-center justify-center px-4">
      <div className="max-w-md w-full text-center space-y-6">
        {/* Success icon */}
        <div className="flex justify-center">
          <div className="relative">
            <div className="absolute inset-0 rounded-full bg-emerald-400/20 animate-ping" />
            <div className="relative flex h-20 w-20 items-center justify-center rounded-full bg-gradient-to-br from-emerald-500 to-teal-600 shadow-xl shadow-emerald-300/30 dark:shadow-emerald-900/50">
              <CheckCircle className="w-10 h-10 text-white" />
            </div>
          </div>
        </div>

        <div className="space-y-2">
          <h1 className="text-3xl font-bold text-gray-900 dark:text-white">You're all set!</h1>
          <p className="text-gray-600 dark:text-gray-300">
            Your subscription to <strong className="text-indigo-600 dark:text-indigo-400">{planName}</strong> is now active.
          </p>
        </div>

        <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800 shadow-sm p-5 text-left space-y-3">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
            <Package className="w-4 h-4 text-indigo-500" /> What happens next
          </h3>
          <ul className="space-y-2.5 text-sm text-gray-600 dark:text-gray-300">
            <li className="flex items-start gap-2">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400 text-[10px] font-bold">1</span>
              Your package features are unlocked as soon as payment is confirmed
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
            onClick={() => navigate('/')}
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
      </div>
    </div>
  );
}
