import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Loader2, Send, ShieldBan, ShieldCheck, X } from 'lucide-react';
import toast from 'react-hot-toast';
import { chatConversationApi, chatProjectApi } from '../../services/api';
import { cn } from '../../lib/utils';
import { useChatScroll } from '../../hooks/useChatScroll';
import { ChatMessageContent } from './ChatMessageContent';
import {
  EmbedProductCard,
  ProductDetailModal,
  normalizeEmbedProduct,
  type EmbedProduct,
} from '../embed/EmbedProductCard';
import type { ChatConversationDetail, ChatMessage } from '../../types';

type Props = {
  projectId: string;
  conversationId: string;
  onClose: () => void;
  /** Deep link to Chat Records for this conversation (same project). */
  recordsHref?: string;
};

const DEFAULT_PRIMARY = '#6366f1';

function parseMessageProducts(raw: Record<string, unknown>[] | null | undefined): EmbedProduct[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .map((p) => normalizeEmbedProduct(p))
    .filter((p) => p.id && p.name);
}

export default function LiveChatModal({ projectId, conversationId, onClose, recordsHref }: Props) {
  const [detail, setDetail] = useState<ChatConversationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [reply, setReply] = useState('');
  const [sending, setSending] = useState(false);
  const [primaryColor, setPrimaryColor] = useState(DEFAULT_PRIMARY);
  const [detailProduct, setDetailProduct] = useState<EmbedProduct | null>(null);
  const [blocking, setBlocking] = useState(false);
  const { scrollRef, onScroll, forceScrollToBottom } = useChatScroll(detail?.messages.length ?? 0);

  useEffect(() => {
    chatProjectApi
      .get(projectId)
      .then(({ data }) => {
        const c = data.embed_color || DEFAULT_PRIMARY;
        setPrimaryColor(c.startsWith('#') ? c : `#${c}`);
      })
      .catch(() => setPrimaryColor(DEFAULT_PRIMARY));
  }, [projectId]);

  const load = async () => {
    try {
      const { data } = await chatConversationApi.get(projectId, conversationId);
      setDetail(data);
    } catch {
      toast.error('Failed to load conversation');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, [projectId, conversationId]);

  const sendReply = async () => {
    const text = reply.trim();
    if (!text || sending) return;
    setSending(true);
    try {
      await chatConversationApi.sendMessage(projectId, conversationId, text);
      setReply('');
      forceScrollToBottom();
      await load();
    } catch {
      toast.error('Failed to send message');
    } finally {
      setSending(false);
    }
  };

  const resolveHandoff = async () => {
    try {
      await chatConversationApi.resolveHandoff(projectId, conversationId);
      toast.success('Handoff resolved — AI can reply again');
      await load();
    } catch {
      toast.error('Failed to resolve handoff');
    }
  };

  const toggleBlock = async () => {
    if (!detail || detail.channel !== 'whatsapp') return;
    setBlocking(true);
    try {
      if (detail.is_customer_blocked) {
        await chatConversationApi.unblockCustomer(projectId, conversationId);
        toast.success('Number unblocked');
      } else {
        await chatConversationApi.blockCustomer(projectId, conversationId);
        toast.success('Number blocked — no inbound or outbound WhatsApp');
      }
      await load();
    } catch {
      toast.error('Failed to update block status');
    } finally {
      setBlocking(false);
    }
  };

  const renderMessage = (m: ChatMessage) => {
    const products = parseMessageProducts(m.products);
    const hasProducts = products.length > 0 && (m.sender_type === 'ai' || m.sender_type === 'human');

    return (
      <div
        key={m.id}
        className={cn(
          'flex',
          m.sender_type === 'customer' ? 'justify-start' : 'justify-end',
        )}
      >
        <div
          className={cn(
            hasProducts ? 'max-w-[92%] w-full' : 'max-w-[80%]',
            'rounded-xl px-3 py-2 text-sm',
            m.sender_type === 'customer' && 'bg-gray-100 dark:bg-gray-800 text-gray-900 dark:text-gray-100',
            m.sender_type === 'ai' && 'bg-primary-100 dark:bg-primary-900/40 text-primary-900 dark:text-primary-100',
            m.sender_type === 'human' && 'bg-emerald-100 dark:bg-emerald-900/40 text-emerald-900 dark:text-emerald-100',
          )}
        >
          <p className="text-[10px] uppercase font-semibold opacity-60 mb-0.5">{m.sender_type}</p>
          {m.sender_type === 'ai' ? (
            <ChatMessageContent content={m.body} />
          ) : (
            <p className="whitespace-pre-wrap m-0">{m.body}</p>
          )}
          {hasProducts && (
            <div className="mt-2 space-y-2">
              {products.map((p) => (
                <EmbedProductCard
                  key={p.id}
                  product={p}
                  primaryColor={primaryColor}
                  onViewDetails={setDetailProduct}
                />
              ))}
            </div>
          )}
        </div>
      </div>
    );
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
      <div className="relative bg-white dark:bg-gray-900 rounded-2xl shadow-xl w-full max-w-2xl max-h-[85vh] flex flex-col border border-gray-200 dark:border-gray-700">
        {detailProduct && (
          <ProductDetailModal
            product={detailProduct}
            primaryColor={primaryColor}
            onClose={() => setDetailProduct(null)}
          />
        )}

        <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200 dark:border-gray-700">
          <div>
            <h3 className="font-semibold text-gray-900 dark:text-white">Live chat</h3>
            <p className="text-xs text-gray-500">
              {detail?.customer_phone || detail?.customer_label || 'Visitor'}
              {' · '}
              {detail?.channel}
            </p>
          </div>
          <div className="flex items-center gap-2">
            {recordsHref && (
              <Link
                to={recordsHref}
                onClick={onClose}
                className="btn-secondary text-xs py-1.5 hidden sm:inline-flex"
              >
                Open in records
              </Link>
            )}
            {detail?.channel === 'whatsapp' && (
              <button
                type="button"
                onClick={toggleBlock}
                disabled={blocking}
                className="btn-secondary text-xs py-1.5 inline-flex items-center gap-1"
              >
                {blocking ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : detail.is_customer_blocked ? (
                  <ShieldCheck className="w-3.5 h-3.5" />
                ) : (
                  <ShieldBan className="w-3.5 h-3.5" />
                )}
                {detail.is_customer_blocked ? 'Unblock' : 'Block'}
              </button>
            )}
            {detail && (detail.status === 'handoff_pending' || detail.status === 'human_active') && (
              <button type="button" onClick={resolveHandoff} className="btn-secondary text-xs py-1.5">
                End live chat
              </button>
            )}
            <button type="button" onClick={onClose} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800">
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        <div
          ref={scrollRef}
          onScroll={onScroll}
          className="flex-1 overflow-y-auto overscroll-contain p-4 space-y-3 min-h-[280px]"
        >
          {loading ? (
            <div className="flex justify-center py-12">
              <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
            </div>
          ) : (
            detail?.messages.map(renderMessage)
          )}
        </div>

        <div className="p-4 border-t border-gray-200 dark:border-gray-700 flex gap-2">
          <input
            type="text"
            value={reply}
            onChange={(e) => setReply(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && sendReply()}
            placeholder="Type a message to the customer..."
            className="input-field flex-1"
          />
          <button type="button" onClick={sendReply} disabled={sending || !reply.trim()} className="btn-primary px-4">
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
          </button>
        </div>
      </div>
    </div>
  );
}
