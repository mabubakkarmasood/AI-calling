interface UsageHeroMeterProps {
  pct: number;
  label?: string;
}

/** Large centre speedometer — overall package utilization. */
export default function UsageHeroMeter({ pct, label = 'Package used' }: UsageHeroMeterProps) {
  const value = Math.min(100, Math.max(0, pct));
  const r = 72;
  const cx = 100;
  const cy = 92;
  const startAngle = 180;
  const endAngle = 0;
  const sweep = ((startAngle - endAngle) * value) / 100;

  const polar = (angleDeg: number) => {
    const rad = (angleDeg * Math.PI) / 180;
    return {
      x: cx + r * Math.cos(rad),
      y: cy - r * Math.sin(rad),
    };
  };

  const arcPath = (from: number, to: number) => {
    const a = polar(from);
    const b = polar(to);
    const large = Math.abs(from - to) > 180 ? 1 : 0;
    return `M ${a.x} ${a.y} A ${r} ${r} 0 ${large} 1 ${b.x} ${b.y}`;
  };

  const trackPath = arcPath(startAngle, endAngle);
  const fillEnd = startAngle - sweep;
  const fillPath = value > 0 ? arcPath(startAngle, fillEnd) : '';

  const strokeColor =
    value >= 100
      ? '#ef4444'
      : value >= 80
        ? '#f59e0b'
        : value >= 50
          ? '#14b8a6'
          : '#10b981';

  return (
    <div className="flex flex-col items-center justify-center w-full max-w-[220px] mx-auto">
      <svg viewBox="0 0 200 120" className="w-full h-auto" aria-hidden>
        <path
          d={trackPath}
          fill="none"
          stroke="currentColor"
          strokeWidth="14"
          strokeLinecap="round"
          className="text-gray-200 dark:text-gray-700"
        />
        {fillPath && (
          <path
            d={fillPath}
            fill="none"
            stroke={strokeColor}
            strokeWidth="14"
            strokeLinecap="round"
          />
        )}
        {[0, 25, 50, 75, 100].map((tick) => {
          const angle = startAngle - (tick / 100) * (startAngle - endAngle);
          const inner = polar(angle);
          const outerR = r + 10;
          const rad = (angle * Math.PI) / 180;
          const ox = cx + outerR * Math.cos(rad);
          const oy = cy - outerR * Math.sin(rad);
          return (
            <line
              key={tick}
              x1={inner.x}
              y1={inner.y}
              x2={ox}
              y2={oy}
              stroke="currentColor"
              strokeWidth="1.5"
              className="text-gray-300 dark:text-gray-600"
            />
          );
        })}
      </svg>
      <div className="-mt-10 text-center">
        <p className="text-4xl font-bold tabular-nums text-gray-900 dark:text-white leading-none">
          {value.toFixed(0)}%
        </p>
        <p className="text-xs font-medium text-gray-500 dark:text-gray-400 mt-1 uppercase tracking-wide">
          {label}
        </p>
      </div>
    </div>
  );
}
