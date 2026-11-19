const API_BASE = import.meta.env.VITE_API_URL || '/api';

export type ContactTopic = 'sales' | 'support' | 'partnership' | 'other';

export type ContactSubmitPayload = {
  name: string;
  email: string;
  company?: string;
  topic: ContactTopic;
  message: string;
  source_path?: string;
};

export async function submitWebsiteContact(payload: ContactSubmitPayload): Promise<{ id: string }> {
  const res = await fetch(`${API_BASE}/public/contact/submit`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      ...payload,
      source_path: payload.source_path ?? (typeof window !== 'undefined' ? window.location.pathname : '/contact'),
    }),
  });
  if (!res.ok) {
    let detail = 'Could not send your message. Please try again.';
    try {
      const data = await res.json();
      if (data.detail) {
        detail = typeof data.detail === 'string' ? data.detail : detail;
      }
    } catch {
      /* ignore */
    }
    throw new Error(detail);
  }
  const data = (await res.json()) as { id?: string };
  return { id: data.id || '' };
}
