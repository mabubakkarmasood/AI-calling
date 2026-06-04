/** Plan limit (HTTP 402) — shared parsing and modal trigger. */

import toast from 'react-hot-toast';

export type LimitUsageUnit = 'seconds' | 'count';

export type LimitReachedPayload = {
  message: string;
  current?: number | null;
  limit?: number | null;
  feature?: string | null;
  upgradeUrl?: string;
  /** When ``seconds``, current/limit are talk-time seconds (minute-based voice packages). */
  unit?: LimitUsageUnit | null;
  limitMinutes?: number | null;
};

type Handler = (payload: LimitReachedPayload) => void;

let handler: Handler | null = null;

export type ApiErrorLike = {
  response?: { status?: number; data?: { detail?: unknown } };
  limitHandled?: boolean;
};

export function registerLimitReachedHandler(fn: Handler | null) {
  handler = fn;
}

export function showLimitReached(payload: LimitReachedPayload) {
  handler?.(payload);
}

export function markLimitHandled(err: unknown): void {
  if (err && typeof err === 'object') {
    (err as ApiErrorLike).limitHandled = true;
  }
}

export function isLimitHandled(err: unknown): boolean {
  return !!(err as ApiErrorLike)?.limitHandled;
}

export function parseLimitDetailFromResponse(err: unknown): LimitReachedPayload | null {
  const detail = (err as ApiErrorLike)?.response?.data?.detail;
  if ((err as ApiErrorLike)?.response?.status !== 402) {
    return null;
  }
  if (detail && typeof detail === 'object' && detail !== null) {
    const d = detail as {
      error?: string;
      current_usage?: number;
      limit?: number;
      feature?: string;
      upgrade_url?: string;
      unit?: string;
      limit_minutes?: number;
    };
    const unitRaw = (d.unit || '').toLowerCase();
    const unit: LimitUsageUnit | null =
      unitRaw === 'seconds' ? 'seconds' : unitRaw === 'count' ? 'count' : null;
    return {
      message: d.error || 'Plan limit reached',
      current: d.current_usage ?? null,
      limit: d.limit ?? null,
      feature: d.feature ?? null,
      upgradeUrl: d.upgrade_url || '/billing',
      unit,
      limitMinutes: typeof d.limit_minutes === 'number' ? d.limit_minutes : null,
    };
  }
  if (typeof detail === 'string' && detail.trim()) {
    return { message: detail.trim(), upgradeUrl: '/billing' };
  }
  return { message: 'Plan limit reached', upgradeUrl: '/billing' };
}

/** Returns true if a limit modal was shown (caller should skip generic toast). */
export function handleLimitError(err: unknown): boolean {
  const payload = parseLimitDetailFromResponse(err);
  if (!payload) return false;
  showLimitReached(payload);
  markLimitHandled(err);
  return true;
}

/** Turn FastAPI `detail` (string, object, or validation array) into display text. */
export function detailToMessage(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail.trim()) return detail.trim();
  if (Array.isArray(detail)) {
    const parts = detail.map((item) => {
      if (item && typeof item === 'object' && 'msg' in item) {
        return String((item as { msg?: string }).msg);
      }
      return String(item);
    });
    return parts.filter(Boolean).join('; ') || fallback;
  }
  if (detail && typeof detail === 'object') {
    const d = detail as { error?: string; message?: string; detail?: string };
    return d.error || d.message || d.detail || fallback;
  }
  return fallback;
}

export function getApiErrorMessage(err: unknown, fallback: string): string {
  const detail = (err as ApiErrorLike)?.response?.data?.detail;
  return detailToMessage(detail, fallback);
}

/**
 * Safe API error UX: limit modal for 402 (once), string toast otherwise.
 * Never pass raw `detail` objects to toast — that crashes React.
 */
export function handleApiError(err: unknown, fallback: string, options?: { duration?: number }): void {
  const status = (err as ApiErrorLike)?.response?.status;
  if (status === 402) {
    if (!isLimitHandled(err)) handleLimitError(err);
    return;
  }
  toast.error(getApiErrorMessage(err, fallback), options);
}

/** @deprecated Prefer handleApiError — kept for callers that only need a string. */
export function formatApiErrorDetail(err: unknown, fallback: string): string {
  if ((err as ApiErrorLike)?.response?.status === 402) return '';
  return getApiErrorMessage(err, fallback);
}
