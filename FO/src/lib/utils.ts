import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function storeDomainHost(storeDomain: string | null | undefined): string {
  const raw = (storeDomain || '').trim();
  if (!raw) return '';
  try {
    if (/^https?:\/\//i.test(raw)) {
      return new URL(raw).hostname.replace(/^www\./i, '').toLowerCase();
    }
  } catch {
    // fall through
  }
  return raw.replace(/^https?:\/\//i, '').replace(/^www\./i, '').split('/')[0].toLowerCase();
}

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

/** Backend stores UTC; naive ISO strings without Z must not be parsed as local time. */
export function parseApiUtcDate(iso: string | null | undefined): Date {
  if (!iso) return new Date(NaN);
  const s = iso.trim();
  if (/[zZ]$/.test(s) || /[+-]\d{2}:?\d{2}$/.test(s)) return new Date(s);
  const normalized = s.includes('T') ? s : `${s}T00:00:00`;
  return new Date(`${normalized}Z`);
}

export function formatRelativeTimeAgo(iso: string | null | undefined): string {
  const d = parseApiUtcDate(iso);
  if (Number.isNaN(d.getTime())) return '';
  const diff = Date.now() - d.getTime();
  if (diff < 60_000) return 'Just now';
  if (diff < 3_600_000) return `${Math.floor(diff / 60_000)}m ago`;
  if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)}h ago`;
  return d.toLocaleDateString();
}

export function formatDate(date: string | null | undefined, locale?: string): string {
  if (!date) return '-';
  return parseApiUtcDate(date).toLocaleDateString(locale || undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export function formatDuration(seconds: number | null | undefined): string {
  if (!seconds) return '-';
  const mins = Math.floor(seconds / 60);
  const secs = seconds % 60;
  return `${mins}m ${secs}s`;
}

export function formatFileSize(bytes: number | null | undefined): string {
  if (!bytes) return '-';
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function getStatusColor(status: string): string {
  const colors: Record<string, string> = {
    new: 'bg-blue-100 text-blue-800 dark:bg-blue-900/60 dark:text-blue-200',
    queued: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/60 dark:text-yellow-200',
    calling: 'bg-purple-100 text-purple-800 dark:bg-purple-900/60 dark:text-purple-200',
    contacted: 'bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-200',
    interested: 'bg-green-100 text-green-800 dark:bg-green-900/60 dark:text-green-200',
    meeting_scheduled: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-200',
    not_interested: 'bg-red-100 text-red-800 dark:bg-red-900/60 dark:text-red-200',
    no_answer: 'bg-orange-100 text-orange-800 dark:bg-orange-900/60 dark:text-orange-200',
    failed: 'bg-red-100 text-red-800 dark:bg-red-900/60 dark:text-red-200',
    // Call statuses
    initiated: 'bg-blue-100 text-blue-800 dark:bg-blue-900/60 dark:text-blue-200',
    ringing: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/60 dark:text-yellow-200',
    in_progress: 'bg-purple-100 text-purple-800 dark:bg-purple-900/60 dark:text-purple-200',
    completed: 'bg-green-100 text-green-800 dark:bg-green-900/60 dark:text-green-200',
    // Campaign statuses
    draft: 'bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-200',
    active: 'bg-green-100 text-green-800 dark:bg-green-900/60 dark:text-green-200',
    paused: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/60 dark:text-yellow-200',
    cancelled: 'bg-red-100 text-red-800 dark:bg-red-900/60 dark:text-red-200',
    // Document statuses
    uploaded: 'bg-blue-100 text-blue-800 dark:bg-blue-900/60 dark:text-blue-200',
    processing: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/60 dark:text-yellow-200',
    ready: 'bg-green-100 text-green-800 dark:bg-green-900/60 dark:text-green-200',
    // Interest levels
    hot: 'bg-red-100 text-red-800 dark:bg-red-900/60 dark:text-red-200',
    warm: 'bg-orange-100 text-orange-800 dark:bg-orange-900/60 dark:text-orange-200',
    cold: 'bg-blue-100 text-blue-800 dark:bg-blue-900/60 dark:text-blue-200',
  };
  return colors[status] || 'bg-gray-100 text-gray-800 dark:bg-gray-700 dark:text-gray-200';
}

export function getInterestIcon(level: string | null): string {
  const icons: Record<string, string> = {
    hot: '🔥',
    warm: '🌤',
    cold: '❄️',
    not_interested: '❌',
  };
  return level ? icons[level] || '' : '';
}
