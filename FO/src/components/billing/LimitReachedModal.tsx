import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { AlertTriangle, X } from 'lucide-react';
import {
  registerLimitReachedHandler,
  type LimitReachedPayload,
} from '../../utils/limitReached';
import { formatLimitUsageLine } from '../../utils/voiceUsageDisplay';

export default function LimitReachedModal() {
  const [open, setOpen] = useState(false);
  const [payload, setPayload] = useState<LimitReachedPayload | null>(null);

  useEffect(() => {
    registerLimitReachedHandler((p) => {
      setPayload(p);
      setOpen(true);
    });
    return () => registerLimitReachedHandler(null);
  }, []);

  if (!open || !payload) return null;

  const usageLine =
    payload.limit != null && payload.current != null
      ? `${payload.current.toLocaleString()} / ${payload.limit.toLocaleString()} used`
      : null;

  return (
    <div
      className="fixed inset-0 z-[200] flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="limit-reached-title"
    >
      <div className="relative w-full max-w-md rounded-2xl border border-amber-200/80 bg-white shadow-xl dark:border-amber-800/60 dark:bg-gray-900">
        <button
          type="button"
          onClick={() => setOpen(false)}
          className="absolute right-3 top-3 p-1 rounded-lg text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800"
          aria-label="Close"
        >
          <X className="w-5 h-5" />
        </button>
        <div className="px-6 pt-8 pb-6 text-center">
          <div className="mx-auto mb-4 flex h-14 w-14 items-center justify-center rounded-full bg-amber-100 dark:bg-amber-900/40">
            <AlertTriangle className="h-7 w-7 text-amber-600 dark:text-amber-400" />
          </div>
          <h2 id="limit-reached-title" className="text-lg font-semibold text-gray-900 dark:text-white">
            Plan limit reached
          </h2>
          {payload.feature ? (
            <p className="mt-1 text-xs font-medium uppercase tracking-wide text-amber-700 dark:text-amber-300">
              {payload.unit === 'seconds' ? 'Outbound talk time' : payload.feature.replace(/_/g, ' ')}
            </p>
          ) : null}
          <p className="mt-3 text-sm text-gray-600 dark:text-gray-300 leading-relaxed">{payload.message}</p>
          {usageLine ? (
            <p className="mt-2 text-sm font-mono tabular-nums text-gray-500 dark:text-gray-400">{usageLine}</p>
          ) : null}
          <p className="mt-3 text-xs text-gray-500 dark:text-gray-400">
            Upgrade your package or wait for your monthly allowance to reset (if on a multi-month plan).
          </p>
          <div className="mt-6 flex flex-col sm:flex-row gap-2 justify-center">
            <Link
              to={payload.upgradeUrl || '/billing'}
              onClick={() => setOpen(false)}
              className="inline-flex justify-center rounded-xl bg-primary-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-primary-700"
            >
              View billing &amp; upgrade
            </Link>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="inline-flex justify-center rounded-xl border border-gray-200 dark:border-gray-600 px-5 py-2.5 text-sm font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-800"
            >
              Dismiss
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
