import { useEffect, useState } from 'react';
import { Eye, Loader2, ShieldBan, ShieldCheck, X } from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import { cn } from '../../lib/utils';
import { useChatScroll } from '../../hooks/useChatScroll';
import { ChatMessageContent } from '../chat/ChatMessageContent';
import {
  EmbedProductCard,
  ProductDetailModal,
  normalizeEmbedProduct,
  type EmbedProduct,
} from '../embed/EmbedProductCard';
import type { ChatConversationDetail, ChatMessage } from '../../types';

type Props = {
  tenantId: string;
  projectId: string;
  conversationId: string;
  embedColor?: string;
  onClose: () => void;
  onBlockedChange?: () => void;
};

const DEFAULT_PRIMARY = '#6366f1';

function parseMessageProducts(raw: Record<string, unknown>[] | null | undefined): EmbedProduct[] {
  if (!Array.isArray(raw)) return [];
  return raw
    .map((p) => normalizeEmbedProduct(p))
    .filter((p) => p.id && p.name);
}

export default function AdminChatMonitorModal({
  tenantId,
  projectId,
  conversationId,
  embedColor,
  onClose,
  onBlockedChange,
}: Props) {
  const [detail, setDetail] = useState<ChatConversationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailProduct, setDetailProduct] = useState<EmbedProduct | null>(null);
  const [blocking, setBlocking] = useState(false);
  const { scrollRef, onScroll } = useChatScroll(detail?.messages.length ?? 0);
  const primaryColor = embedColor?.startsWith('#') ? embedColor : `#${embedColor || DEFAULT_PRIMARY.slice(1)}`;

  const load = async () => {
    try {
      const { data } = await adminApi.getChatPanelConversation(tenantId, projectId, conversationId);
      setDetail(data);
    } catch {
      toast.error('Failed to load conversation');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 5000);
    return () => clearInterval(t);
  }, [tenantId, projectId, conversationId]);

  const toggleBlock = async () => {
    if (!detail || detail.channel !== 'whatsapp') return;
    setBlocking(true);
    try {
      if (detail.is_customer_blocked) {
        await adminApi.unblockChatPanelConversation(tenantId, projectId, conversationId);
        toast.success('Number unblocked');
      } else {
        await adminApi.blockChatPanelConversation(tenantId, projectId, conversationId);
        toast.success('Number blocked');
      }
      await load();
      onBlockedChange?.();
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
        className={cn('flex', m.sender_type === 'customer' ? 'justify-start' : 'justify-end')}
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
            <h3 className="font-semibold text-gray-900 dark:text-white flex items-center gap-2">
              <Eye className="w-4 h-4 text-amber-500" />
              Monitor chat
            </h3>
            <p className="text-xs text-gray-500">
              {detail?.customer_phone || detail?.customer_label || 'Visitor'}
              {' · '}
              {detail?.channel}
              <span className="ml-2 text-amber-600">(read-only)</span>
            </p>
          </div>
          <div className="flex items-center gap-2">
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
          ) : detail?.messages.length ? (
            detail.messages.map(renderMessage)
          ) : (
            <p className="text-sm text-gray-500 text-center py-8">No messages in this conversation yet.</p>
          )}
        </div>

        <div className="p-4 border-t border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/50">
          <p className="text-xs text-gray-500 text-center">
            Admin view — messages refresh every 5 seconds. Client staff replies appear here in real time.
          </p>
        </div>
      </div>
    </div>
  );
}
