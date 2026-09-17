import { cn } from '../../lib/utils';

const STATUS_COLORS: Record<string, string> = {
  active: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400',
  paid: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400',
  'paid manually': 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
  unpaid: 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300',
  authorized: 'bg-sky-100 text-sky-700 dark:bg-sky-900/30 dark:text-sky-400',
  refunded: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
  'partial refund': 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
  'cash refund': 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400',
  running: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400',
  completed: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
  ready: 'bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400',
  success: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400',
  failed: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
  error: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
  deactivated: 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300',
  deleted: 'bg-red-100 text-red-700 dark:bg-red-900/30 dark:text-red-400',
  draft: 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400',
  paused: 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400',
  pending: 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400',
  processing: 'bg-amber-100 text-amber-700 dark:bg-amber-900/30 dark:text-amber-400',
  uploaded: 'bg-sky-100 text-sky-700 dark:bg-sky-900/30 dark:text-sky-400',
  initiated: 'bg-sky-100 text-sky-700 dark:bg-sky-900/30 dark:text-sky-400',
  ringing: 'bg-sky-100 text-sky-700 dark:bg-sky-900/30 dark:text-sky-400',
  in_progress: 'bg-indigo-100 text-indigo-700 dark:bg-indigo-900/30 dark:text-indigo-400',
  no_answer: 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400',
  busy: 'bg-orange-100 text-orange-700 dark:bg-orange-900/30 dark:text-orange-400',
  voicemail: 'bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400',
  cancelled: 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400',
  connected: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/30 dark:text-emerald-400',
  not_configured: 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400',
};

interface StatusBadgeProps {
  status: string;
  className?: string;
}

export default function StatusBadge({ status, className }: StatusBadgeProps) {
  const color = STATUS_COLORS[status?.toLowerCase()] || STATUS_COLORS.inactive;
  return (
    <span className={cn('inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-medium', color, className)}>
      {status?.replace(/_/g, ' ')}
    </span>
  );
}
