import { useEffect, useState } from 'react';
import { Clock } from 'lucide-react';
import { formatBusinessDateTime, isValidIanaTimezone } from '../../utils/appointmentTimezones';

type Props = {
  timezone: string;
  className?: string;
};

/** Live wall clock for the project's business (Default) timezone. */
export default function BusinessTimezoneClock({ timezone, className = '' }: Props) {
  const [now, setNow] = useState(() => new Date());
  const tz = (timezone || 'UTC').trim() || 'UTC';
  const valid = isValidIanaTimezone(tz);

  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);

  const formatted = formatBusinessDateTime(tz, now);

  return (
    <div
      className={`flex items-start gap-2 rounded-lg border border-gray-200 dark:border-gray-600 bg-gray-50 dark:bg-gray-800/60 px-3 py-2 text-sm ${className}`}
      title={`Business time in ${tz}`}
    >
      <Clock className={`w-4 h-4 mt-0.5 shrink-0 ${valid ? 'text-primary-500' : 'text-amber-500'}`} />
      <div className="min-w-0">
        <p className="text-[10px] uppercase tracking-wide text-gray-500 dark:text-gray-400">Business time</p>
        <p className="font-medium tabular-nums text-gray-900 dark:text-white leading-snug">{formatted}</p>
        <p className="text-xs text-gray-500 dark:text-gray-400 truncate">{tz}</p>
      </div>
    </div>
  );
}
