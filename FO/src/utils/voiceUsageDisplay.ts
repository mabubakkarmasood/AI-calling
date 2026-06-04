/** Outbound/inbound limits billed per minute (usage stored as seconds). */

export function isMinuteMeteredLimitUnit(unit: string, priceUnit?: string | null): boolean {
  const u = (unit || '').toLowerCase();
  if (u === 'minutes' || u === 'minute' || u === 'min') return true;
  return (priceUnit || '').toLowerCase() === 'per_minute';
}

export function formatDurationSeconds(seconds: number): string {
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s} sec`;
  const m = Math.floor(s / 60);
  const r = s % 60;
  if (r === 0) return m === 1 ? '1 min' : `${m} min`;
  return `${m} min ${r} sec`;
}

/** Used / limit pair when limit is stored in seconds (minute-based packages). */
export function formatVoiceUsageSeconds(usedSec: number, limitSec: number): string {
  if (limitSec > 0) return `${formatDurationSeconds(usedSec)} / ${formatDurationSeconds(limitSec)}`;
  return formatDurationSeconds(usedSec);
}

/** Limit label from package cap in minutes (e.g. 1 → "1 min"). */
export function formatMinuteLimitLabel(limitMinutes: number): string {
  if (limitMinutes <= 0) return '—';
  return limitMinutes === 1 ? '1 min' : `${limitMinutes.toLocaleString()} min`;
}

/** Modal / compact usage line for 402 payloads. */
export function formatLimitUsageLine(
  current: number,
  limit: number,
  unit?: string | null,
  limitMinutes?: number | null,
): string | null {
  if (limit == null || current == null) return null;
  if (unit === 'seconds') {
    return `${formatVoiceUsageSeconds(current, limit)} used`;
  }
  if (limitMinutes != null && limitMinutes > 0 && limit >= 60) {
    return `${formatVoiceUsageSeconds(current, limit)} used`;
  }
  return `${current.toLocaleString()} / ${limit.toLocaleString()} used`;
}
