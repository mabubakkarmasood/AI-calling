import { useEffect, useState } from 'react';
import {
  Coins,
  Loader2,
  Package,
  Plus,
  RefreshCw,
  X,
  Sparkles,
  PieChart,
  ArrowRightLeft,
  BarChart3,
  ShoppingBag,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { billingApi, chatTokenApi } from '../../services/api';
import { handleApiError } from '../../utils/limitReached';
import { cn } from '../../lib/utils';
import type { ChatTokenSummary } from '../../types';

type TokenAddon = {
  slug: string;
  name: string;
  description?: string;
  quantity?: number;
  price?: number;
  feature_key?: string;
  unit?: string;
};

function isChatTokenAddon(a: TokenAddon) {
  return a.feature_key === 'embed_chat_widget' || (a.unit || '').toLowerCase().includes('token');
}

type Props = {
  onOpenAllocate: () => void;
  onOpenDeallocate: () => void;
  onOpenUsage: () => void;
  refreshKey?: number;
  onRefresh?: () => void | Promise<void>;
};

function StatCard({
  label,
  value,
  sub,
  accent,
}: {
  label: string;
  value: string;
  sub?: string | null;
  accent?: 'amber' | 'indigo' | 'emerald' | 'slate';
}) {
  const accentRing =
    accent === 'amber'
      ? 'border-amber-200/80 dark:border-amber-800/50 bg-amber-50/40 dark:bg-amber-950/20'
      : accent === 'indigo'
        ? 'border-indigo-200/80 dark:border-indigo-800/50 bg-indigo-50/30 dark:bg-indigo-950/15'
        : accent === 'emerald'
          ? 'border-emerald-200/80 dark:border-emerald-800/50 bg-emerald-50/30 dark:bg-emerald-950/15'
          : 'border-gray-200/80 dark:border-gray-700/80 bg-white/60 dark:bg-gray-900/40';

  return (
    <div className={cn('rounded-xl border px-4 py-3.5 text-left', accentRing)}>
      <p className="text-[11px] font-medium uppercase tracking-wide text-gray-500 dark:text-gray-400">{label}</p>
      <p className="text-lg font-bold text-gray-900 dark:text-white tabular-nums mt-1">{value}</p>
      {sub && <p className="text-[10px] text-gray-400 mt-0.5">{sub}</p>}
    </div>
  );
}

export default function ChatTokenHub({
  onOpenAllocate,
  onOpenDeallocate,
  onOpenUsage,
  refreshKey,
  onRefresh,
}: Props) {
  const [summary, setSummary] = useState<ChatTokenSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [addons, setAddons] = useState<TokenAddon[]>([]);
  const [showAddonModal, setShowAddonModal] = useState(false);
  const [buyingAddon, setBuyingAddon] = useState<string | null>(null);

  const load = (silent = false) => {
    if (silent) setRefreshing(true);
    else setLoading(true);
    chatTokenApi
      .summary()
      .then(({ data }) => setSummary(data))
      .catch(() => setSummary(null))
      .finally(() => {
        setLoading(false);
        setRefreshing(false);
      });
  };

  const handleRefresh = async () => {
    load(true);
    try {
      await onRefresh?.();
    } catch {
      toast.error('Failed to refresh project tokens');
    }
  };

  useEffect(() => {
    load();
  }, [refreshKey]);

  useEffect(() => {
    billingApi
      .getAddons()
      .then(({ data }) => setAddons((data || []).filter(isChatTokenAddon)))
      .catch(() => setAddons([]));
  }, []);

  const handleBuyAddon = async (slug: string) => {
    setBuyingAddon(slug);
    try {
      const { data } = await billingApi.createAddonCheckout(slug, 1);
      if (data.checkout_url) window.location.href = data.checkout_url;
      else toast.error('Could not start checkout');
    } catch (err: unknown) {
      handleApiError(err, 'Failed to start token purchase');
    } finally {
      setBuyingAddon(null);
    }
  };

  const openAddonModal = () => {
    if (addons.length === 0) {
      toast('No token packs available yet. Ask your admin to configure add-ons under Admin → Packages → Add-ons.');
      return;
    }
    setShowAddonModal(true);
  };

  if (loading) {
    return (
      <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white/80 dark:bg-gray-900/50 py-16 flex justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
      </div>
    );
  }

  if (!summary) {
    return (
      <div className="rounded-2xl border border-dashed border-gray-300 dark:border-gray-600 py-10 text-center text-sm text-gray-500 dark:text-gray-400">
        Could not load token summary.
        <button type="button" onClick={() => load()} className="ml-2 text-primary-600 hover:underline font-medium">
          Retry
        </button>
      </div>
    );
  }

  const resetLabel = summary.subscription_resets_at
    ? new Date(summary.subscription_resets_at).toLocaleDateString(undefined, {
        month: 'short',
        day: 'numeric',
        year: 'numeric',
      })
    : null;

  return (
    <>
      <div className="relative overflow-hidden rounded-2xl border border-gray-200/90 dark:border-gray-700/80 bg-gradient-to-br from-white via-white to-primary-50/30 dark:from-gray-900 dark:via-gray-900 dark:to-primary-950/20 shadow-sm">
        <div className="absolute -top-24 -right-24 w-48 h-48 rounded-full bg-primary-400/10 blur-3xl pointer-events-none" />
        <div className="absolute -bottom-16 -left-16 w-40 h-40 rounded-full bg-amber-400/10 blur-3xl pointer-events-none" />

        <div className="relative px-4 sm:px-6 lg:px-8 pt-5 pb-6">
          {/* Header row — full width */}
          <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 mb-6">
            <div className="flex items-center gap-3 min-w-0">
              <div className="flex items-center justify-center w-10 h-10 rounded-xl bg-primary-100 dark:bg-primary-900/50 text-primary-600 dark:text-primary-400 shrink-0">
                <Sparkles className="w-5 h-5" />
              </div>
              <div className="min-w-0">
                <h2 className="text-sm font-semibold text-gray-900 dark:text-white">Token pool</h2>
                <p className="text-xs text-gray-500 dark:text-gray-400">Allocate to projects or buy more anytime</p>
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2 lg:justify-end shrink-0">
              <button
                type="button"
                onClick={() => void handleRefresh()}
                disabled={refreshing}
                title="Refresh token totals"
                className="inline-flex items-center gap-2 rounded-xl border border-gray-200/80 dark:border-gray-700/80 bg-white/80 dark:bg-gray-900/50 hover:bg-gray-50 dark:hover:bg-gray-800 text-sm font-medium text-gray-700 dark:text-gray-200 px-3 py-2.5 transition-colors disabled:opacity-60"
              >
                <RefreshCw className={cn('w-4 h-4', refreshing && 'animate-spin')} />
                Refresh
              </button>
              <div
                className="inline-flex items-center gap-2 rounded-xl border border-amber-200/80 dark:border-amber-800/50 bg-amber-50/80 dark:bg-amber-950/30 px-3 py-2 text-sm"
                title="Purchased add-on tokens — never expire"
              >
                <Package className="w-4 h-4 text-amber-600 dark:text-amber-400" />
                <span className="text-gray-600 dark:text-gray-300">Add-on</span>
                <span className="font-bold text-amber-700 dark:text-amber-300 tabular-nums">
                  {summary.addon_balance.toLocaleString()}
                </span>
                {summary.addon_pool_locked && summary.addon_balance > 0 && (
                  <span className="text-[10px] font-medium text-amber-800/80 dark:text-amber-200/80">
                    (paused)
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={openAddonModal}
                className="inline-flex items-center gap-2 rounded-xl bg-gradient-to-r from-amber-500 to-orange-500 hover:from-amber-600 hover:to-orange-600 text-white text-sm font-semibold px-4 py-2.5 shadow-md shadow-amber-500/20 transition-all"
              >
                <ShoppingBag className="w-4 h-4" />
                Buy add-ons
              </button>
            </div>
          </div>

          {/* Total + stats — side by side on wide screens */}
          <div className="flex flex-col xl:flex-row xl:items-stretch gap-5 xl:gap-6 mb-5">
            <div className="xl:w-72 shrink-0 rounded-xl border border-primary-200/60 dark:border-primary-800/40 bg-primary-50/40 dark:bg-primary-950/20 px-5 py-4 flex flex-col justify-center">
              <p className="text-[11px] font-semibold uppercase tracking-widest text-gray-400 dark:text-gray-500 mb-2">
                Total available
              </p>
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-xl bg-primary-100/80 dark:bg-primary-900/40 shrink-0">
                  <Coins className="w-7 h-7 text-primary-600 dark:text-primary-400" />
                </div>
                <span
                  className="text-3xl sm:text-4xl font-bold text-gray-900 dark:text-white tabular-nums tracking-tight"
                  title="Subscription remaining + add-on balance + unallocated pool"
                >
                  {summary.total_available.toLocaleString()}
                </span>
              </div>
            </div>

            <div className="flex-1 min-w-0 grid grid-cols-2 sm:grid-cols-4 gap-3">
              <StatCard
                label="Subscription"
                accent="indigo"
                value={
                  summary.subscription_limit > 0
                    ? `${summary.subscription_remaining.toLocaleString()} left`
                    : '—'
                }
                sub={
                  summary.subscription_limit > 0
                    ? `${summary.subscription_used.toLocaleString()} used of ${summary.subscription_limit.toLocaleString()}`
                    : resetLabel
                      ? `Resets ${resetLabel}`
                      : null
                }
              />
              <StatCard
                label="Allocated"
                accent="slate"
                value={summary.total_allocated.toLocaleString()}
              />
              <StatCard
                label="Unallocated"
                accent="emerald"
                value={summary.unallocated.toLocaleString()}
              />
              <StatCard
                label="Used"
                accent="slate"
                value={summary.total_used.toLocaleString()}
              />
            </div>
          </div>

          <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 pt-4 border-t border-gray-200/80 dark:border-gray-700/60">
            <p className="text-[11px] text-gray-400 dark:text-gray-500 leading-relaxed lg:max-w-[60%]">
              LLM replies bill input + output tokens. Cached answers cost 5 tokens each. Projects stop when allocation
              hits zero — allocate from the pool or buy add-ons.
            </p>
            <div className="flex flex-wrap gap-2 lg:justify-end shrink-0">
              <button
                type="button"
                onClick={onOpenAllocate}
                className="btn-primary text-sm px-5 py-2.5 inline-flex items-center gap-2"
              >
                <PieChart className="w-4 h-4" />
                Allocate
              </button>
              <button
                type="button"
                onClick={onOpenDeallocate}
                className="btn-secondary text-sm px-5 py-2.5 inline-flex items-center gap-2"
              >
                <ArrowRightLeft className="w-4 h-4" />
                Deallocate
              </button>
              <button
                type="button"
                onClick={onOpenUsage}
                className="btn-secondary text-sm px-5 py-2.5 inline-flex items-center gap-2"
              >
                <BarChart3 className="w-4 h-4" />
                Usage
              </button>
            </div>
          </div>
        </div>
      </div>

      {showAddonModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
          <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-2xl w-full max-w-lg border border-gray-200 dark:border-gray-700 overflow-hidden">
            <div className="flex items-center justify-between px-5 py-4 border-b border-gray-100 dark:border-gray-800 bg-gradient-to-r from-amber-50/80 to-orange-50/50 dark:from-amber-950/30 dark:to-orange-950/20">
              <div>
                <h2 className="text-lg font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                  <ShoppingBag className="w-5 h-5 text-amber-600" />
                  Buy token add-ons
                </h2>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                  One-time payment · tokens never expire · like buying connects
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowAddonModal(false)}
                className="p-2 rounded-xl text-gray-400 hover:bg-white/80 dark:hover:bg-gray-800 transition-colors"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-5 space-y-3 max-h-[60vh] overflow-y-auto">
              {addons.map((addon) => (
                <div
                  key={addon.slug}
                  className="group border border-gray-200 dark:border-gray-700 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 hover:border-amber-300 dark:hover:border-amber-700 hover:shadow-sm transition-all"
                >
                  <div className="min-w-0">
                    <h3 className="font-semibold text-gray-900 dark:text-white">{addon.name}</h3>
                    {addon.description && (
                      <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">{addon.description}</p>
                    )}
                    <p className="text-sm font-semibold mt-2 text-amber-700 dark:text-amber-400 tabular-nums">
                      {(addon.quantity || 0).toLocaleString()} tokens
                      <span className="text-gray-400 font-normal mx-2">·</span>
                      ${Number(addon.price || 0).toFixed(2)}
                    </p>
                  </div>
                  <button
                    type="button"
                    className="btn-primary text-sm shrink-0 px-6 py-2.5 inline-flex items-center justify-center gap-2 min-w-[100px]"
                    disabled={buyingAddon === addon.slug}
                    onClick={() => void handleBuyAddon(addon.slug)}
                  >
                    {buyingAddon === addon.slug ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <>
                        <Plus className="w-4 h-4" />
                        Buy
                      </>
                    )}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
