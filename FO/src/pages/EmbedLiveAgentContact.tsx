import { useSearchParams } from 'react-router-dom';
import LiveAgentContactForm from '../components/embed/LiveAgentContactForm';

/** Standalone page linked from WhatsApp when a live agent is requested. */
export default function EmbedLiveAgentContact() {
  const [searchParams] = useSearchParams();
  const tenantId = searchParams.get('tenant_id') || '';
  const projectId = searchParams.get('project_id') || '';
  const conversationId = searchParams.get('conversation_id') || '';
  const sessionId = searchParams.get('session_id') || '';
  const color = searchParams.get('color') || '6366f1';
  const primary = color.startsWith('#') ? color : `#${color}`;

  if (!tenantId || !projectId || (!conversationId && !sessionId)) {
    return (
      <div className="min-h-screen flex items-center justify-center p-4 text-sm text-gray-600">
        Invalid link. Open this page from the live agent message in WhatsApp or chat.
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 dark:bg-gray-900 flex items-center justify-center p-4">
      <div className="w-full max-w-md rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 p-6 shadow-lg">
        <h1 className="text-lg font-semibold text-gray-900 dark:text-white mb-1">Contact our team</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
          Enter your email and phone so we can reach you.
        </p>
        <LiveAgentContactForm
          tenantId={tenantId}
          projectId={projectId}
          conversationId={conversationId || undefined}
          sessionId={sessionId || undefined}
          primaryColor={primary}
        />
      </div>
    </div>
  );
}
