import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Bot, Loader2, Sun, Moon, LogOut, ArrowLeft } from 'lucide-react';
import toast from 'react-hot-toast';
import { authApi } from '../services/api';
import { fetchBillingPlansCached } from '../utils/billingPlansCache';
import { useAuthStore } from '../store/authStore';
import { useThemeStore } from '../store/themeStore';
import PackagePickCard, { type PackagePickPlan } from '../components/billing/PackagePickCard';
import { hasMainAppAccess, requiresPackageSelection } from '../utils/subscriptionAccess';
import type { User } from '../types';

export default function Onboarding() {
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const updateUser = useAuthStore((s) => s.updateUser);
  const { theme, toggleTheme } = useThemeStore();
  const [plans, setPlans] = useState<PackagePickPlan[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (hasMainAppAccess(user ?? undefined)) {
      navigate('/app', { replace: true });
      return;
    }

    (async () => {
      try {
        // Onboarding is outside Layout — no automatic /auth/me refresh. Reconcile Stripe here so
        // users who paid but missed success URL / webhooks still get subscription_plan updated.
        try {
          const { data: me } = await authApi.getMe();
          if (me) updateUser(me as User);
          if (hasMainAppAccess(me as User | undefined)) {
            navigate('/app', { replace: true });
            return;
          }
        } catch {
          /* ignore — still show plan picker */
        }

        const { data } = await fetchBillingPlansCached();
        const plansData = data?.plans || {};
        const list: PackagePickPlan[] = Object.entries(plansData).map(([slug, p]: [string, any]) => {
          const eff = p.price_monthly ?? 0;
          const reg = p.regular_price_monthly ?? eff;
          return {
            id: slug,
            name: p.name || slug,
            price: eff,
            listPrice: reg > eff + 0.001 ? reg : undefined,
            periodPrices: p.period_prices && typeof p.period_prices === 'object' ? p.period_prices : undefined,
            periodListPrices: p.period_list_prices && typeof p.period_list_prices === 'object' ? p.period_list_prices : undefined,
            billingPeriodsOffered: Array.isArray(p.billing_periods_offered) ? p.billing_periods_offered : undefined,
            billing_period_months: typeof p.billing_period_months === 'number' ? p.billing_period_months : 1,
            calls: p.max_calls_per_month ?? 0,
            docs: p.max_documents ?? 0,
            features: Array.isArray(p.features) ? p.features : [],
            feature_limits: p.feature_limits && typeof p.feature_limits === 'object' ? p.feature_limits : undefined,
            popular: false,
            promotions: Array.isArray(p.promotions) ? p.promotions : [],
          };
        });
        const paid = list.filter((p) => p.price > 0).sort((a, b) => a.price - b.price);
        const withPopular = paid.map((p, i, arr) => ({
          ...p,
          popular: arr.length >= 2 && i === 1,
        }));
        setPlans(withPopular);
      } catch {
        toast.error('Failed to load packages');
      } finally {
        setLoading(false);
      }
    })();
  }, [user, navigate, updateUser]);

  const handleSelectPlan = (planId: string) => {
    navigate(`/checkout?plan=${planId}`);
  };

  const handleLogout = () => {
    logout();
    navigate('/login', { replace: true });
  };

  const accessRevoked = !!user?.subscription_access_revoked;
  const showPackagesOnly = requiresPackageSelection(user ?? undefined);

  return (
    <div className="relative min-h-screen overflow-hidden bg-gradient-to-br from-slate-50 via-indigo-50/40 to-violet-100/30 dark:from-slate-950 dark:via-indigo-950/40 dark:to-violet-950/30">
      {/* Ambient orbs */}
      <div className="pointer-events-none absolute -left-32 top-20 h-96 w-96 rounded-full bg-indigo-400/20 blur-3xl dark:bg-indigo-600/10" />
      <div className="pointer-events-none absolute -right-24 bottom-0 h-80 w-80 rounded-full bg-violet-400/20 blur-3xl dark:bg-violet-600/10" />
      <div className="pointer-events-none absolute left-1/2 top-1/3 h-64 w-64 -translate-x-1/2 rounded-full bg-purple-300/20 blur-3xl dark:bg-purple-900/20" />

      <div className="floating-orb floating-orb-1 opacity-50" />
      <div className="floating-orb floating-orb-2 opacity-50" />
      <div className="floating-orb floating-orb-3 opacity-50" />

      <div className="absolute inset-0 bg-[linear-gradient(to_right,rgba(0,0,0,0.015)_1px,transparent_1px),linear-gradient(to_bottom,rgba(0,0,0,0.015)_1px,transparent_1px)] bg-[size:3rem_3rem] dark:bg-[linear-gradient(to_right,rgba(255,255,255,0.02)_1px,transparent_1px),linear-gradient(to_bottom,rgba(255,255,255,0.02)_1px,transparent_1px)]" />

      {!showPackagesOnly && (
        <div className="absolute left-4 top-5 z-20 sm:left-6">
          <motion.button
            type="button"
            whileHover={{ scale: 1.05 }}
            whileTap={{ scale: 0.95 }}
            onClick={() => navigate(-1)}
            className="flex items-center gap-2 rounded-full border border-white/60 bg-white/70 px-3 py-2.5 text-sm font-medium text-slate-600 shadow-sm backdrop-blur-md transition-colors hover:border-indigo-200 hover:text-indigo-700 dark:border-slate-700/80 dark:bg-slate-800/80 dark:text-slate-300 dark:hover:border-indigo-500/40 dark:hover:text-white"
            title="Go back"
          >
            <ArrowLeft className="h-4 w-4 shrink-0" />
            <span className="hidden sm:inline">Go back</span>
          </motion.button>
        </div>
      )}

      <div className="absolute right-4 top-5 z-20 flex items-center gap-2 sm:right-6">
        <motion.button
          whileHover={{ scale: 1.05 }}
          whileTap={{ scale: 0.95 }}
          onClick={toggleTheme}
          className="rounded-full border border-white/60 bg-white/70 p-2.5 text-slate-500 shadow-sm backdrop-blur-md transition-colors hover:text-indigo-600 dark:border-slate-700/80 dark:bg-slate-800/80 dark:text-slate-400 dark:hover:text-white"
          title={theme === 'dark' ? 'Light mode' : 'Dark mode'}
        >
          {theme === 'dark' ? <Sun className="h-5 w-5" /> : <Moon className="h-5 w-5" />}
        </motion.button>
        <motion.button
          whileHover={{ scale: 1.05 }}
          whileTap={{ scale: 0.95 }}
          onClick={handleLogout}
          className="rounded-full border border-white/60 bg-white/70 p-2.5 text-slate-500 shadow-sm backdrop-blur-md transition-colors hover:border-rose-200 hover:text-rose-600 dark:border-slate-700/80 dark:bg-slate-800/80 dark:hover:text-rose-400"
          title="Sign out"
        >
          <LogOut className="h-5 w-5" />
        </motion.button>
      </div>

      <div className="relative z-10 mx-auto w-full max-w-[1920px] px-4 pb-16 pt-20 sm:px-6 lg:px-10 xl:px-14 2xl:px-20">
        <motion.div
          initial={{ opacity: 0, y: 16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.4 }}
          className="flex flex-col items-center text-center"
        >
          <div className="relative mb-6">
            <div className="absolute -inset-1 rounded-2xl bg-gradient-to-r from-indigo-500 via-violet-500 to-purple-500 opacity-40 blur-lg" />
            <div className="relative flex h-16 w-16 items-center justify-center rounded-2xl bg-gradient-to-br from-indigo-600 to-violet-700 shadow-xl shadow-indigo-500/30">
              <Bot className="h-9 w-9 text-white" />
            </div>
            <div className="absolute -right-1 -top-1 flex h-4 w-4 items-center justify-center rounded-full border-2 border-white bg-emerald-400 dark:border-slate-900" />
          </div>

          <p className="mb-2 text-[11px] font-bold uppercase tracking-[0.35em] text-indigo-600/90 dark:text-indigo-400/90">
            Pricing
          </p>
          <h1 className="bg-gradient-to-r from-slate-900 via-indigo-900 to-violet-900 bg-clip-text text-3xl font-bold tracking-tight text-transparent dark:from-white dark:via-indigo-100 dark:to-violet-200 sm:text-4xl">
            AI Caller
          </h1>
          <p className="mt-1 text-xs font-medium uppercase tracking-[0.25em] text-slate-400 dark:text-slate-500">
            Enterprise platform
          </p>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.12, duration: 0.4 }}
          className="mx-auto mt-10 max-w-2xl text-center"
        >
          <h2 className="text-2xl font-semibold tracking-tight text-slate-900 dark:text-white sm:text-3xl">
            {accessRevoked
              ? `Subscription ended, ${user?.full_name?.split(' ')[0] || 'there'}`
              : `Welcome back, ${user?.full_name?.split(' ')[0] || 'there'}!`}
          </h2>
          <p className="mt-2 text-base text-slate-600 dark:text-slate-400">
            {accessRevoked
              ? 'Your cancellation appeal was approved and access was revoked. Choose a package below to use the platform again.'
              : 'Pick the plan that fits your team — upgrade or change anytime.'}
          </p>
          {accessRevoked && (
            <p className="mt-3 rounded-xl border border-amber-200/80 bg-amber-50/90 px-4 py-3 text-sm text-amber-900 dark:border-amber-500/30 dark:bg-amber-950/40 dark:text-amber-100">
              All app services are turned off until you subscribe again. You can only view packages and checkout from here.
            </p>
          )}
        </motion.div>

        {loading ? (
          <div className="flex items-center justify-center py-24">
            <div className="flex flex-col items-center gap-3">
              <Loader2 className="h-10 w-10 animate-spin text-indigo-500" />
              <p className="text-sm text-slate-500 dark:text-slate-400">Loading packages…</p>
            </div>
          </div>
        ) : plans.length === 0 ? (
          <div className="py-24 mx-auto max-w-md text-center text-slate-600 dark:text-slate-400 space-y-2">
            <p className="font-medium text-slate-800 dark:text-slate-200">No packages to show here</p>
            <p className="text-sm leading-relaxed">
              The app only lists packages that are <strong className="font-semibold">active</strong> in Admin → Packages.
              Inactive or draft packages appear in admin but are hidden from checkout and this page.
            </p>
          </div>
        ) : (
          <div
            className={`mx-auto mt-12 grid items-stretch gap-6 md:gap-7 lg:gap-8 ${
              plans.length >= 4
                ? 'grid-cols-1 sm:grid-cols-2 xl:grid-cols-4'
                : plans.length === 3
                  ? 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3'
                  : plans.length === 2
                    ? 'grid-cols-1 sm:grid-cols-2'
                    : 'mx-auto grid w-full max-w-[720px] grid-cols-1'
            }`}
          >
            {plans.map((plan, i) => (
              <motion.div
                key={plan.id}
                initial={{ opacity: 0, y: 20 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: 0.08 + i * 0.07, duration: 0.35 }}
                className="min-w-0 h-full"
              >
                <PackagePickCard plan={plan} onSelect={() => handleSelectPlan(plan.id)} />
              </motion.div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
