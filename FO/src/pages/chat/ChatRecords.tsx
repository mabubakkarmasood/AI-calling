import { useCallback, useEffect, useMemo, useState } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { Download, Loader2, Phone, CheckCheck, Search, Volume2, VolumeX, X, Headphones } from 'lucide-react';
import toast from 'react-hot-toast';
import { chatConversationApi, chatProjectApi } from '../../services/api';
import type { ChatConversation } from '../../types';
import ConversationTable from '../../components/chat/ConversationTable';
import ChatRecordsChannelTabs, { type ChatRecordsChannel } from '../../components/chat/ChatRecordsChannelTabs';
import LiveChatModal from '../../components/chat/LiveChatModal';
import ChatProjectStatsPanel from './ChatProjectStatsPanel';
import { useChatUnreadNotifier } from '../../hooks/useChatUnreadNotifier';
import {
  isChatNotificationSoundEnabled,
  setChatNotificationSoundEnabled,
  unlockChatNotificationSound,
  playChatNotificationSound,
} from '../../utils/chatNotificationSound';

function startOfDayISO(dateStr: string): string {
  return new Date(`${dateStr}T00:00:00`).toISOString();
}

function endOfDayISO(dateStr: string): string {
  return new Date(`${dateStr}T23:59:59.999`).toISOString();
}

export default function ChatRecords() {
  const { projectId } = useParams<{ projectId: string }>();
  const [searchParams] = useSearchParams();
  const [conversations, setConversations] = useState<ChatConversation[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [filterHandoff, setFilterHandoff] = useState(false);
  const [blockingId, setBlockingId] = useState<string | null>(null);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [statsRefresh, setStatsRefresh] = useState(0);
  const [markingAllRead, setMarkingAllRead] = useState(false);
  const [exportingWhatsapp, setExportingWhatsapp] = useState(false);
  const [whatsappNumbersTotal, setWhatsappNumbersTotal] = useState(0);
  const [websiteVisitorsTotal, setWebsiteVisitorsTotal] = useState(0);
  const [phoneSearch, setPhoneSearch] = useState('');
  const [phoneQuery, setPhoneQuery] = useState('');
  const [activeChannel, setActiveChannel] = useState<ChatRecordsChannel>('whatsapp');
  const [soundEnabled, setSoundEnabled] = useState(isChatNotificationSoundEnabled);
  const [liveAgentAvailable, setLiveAgentAvailable] = useState(true);
  const [liveAgentSaving, setLiveAgentSaving] = useState(false);

  useChatUnreadNotifier(conversations, soundEnabled);

  useEffect(() => {
    const fromUrl = searchParams.get('conversation');
    if (fromUrl) {
      setSelectedId(fromUrl);
      if (searchParams.get('handoff') === '1') {
        setFilterHandoff(true);
      }
    }
  }, [searchParams]);

  useEffect(() => {
    if (!projectId) return;
    chatProjectApi
      .get(projectId)
      .then(({ data }) => {
        setLiveAgentAvailable(data.live_agent_available !== false);
      })
      .catch(() => {
        /* keep default on */
      });
  }, [projectId]);

  const toggleLiveAgent = async () => {
    if (!projectId || liveAgentSaving) return;
    const next = !liveAgentAvailable;
    setLiveAgentSaving(true);
    try {
      const { data } = await chatProjectApi.update(projectId, { live_agent_available: next });
      setLiveAgentAvailable(data.live_agent_available !== false);
      toast.success(
        next
          ? 'Live agent is on — visitors can queue for handoff'
          : 'Live agent is off — visitors will leave contact details',
      );
    } catch {
      toast.error('Failed to update live agent setting');
    } finally {
      setLiveAgentSaving(false);
    }
  };

  useEffect(() => {
    const t = setTimeout(() => setPhoneQuery(phoneSearch.trim()), 350);
    return () => clearTimeout(t);
  }, [phoneSearch]);

  useEffect(() => {
    if (phoneQuery.length > 0 && activeChannel === 'website') {
      setActiveChannel('whatsapp');
    }
  }, [phoneQuery, activeChannel]);

  const load = useCallback(async () => {
    if (!projectId) return;
    try {
      const params: {
        handoff_only?: boolean;
        from?: string;
        to?: string;
        phone_search?: string;
        limit?: number;
      } = {
        handoff_only: filterHandoff || undefined,
        limit: 500,
      };
      if (dateFrom) params.from = startOfDayISO(dateFrom);
      if (dateTo) params.to = endOfDayISO(dateTo);
      if (phoneQuery) params.phone_search = phoneQuery;

      const { data } = await chatConversationApi.list(projectId, params);
      setConversations(data.conversations || []);
      setWhatsappNumbersTotal(data.whatsapp_numbers_total ?? 0);
      setWebsiteVisitorsTotal(data.website_visitors_total ?? 0);
    } catch {
      toast.error('Failed to load chat records');
    } finally {
      setLoading(false);
    }
  }, [projectId, filterHandoff, dateFrom, dateTo, phoneQuery]);

  useEffect(() => {
    setLoading(true);
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [load]);

  const toggleSound = () => {
    unlockChatNotificationSound();
    const next = !soundEnabled;
    setSoundEnabled(next);
    setChatNotificationSoundEnabled(next);
    if (next) playChatNotificationSound();
    toast.success(next ? 'Message sound on' : 'Message sound off');
  };

  const markAllRead = async () => {
    if (!projectId) return;
    setMarkingAllRead(true);
    try {
      const { data } = await chatConversationApi.markAllRead(projectId);
      toast.success(
        data.marked_read > 0
          ? `Marked ${data.marked_read} conversation(s) as read`
          : 'All caught up - nothing unread',
      );
      setStatsRefresh((n) => n + 1);
      await load();
    } catch {
      toast.error('Failed to mark all as read');
    } finally {
      setMarkingAllRead(false);
    }
  };

  const toggleBlock = async (conv: ChatConversation) => {
    if (!projectId) return;
    setBlockingId(conv.id);
    try {
      if (conv.is_customer_blocked) {
        await chatConversationApi.unblockCustomer(projectId, conv.id);
        toast.success('Number unblocked');
      } else {
        await chatConversationApi.blockCustomer(projectId, conv.id);
        toast.success('Number blocked');
      }
      await load();
    } catch {
      toast.error('Failed to update block status');
    } finally {
      setBlockingId(null);
    }
  };

  const exportWhatsappCsv = async () => {
    if (!projectId) return;
    setExportingWhatsapp(true);
    try {
      const params: { handoff_only?: boolean; from?: string; to?: string } = {};
      if (filterHandoff) params.handoff_only = true;
      if (dateFrom) params.from = startOfDayISO(dateFrom);
      if (dateTo) params.to = endOfDayISO(dateTo);

      const { data } = await chatConversationApi.exportWhatsappCsv(projectId, params);
      const url = URL.createObjectURL(new Blob([data as BlobPart], { type: 'text/csv;charset=utf-8' }));
      const a = document.createElement('a');
      a.href = url;
      a.download = `whatsapp-numbers-${projectId}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      toast.success('WhatsApp numbers exported');
    } catch {
      toast.error('Failed to export WhatsApp numbers');
    } finally {
      setExportingWhatsapp(false);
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

  const searching = phoneQuery.length > 0;

  if (loading && conversations.length === 0 && !searching) {
    return (
      <div className="flex justify-center py-16">
        <Loader2 className="w-10 h-10 animate-spin text-primary-500" />
      </div>
    );
  }

  const activeRows = activeChannel === 'whatsapp' ? whatsappConversations : websiteConversations;
  const activeEmptyLabel =
    activeChannel === 'whatsapp'
      ? searching
        ? `No WhatsApp number matches "${phoneQuery}".`
        : 'No WhatsApp conversations yet.'
      : 'No website visitor chats yet.';

  return (
    <div className="space-y-4">
      <ChatProjectStatsPanel refreshToken={statsRefresh} />

      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Chat records</h2>
          <p className="text-sm text-gray-500">
            Choose WhatsApp or Website — lists refresh every few seconds; enable sound to hear new messages.
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3">
          <button
            type="button"
            onClick={() => void toggleLiveAgent()}
            disabled={liveAgentSaving}
            className={
              liveAgentAvailable
                ? 'btn-primary text-sm flex items-center gap-2 pb-1.5'
                : 'btn-secondary text-sm flex items-center gap-2 pb-1.5 border-amber-500/40 text-amber-800 dark:text-amber-200'
            }
            title={
              liveAgentAvailable
                ? 'Live agent on — click to show busy message and collect contact'
                : 'Live agent off — click to allow live handoff queue'
            }
          >
            {liveAgentSaving ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <Headphones className="w-4 h-4" />
            )}
            {liveAgentAvailable ? 'Live agent on' : 'Live agent off'}
          </button>
          <button
            type="button"
            onClick={toggleSound}
            className="btn-secondary text-sm flex items-center gap-2 pb-1.5"
            title={soundEnabled ? 'Turn message sound off' : 'Turn message sound on'}
          >
            {soundEnabled ? <Volume2 className="w-4 h-4" /> : <VolumeX className="w-4 h-4" />}
            {soundEnabled ? 'Sound on' : 'Sound off'}
          </button>
          <button
            type="button"
            onClick={() => void markAllRead()}
            disabled={markingAllRead}
            className="btn-secondary text-sm flex items-center gap-2 pb-1.5"
          >
            {markingAllRead ? (
              <Loader2 className="w-4 h-4 animate-spin" />
            ) : (
              <CheckCheck className="w-4 h-4" />
            )}
            Mark all as read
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
        websiteDisabled={searching}
      />

      {conversations.length === 0 && !searching ? (
        <div className="card border-dashed py-12 text-center text-gray-500">
          No conversations for this filter. Messages appear here from embed widget and WhatsApp.
        </div>
      ) : (
        <section className="flex flex-col min-w-0 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/30 overflow-hidden">
          {activeChannel === 'whatsapp' && (
            <div className="flex flex-wrap items-center justify-end gap-2 px-4 py-3 border-b border-gray-100 dark:border-gray-800 shrink-0">
              <div className="relative mr-auto">
                <Search className="w-3.5 h-3.5 text-gray-400 absolute left-2.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  type="search"
                  value={phoneSearch}
                  onChange={(e) => setPhoneSearch(e.target.value)}
                  placeholder="Search number"
                  aria-label="Search WhatsApp number"
                  className="input text-xs py-1 pl-8 pr-7 w-44"
                />
                {phoneSearch && (
                  <button
                    type="button"
                    onClick={() => setPhoneSearch('')}
                    aria-label="Clear number search"
                    className="absolute right-2 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
              <button
                type="button"
                onClick={() => void exportWhatsappCsv()}
                disabled={exportingWhatsapp}
                className="btn-secondary text-xs py-1 px-2.5 flex items-center gap-1.5"
              >
                {exportingWhatsapp ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Download className="w-3.5 h-3.5" />
                )}
                Export CSV
              </button>
              <span className="text-xs text-gray-500 flex items-center gap-1">
                <Phone className="w-3.5 h-3.5 text-emerald-500" />
                {searching ? 'Matching numbers' : 'Total numbers'} = {whatsappNumbersTotal.toLocaleString()}
              </span>
            </div>
          )}
          <div className="p-3 min-h-0 flex-1">
            <ConversationTable
              rows={activeRows}
              emptyLabel={activeEmptyLabel}
              onOpen={setSelectedId}
              onToggleBlock={activeChannel === 'whatsapp' ? toggleBlock : undefined}
              blockingId={blockingId}
              scrollMaxHeight="min(70vh, 640px)"
            />
          </div>
        </section>
      )}

      {selectedId && projectId && (
        <LiveChatModal
          projectId={projectId}
          conversationId={selectedId}
          onClose={() => {
            setSelectedId(null);
            load();
          }}
        />
      )}
    </div>
  );
}
