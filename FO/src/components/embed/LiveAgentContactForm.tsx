import { useState } from 'react';
import { Loader2 } from 'lucide-react';

const API_BASE = import.meta.env.VITE_API_URL || '/api';

type Props = {
  tenantId: string;
  projectId: string;
  sessionId?: string;
  conversationId?: string;
  primaryColor?: string;
  compact?: boolean;
  onSuccess?: (answer: string, handoffActive: boolean) => void;
};

export default function LiveAgentContactForm({
  tenantId,
  projectId,
  sessionId,
  conversationId,
  primaryColor = '#6366f1',
  compact = false,
  onSuccess,
}: Props) {
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  const submit = async () => {
    if (!email.trim() || !phone.trim() || submitting) return;
    setSubmitting(true);
    setError(null);
    try {
      const res = await fetch(`${API_BASE}/embed/live-agent-contact`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tenant_id: tenantId,
          project_id: projectId,
          email: email.trim(),
          phone: phone.trim(),
          session_id: sessionId || undefined,
          conversation_id: conversationId || undefined,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Could not submit contact details');
      setDone(true);
      onSuccess?.(data.answer || 'Thank you.', !!data.handoff_active);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : 'Something went wrong');
    } finally {
      setSubmitting(false);
    }
  };

  if (done) {
    return (
      <p className="text-xs text-gray-600 dark:text-gray-300 py-1">
        Contact details received. Our team will follow up soon.
      </p>
    );
  }

  return (
    <div
      className={`rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800/80 ${
        compact ? 'p-2.5 mt-2' : 'p-4'
      }`}
    >
      <p className="text-xs font-medium text-gray-800 dark:text-gray-100 mb-2">
        Live agent — email &amp; phone (both required)
      </p>
      <div className="space-y-2">
        <input
          type="email"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          placeholder="you@company.com"
          className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-lg bg-transparent"
        />
        <input
          type="tel"
          value={phone}
          onChange={(e) => setPhone(e.target.value)}
          placeholder="+1 555 123 4567"
          className="w-full px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 rounded-lg bg-transparent"
        />
        <button
          type="button"
          onClick={submit}
          disabled={submitting || !email.trim() || !phone.trim()}
          className="w-full py-2 text-sm font-medium text-white rounded-lg disabled:opacity-50 flex items-center justify-center gap-2"
          style={{ backgroundColor: primaryColor }}
        >
          {submitting ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
          Notify our team
        </button>
      </div>
      {error && <p className="text-xs text-red-500 mt-2">{error}</p>}
    </div>
  );
}
