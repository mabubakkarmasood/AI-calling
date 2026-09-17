import { useCallback, useEffect, useMemo, useState } from 'react';
import { BarChart3, Loader2, Volume2, VolumeX } from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import type { ChatConversation, ChatProjectStats } from '../../types';
import ConversationTable from '../chat/ConversationTable';
import ChatRecordsChannelTabs, { type ChatRecordsChannel } from '../chat/ChatRecordsChannelTabs';
import AdminChatMonitorModal from './AdminChatMonitorModal';
import { useChatUnreadNotifier } from '../../hooks/useChatUnreadNotifier';
import {
  isChatNotificationSoundEnabled,
  setChatNotificationSoundEnabled,
  unlockChatNotificationSound,
  playChatNotificationSound,
} from '../../utils/chatNotificationSound';

type Props = {
  tenantId: string;
  projectId: string;
  embedColor?: string;
};

function startOfDayISO(dateStr: string): string {
  return new Date(`${dateStr}T00:00:00`).toISOString();
}

function endOfDayISO(dateStr: string): string {
  return new Date(`${dateStr}T23:59:59.999`).toISOString();
}

export default function AdminChatRecordsPanel({ tenantId, projectId, embedColor }: Props) {
  const [conversations, setConversations] = useState<ChatConversation[]>([]);
  const [stats, setStats] = useState<ChatProjectStats | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filterHandoff, setFilterHandoff] = useState(false);
  const [blockingId, setBlockingId] = useState<string | null>(null);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [whatsappNumbersTotal, setWhatsappNumbersTotal] = useState(0);
  const [websiteVisitorsTotal, setWebsiteVisitorsTotal] = useState(0);
  const [activeChannel, setActiveChannel] = useState<ChatRecordsChannel>('whatsapp');
  const [soundEnabled, setSoundEnabled] = useState(isChatNotificationSoundEnabled);

  useChatUnreadNotifier(conversations, soundEnabled);

  const load = useCallback(async () => {
    try {
      const params: {
        handoff_only?: boolean;
        from?: string;
        to?: string;
        limit?: number;
      } = {
        handoff_only: filterHandoff || undefined,
        limit: 500,
      };
      if (dateFrom) params.from = startOfDayISO(dateFrom);
      if (dateTo) params.to = endOfDayISO(dateTo);

      const [convRes, statsRes] = await Promise.all([
        adminApi.listChatPanelConversations(tenantId, projectId, params),
        adminApi.getChatPanelProjectStats(tenantId, projectId),
      ]);
      setConversations(convRes.data.conversations || []);
      setWhatsappNumbersTotal(convRes.data.whatsapp_numbers_total ?? 0);
      setWebsiteVisitorsTotal(convRes.data.website_visitors_total ?? 0);
      setStats(statsRes.data);
    } catch {
      toast.error('Failed to load chat records');
    } finally {
      setLoading(false);
    }
  }, [tenantId, projectId, filterHandoff, dateFrom, dateTo]);

  useEffect(() => {
    setLoading(true);
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [load]);

  const toggleBlock = async (conv: ChatConversation) => {
    setBlockingId(conv.id);
    try {
      if (conv.is_customer_blocked) {
        await adminApi.unblockChatPanelConversation(tenantId, projectId, conv.id);
        toast.success('Number unblocked');
      } else {
        await adminApi.blockChatPanelConversation(tenantId, projectId, conv.id);
        toast.success('Number blocked');
      }
      await load();
    } catch {
      toast.error('Failed to update block status');
    } finally {
      setBlockingId(null);
    }
  };

  const whatsappConversations = useMemo(
    () => conversations.filter((c) => c.channel === 'whatsapp'),
    [conversations],
  );

  const websiteConversations = useMemo(
    () => conversations.filter((c) => c.channel !== 'whatsapp'),
    [conversations],
  );

  const toggleSound = () => {
    unlockChatNotificationSound();
    const next = !soundEnabled;
    setSoundEnabled(next);
    setChatNotificationSoundEnabled(next);
    if (next) playChatNotificationSound();
    toast.success(next ? 'Message sound on' : 'Message sound off');
  };

  const activeRows = activeChannel === 'whatsapp' ? whatsappConversations : websiteConversations;
  const activeEmptyLabel =
    activeChannel === 'whatsapp'
      ? 'No WhatsApp conversations yet.'
      : 'No website visitor chats yet.';

  if (loading && conversations.length === 0) {
    return (
      <div className="flex justify-center py-16">
        <Loader2 className="w-10 h-10 animate-spin text-amber-500" />
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {stats && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {[
            { label: 'Messages today', value: stats.messages_today },
            { label: 'Cache hit rate', value: `${stats.cache_hit_rate}%` },
            { label: 'Pending handoffs', value: stats.pending_handoffs },
            { label: 'Unread', value: stats.staff_unread_total },
          ].map((s) => (
            <div key={s.label} className="rounded-xl border border-gray-200 dark:border-gray-700 p-3 text-center">
              <BarChart3 className="w-4 h-4 mx-auto text-amber-500 mb-1" />
              <p className="text-lg font-bold text-gray-900 dark:text-white">{s.value}</p>
              <p className="text-[10px] text-gray-500 uppercase tracking-wide">{s.label}</p>
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Chat records</h2>
          <p className="text-sm text-gray-500">
            Choose WhatsApp or Website — monitor client ↔ customer chats with optional message sound.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <button
            type="button"
            onClick={toggleSound}
            className="btn-secondary text-sm flex items-center gap-2 pb-1.5"
            title={soundEnabled ? 'Turn message sound off' : 'Turn message sound on'}
          >
            {soundEnabled ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
            {soundEnabled ? 'Sound on' : 'Sound off'}
          </button>
          <label className="text-sm">
            <span className="block text-xs text-gray-500 mb-1">From</span>
            <input
              type="date"
              value={dateFrom}
              onChange={(e) => setDateFrom(e.target.value)}
              className="input text-sm py-1.5"
            />
          </label>
          <label className="text-sm">
            <span className="block text-xs text-gray-500 mb-1">To</span>
            <input
              type="date"
              value={dateTo}
              onChange={(e) => setDateTo(e.target.value)}
              className="input text-sm py-1.5"
            />
          </label>
          <label className="inline-flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400 pb-1.5">
            <input
              type="checkbox"
              checked={filterHandoff}
              onChange={(e) => setFilterHandoff(e.target.checked)}
              className="rounded border-gray-300"
            />
            Needs human only
          </label>
        </div>
      </div>

      <ChatRecordsChannelTabs
        active={activeChannel}
        onChange={setActiveChannel}
        whatsappTotal={whatsappNumbersTotal}
        websiteTotal={websiteVisitorsTotal}
      />

      {conversations.length === 0 ? (
        <div className="rounded-xl border border-dashed border-gray-200 dark:border-gray-700 py-12 text-center text-gray-500">
          No conversations for this filter.
        </div>
      ) : (
        <section className="flex flex-col min-w-0 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/30 overflow-hidden">
          <div className="p-3 min-h-0 flex-1">
            <ConversationTable
              rows={activeRows}
              emptyLabel={activeEmptyLabel}
              onOpen={setSelectedId}
              onToggleBlock={activeChannel === 'whatsapp' ? toggleBlock : undefined}
              blockingId={blockingId}
              readOnly
              scrollMaxHeight="min(70vh, 640px)"
            />
          </div>
        </section>
      )}

      {selectedId && (
        <AdminChatMonitorModal
          tenantId={tenantId}
          projectId={projectId}
          conversationId={selectedId}
          embedColor={embedColor}
          onClose={() => {
            setSelectedId(null);
            load();
          }}
          onBlockedChange={load}
        />
      )}
    </div>
  );
}
