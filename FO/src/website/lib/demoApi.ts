import {
  normalizeEmbedProduct,
  type EmbedProduct,
} from '../../components/embed/EmbedProductCard';

const API_BASE = import.meta.env.VITE_API_URL || '/api';

export type { EmbedProduct };

export const LIVE_CHAT_AGENT_IDS = new Set(['customer-support', 'ecommerce-order-taker']);

export type DemoPublicConfig = {
  enabled: boolean;
  chat_agent_ids: string[];
  voice_agent_ids: string[];
  whatsapp_enabled?: boolean;
};

export type DemoWhatsAppLink = {
  url: string;
  phone_display: string;
  agent_id: string;
  prefill_message: string;
};

const SESSION_KEY_PREFIX = 'advancall_demo_session_';

export function getDemoSessionId(agentId: string): string | null {
  try {
    return localStorage.getItem(`${SESSION_KEY_PREFIX}${agentId}`);
  } catch {
    return null;
  }
}

export function setDemoSessionId(agentId: string, sessionId: string): void {
  try {
    localStorage.setItem(`${SESSION_KEY_PREFIX}${agentId}`, sessionId);
  } catch {
    /* ignore */
  }
}

export async function fetchDemoConfig(): Promise<DemoPublicConfig> {
  const res = await fetch(`${API_BASE}/public/demo/config`);
  if (!res.ok) {
    return { enabled: false, chat_agent_ids: [], voice_agent_ids: [], whatsapp_enabled: false };
  }
  return res.json();
}

export async function startDemoWhatsApp(params: {
  agentId: string;
  phone: string;
  countryDialCode: string;
}): Promise<{ status: string; message: string; template_used: boolean }> {
  const res = await fetch(`${API_BASE}/public/demo/whatsapp/start`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      agent_id: params.agentId,
      phone: params.phone,
      country_dial_code: params.countryDialCode,
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const msg = typeof detail === 'string' ? detail : 'Could not start WhatsApp demo.';
    throw new Error(msg);
  }
  return data;
}

export async function fetchDemoWhatsAppLink(agentId: string): Promise<DemoWhatsAppLink> {
  const res = await fetch(
    `${API_BASE}/public/demo/whatsapp-link?${new URLSearchParams({ agent_id: agentId })}`,
  );
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const msg = typeof detail === 'string' ? detail : 'WhatsApp demo is not available right now.';
    throw new Error(msg);
  }
  return data as DemoWhatsAppLink;
}

export async function sendDemoChat(params: {
  agentId: string;
  message: string;
  sessionId?: string | null;
}): Promise<{ answer: string; session_id: string; products: EmbedProduct[] }> {
  const res = await fetch(`${API_BASE}/public/demo/chat`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      agent_id: params.agentId,
      message: params.message,
      session_id: params.sessionId || undefined,
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const msg =
      typeof detail === 'string'
        ? detail
        : Array.isArray(detail)
          ? detail.map((d: { msg?: string }) => d.msg).filter(Boolean).join(', ')
          : 'Could not send your message.';
    throw new Error(msg || 'Could not send your message.');
  }
  const products = Array.isArray(data.products)
    ? data.products.map((p: Record<string, unknown>) => normalizeEmbedProduct(p))
    : [];
  return { ...data, products };
}

export async function startDemoCall(params: {
  agentId: string;
  phone: string;
  countryDialCode: string;
  email: string;
}): Promise<{ call_id: string; status: string }> {
  const res = await fetch(`${API_BASE}/public/demo/call`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      agent_id: params.agentId,
      phone: params.phone,
      country_dial_code: params.countryDialCode,
      email: params.email,
    }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = data.detail;
    const msg = typeof detail === 'string' ? detail : 'Could not start your call.';
    throw new Error(msg);
  }
  return data;
}

export async function fetchDemoCallStatus(callId: string): Promise<string> {
  const res = await fetch(`${API_BASE}/public/demo/call/${encodeURIComponent(callId)}`);
  if (!res.ok) {
    throw new Error('Could not check call status.');
  }
  const data = await res.json();
  return data.status as string;
}

export const DEMO_CALL_TERMINAL = new Set([
  'completed',
  'failed',
  'no_answer',
  'busy',
  'voicemail',
]);
