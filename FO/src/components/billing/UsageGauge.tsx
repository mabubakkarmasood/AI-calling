interface UsageGaugeProps {
  label: string;
  usedLabel: string;
  limitLabel: string;
  pct: number | null;
  warning?: boolean;
}

export default function UsageGauge({ label, usedLabel, limitLabel, pct, warning }: UsageGaugeProps) {
  const w = pct != null ? Math.min(100, Math.max(0, pct)) : 0;
  const barColor =
    pct == null
      ? 'from-gray-300 to-gray-400'
      : pct >= 100
        ? 'from-red-500 to-rose-600'
        : warning || (pct != null && pct >= 80)
          ? 'from-amber-500 to-orange-500'
          : 'from-emerald-500 to-teal-500';

  return (
    <div className="card p-4 flex flex-col gap-3">
      <div className="flex items-start justify-between gap-2">
        <p className="text-sm font-semibold text-gray-900 dark:text-white">{label}</p>
        {pct != null && (
          <span className="text-xs font-mono font-semibold tabular-nums text-gray-600 dark:text-gray-300">
            {pct.toFixed(0)}%
          </span>
        )}
      </div>
      <div className="relative h-4 w-full rounded-full bg-gray-200 dark:bg-gray-700 overflow-hidden ring-1 ring-inset ring-gray-300/60 dark:ring-gray-600">
        <div
          className={`h-full rounded-full bg-gradient-to-r ${barColor} transition-all duration-500`}
          style={{ width: `${w}%` }}
        />
        <div
          className="absolute top-1/2 -translate-y-1/2 w-1 h-6 bg-gray-800/20 dark:bg-white/30 rounded-full pointer-events-none"
          style={{ left: 'calc(100% - 2px)' }}
          aria-hidden
        />
      </div>
      <p className="text-xs text-gray-500 dark:text-gray-400">
        <span className="font-medium text-gray-800 dark:text-gray-200">{usedLabel}</span>
        {limitLabel ? ` / ${limitLabel}` : ''}
      </p>
    </div>
  );
}
