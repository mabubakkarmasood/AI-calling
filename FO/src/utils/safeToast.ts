/**
 * Ensures react-hot-toast never receives a raw API `detail` object (crashes React).
 * Call once at app startup; tenant pages should still use handleApiError for 402 modals.
 */
import toast from 'react-hot-toast';
import { detailToMessage } from './limitReached';

let installed = false;

function normalizeToastMessage(message: unknown): string {
  if (message == null) return 'Something went wrong';
  if (typeof message === 'string') return message;
  if (typeof message === 'number' || typeof message === 'boolean') return String(message);
  return detailToMessage(message, 'Something went wrong');
}

export function installSafeToast(): void {
  if (installed) return;
  installed = true;
  const original = toast.error.bind(toast);
  toast.error = (message, options) => original(normalizeToastMessage(message), options);
}
