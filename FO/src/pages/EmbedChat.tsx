import { useState, useRef, useEffect } from 'react';
import { useParams, useSearchParams } from 'react-router-dom';
import { motion, AnimatePresence } from 'framer-motion';
import { Send, Loader2, MessageCircle, CheckCircle } from 'lucide-react';
import { ChatMessageContent } from '../components/chat/ChatMessageContent';
import { EmbedAvatar } from '../components/embed/EmbedAvatar';
import { WhatsAppIcon, WHATSAPP_GREEN, WHATSAPP_GREEN_DARK } from '../components/embed/WhatsAppIcon';
import { normalizeEmbedAvatarId } from '../components/embed/embedAvatars';
import {
  EmbedProductCard,
  ProductDetailModal,
  type EmbedProduct,
} from '../components/embed/EmbedProductCard';
import LiveAgentContactForm from '../components/embed/LiveAgentContactForm';

const API_BASE = import.meta.env.VITE_API_URL || '/api';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  products?: EmbedProduct[];
}

interface TemplateStyle {
  container: string;
  bubbleUser: string;
  bubbleAssistant: string;
  bubbleLoading: string;
  inputArea: string;
  sendBtn: string;
  chatPadding: string;
  chatGap: string;
  textSize: string;
}

const TEMPLATE_STYLES: Record<string, TemplateStyle> = {
  template_1: {
    container: 'rounded-xl shadow-lg',
    bubbleUser: 'rounded-lg',
    bubbleAssistant: 'rounded-lg',
    bubbleLoading: 'rounded-lg',
    inputArea: 'rounded-lg',
    sendBtn: 'rounded-lg',
    chatPadding: 'p-4',
    chatGap: 'space-y-3',
    textSize: 'text-sm',
  },
  template_2: {
    container: 'rounded-3xl shadow-xl overflow-hidden',
    bubbleUser: 'rounded-2xl rounded-br-sm',
    bubbleAssistant: 'rounded-2xl rounded-bl-sm',
    bubbleLoading: 'rounded-2xl rounded-bl-sm',
    inputArea: 'rounded-full',
    sendBtn: 'rounded-full',
    chatPadding: 'p-4',
    chatGap: 'space-y-3',
    textSize: 'text-sm',
  },
  template_3: {
    container: 'rounded-lg shadow',
    bubbleUser: 'rounded-md',
    bubbleAssistant: 'rounded-md',
    bubbleLoading: 'rounded-md',
    inputArea: 'rounded-md',
    sendBtn: 'rounded-md',
    chatPadding: 'p-2',
    chatGap: 'space-y-1.5',
    textSize: 'text-xs',
  },
  template_4: {
    container: 'rounded-2xl shadow-2xl',
    bubbleUser: 'rounded-xl',
    bubbleAssistant: 'rounded-xl',
    bubbleLoading: 'rounded-xl',
    inputArea: 'rounded-xl',
    sendBtn: 'rounded-xl',
    chatPadding: 'p-4',
    chatGap: 'space-y-3',
    textSize: 'text-sm',
  },
  template_5: {
    container: 'rounded-none shadow-lg min-w-[420px]',
    bubbleUser: 'rounded-lg',
    bubbleAssistant: 'rounded-lg',
    bubbleLoading: 'rounded-lg',
    inputArea: 'rounded-lg',
    sendBtn: 'rounded-lg',
    chatPadding: 'p-4',
    chatGap: 'space-y-3',
    textSize: 'text-sm',
  },
  template_6: {
    container: 'rounded-none shadow-lg w-full max-w-none',
    bubbleUser: 'rounded-lg',
    bubbleAssistant: 'rounded-lg',
    bubbleLoading: 'rounded-lg',
    inputArea: 'rounded-lg',
    sendBtn: 'rounded-lg',
    chatPadding: 'p-4',
    chatGap: 'space-y-3',
    textSize: 'text-sm',
  },
};

type Tab = 'chat' | 'whatsapp';

export default function EmbedChat() {
  const { tenantId } = useParams<{ tenantId: string }>();
  const [searchParams] = useSearchParams();
  const colorParam = searchParams.get('color') || '6366f1';
  const templateParam = searchParams.get('template') || 'template_1';
  const agentParam = searchParams.get('agent') || 'Support';
  const avatarParam = normalizeEmbedAvatarId(searchParams.get('avatar'));
  const projectParam = searchParams.get('project') || '';
  const primaryColor = colorParam.startsWith('#') ? colorParam : `#${colorParam}`;

  const [activeTab, setActiveTab] = useState<Tab>('chat');
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);

  // WhatsApp state
  const EMBED_WHATSAPP_PRODUCT_LIMIT = 5;
  const [products, setProducts] = useState<EmbedProduct[]>([]);
  const [productsLoading, setProductsLoading] = useState(false);
  const [detailProduct, setDetailProduct] = useState<EmbedProduct | null>(null);
  const [whatsappPhone, setWhatsappPhone] = useState('');
  const [whatsappSending, setWhatsappSending] = useState(false);
  const [whatsappSent, setWhatsappSent] = useState(false);
  const [whatsappError, setWhatsappError] = useState<string | null>(null);
  const [sessionId, setSessionId] = useState('');
  const [conversationId, setConversationId] = useState('');
  const [handoffActive, setHandoffActive] = useState(false);
  const [liveAgentFormRequired, setLiveAgentFormRequired] = useState(false);
  const lastPollRef = useRef<string>('');

  useEffect(() => {
    if (!projectParam) return;
    const key = `aicaller_session_${projectParam}`;
    const existing = localStorage.getItem(key);
    if (existing) setSessionId(existing);
  }, [projectParam]);

  // Fill the iframe so the chat panel stretches edge-to-edge (no white gap below input).
  useEffect(() => {
    const html = document.documentElement;
    const body = document.body;
    const root = document.getElementById('root');
    const prev = {
      htmlHeight: html.style.height,
      htmlOverflow: html.style.overflow,
      bodyHeight: body.style.height,
      bodyMargin: body.style.margin,
      bodyOverflow: body.style.overflow,
      rootHeight: root?.style.height ?? '',
    };
    html.style.height = '100%';
    html.style.overflow = 'hidden';
    body.style.height = '100%';
    body.style.margin = '0';
    body.style.overflow = 'hidden';
    if (root) root.style.height = '100%';
    return () => {
      html.style.height = prev.htmlHeight;
      html.style.overflow = prev.htmlOverflow;
      body.style.height = prev.bodyHeight;
      body.style.margin = prev.bodyMargin;
      body.style.overflow = prev.bodyOverflow;
      if (root) root.style.height = prev.rootHeight;
    };
  }, []);

  useEffect(() => {
    if (!tenantId || !projectParam || !sessionId || !handoffActive) return;
    const poll = async () => {
      try {
        const params = new URLSearchParams({
          tenant_id: tenantId,
          project_id: projectParam,
          session_id: sessionId,
        });
        if (lastPollRef.current) params.set('since', lastPollRef.current);
        const res = await fetch(`${API_BASE}/embed/conversation/messages?${params}`);
        if (!res.ok) return;
        const data = await res.json();
        setHandoffActive(!!data.handoff_active);
        for (const m of data.messages || []) {
          if (m.sender_type === 'human') {
            setMessages((prev) => {
              if (prev.some((x) => x.content === m.body && x.role === 'assistant')) return prev;
              return [...prev, { role: 'assistant', content: m.body }];
            });
          }
        }
        if (data.messages?.length) {
          lastPollRef.current = data.messages[data.messages.length - 1].created_at;
        }
      } catch {
        /* ignore poll errors */
      }
    };
    poll();
    const t = setInterval(poll, 3000);
    return () => clearInterval(t);
  }, [tenantId, projectParam, sessionId, handoffActive]);

  const scrollToBottom = () => messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  useEffect(() => { scrollToBottom(); }, [messages]);

  useEffect(() => {
    if (activeTab === 'whatsapp' && tenantId && projectParam && products.length === 0 && !productsLoading) {
      setProductsLoading(true);
      fetch(`${API_BASE}/embed/products/${tenantId}?project=${encodeURIComponent(projectParam)}`)
        .then(r => r.ok ? r.json() : [])
        .then(data => setProducts(Array.isArray(data) ? data.slice(0, EMBED_WHATSAPP_PRODUCT_LIMIT) : []))
        .catch(() => setProducts([]))
        .finally(() => setProductsLoading(false));
    }
  }, [activeTab, tenantId]);

  const sendMessage = async () => {
    const text = input.trim();
    if (!text || !tenantId || !projectParam || loading) return;

    setInput('');
    setMessages((m) => [...m, { role: 'user', content: text }]);
    setLoading(true);
    setError(null);

    try {
      const res = await fetch(`${API_BASE}/embed/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tenant_id: tenantId,
          message: text,
          project_id: projectParam,
          session_id: sessionId || undefined,
        }),
      });
      const data = await res.json();

      if (!res.ok) {
        throw new Error(data.detail || data.message || 'Failed to get response');
      }
      if (data.session_id) {
        setSessionId(data.session_id);
        localStorage.setItem(`aicaller_session_${projectParam}`, data.session_id);
      }
      setHandoffActive(!!data.handoff_active);
      setLiveAgentFormRequired(!!data.live_agent_form_required);
      if (data.conversation_id) setConversationId(data.conversation_id);
      setMessages((m) => [...m, {
        role: 'assistant',
        content: data.answer,
        products: Array.isArray(data.products) && data.products.length > 0 ? data.products : undefined,
      }]);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Something went wrong. Please try again.';
      setError(msg);
      setMessages((m) => [...m, { role: 'assistant', content: `Sorry, ${msg}` }]);
    } finally {
      setLoading(false);
    }
  };

  const startWhatsApp = async () => {
    if (!whatsappPhone.trim() || !tenantId) return;
    setWhatsappSending(true);
    setWhatsappError(null);

    try {
      const res = await fetch(`${API_BASE}/embed/whatsapp/start`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          tenant_id: tenantId,
          phone_number: whatsappPhone.trim(),
          project_id: projectParam,
        }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to start WhatsApp chat');
      setWhatsappSent(true);
    } catch (err: unknown) {
      setWhatsappError(err instanceof Error ? err.message : 'Failed to send WhatsApp message');
    } finally {
      setWhatsappSending(false);
    }
  };

  if (!tenantId || !projectParam) {
    return (
      <div className="flex flex-col items-center justify-center h-full min-h-[300px] bg-gray-50 dark:bg-gray-900 text-gray-600 dark:text-gray-400 p-4">
        <MessageCircle className="w-12 h-12 mb-2 opacity-50" />
        <p>Invalid embed link. A project ID is required in the URL (?project=...).</p>
      </div>
    );
  }

  const ProductCard = ({ p, className = 'mt-2' }: { p: EmbedProduct; className?: string }) => (
    <EmbedProductCard
      product={p}
      primaryColor={primaryColor}
      className={className}
      onViewDetails={setDetailProduct}
    />
  );

  const style = TEMPLATE_STYLES[templateParam] || TEMPLATE_STYLES.template_1;

  return (
    <div
      ref={containerRef}
      className={`relative flex flex-col h-full min-h-0 bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 overflow-hidden ${style.container}`}
      style={{ ['--embed-primary' as string]: primaryColor }}
    >
      {detailProduct && (
        <ProductDetailModal
          product={detailProduct}
          primaryColor={primaryColor}
          onClose={() => setDetailProduct(null)}
        />
      )}
      {/* Header with tabs */}
      <div className="flex-shrink-0 text-white" style={{ backgroundColor: primaryColor }}>
        <div className="px-4 py-3">
          <h2 className="text-sm font-semibold flex items-center gap-2">
            <EmbedAvatar id={avatarParam} size={34} className="flex-shrink-0" />
            {agentParam}
          </h2>
        </div>
        <div className="flex border-t border-white/20">
          <button
            type="button"
            onClick={() => setActiveTab('chat')}
            className={`flex-1 py-2.5 text-xs font-medium flex items-center justify-center gap-1.5 transition-colors ${
              activeTab === 'chat' ? 'bg-white/20' : 'hover:bg-white/10'
            }`}
          >
            <MessageCircle className="w-4 h-4 shrink-0" />
            Chat
          </button>
          <button
            type="button"
            onClick={() => setActiveTab('whatsapp')}
            className="flex-1 py-2.5 text-xs font-medium flex items-center justify-center gap-1.5 text-white transition-opacity"
            style={{
              backgroundColor: activeTab === 'whatsapp' ? WHATSAPP_GREEN_DARK : WHATSAPP_GREEN,
            }}
          >
            <WhatsAppIcon className="w-4 h-4 shrink-0" />
            WhatsApp
          </button>
        </div>
      </div>

      {activeTab === 'chat' ? (
        <>
          {/* Chat messages */}
          <div className={`flex-1 min-h-0 overflow-y-auto ${style.chatPadding} ${style.chatGap}`}>
            {messages.length === 0 && (
              <div className="flex justify-start">
                <motion.div
                  initial={{ opacity: 0, y: 8, scale: 0.95 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  transition={{ duration: 0.4, ease: 'easeOut' }}
                  className={`max-w-[85%] px-3 py-2 bg-gray-100 dark:bg-gray-700 text-gray-900 dark:text-gray-100 ${style.bubbleAssistant} ${style.textSize}`}
                >
                  <motion.p
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ delay: 0.3, duration: 0.3 }}
                  >
                    Hello!
                  </motion.p>
                  <motion.p
                    initial={{ opacity: 0 }}
                    animate={{ opacity: 1 }}
                    transition={{ delay: 0.6, duration: 0.3 }}
                    className="mt-1"
                  >
                    How are you doing? I'm here to help. Ask me anything about our products or services.
                  </motion.p>
                </motion.div>
              </div>
            )}
            {messages.map((msg, i) => (
              <div
                key={i}
                className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
              >
                <div
                  className={`${
                    msg.role === 'assistant' && msg.products && msg.products.length > 0
                      ? 'max-w-[95%] w-full'
                      : 'max-w-[85%]'
                  } px-3 py-2 ${
                    msg.role === 'user'
                      ? `text-white ${style.bubbleUser}`
                      : `bg-gray-100 dark:bg-gray-700 text-gray-900 dark:text-gray-100 ${style.bubbleAssistant}`
                  }`}
                  style={msg.role === 'user' ? { backgroundColor: primaryColor } : undefined}
                >
                  {msg.role === 'assistant' ? (
                    <ChatMessageContent content={msg.content} />
                  ) : (
                    msg.content
                  )}
                  {msg.role === 'assistant' && msg.products && msg.products.length > 0 && (
                    <div className="mt-2 space-y-2">
                      {msg.products.map((p) => (
                        <ProductCard key={p.id || p.name} p={p} />
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))}
            {loading && (
              <div className="flex justify-start">
                <div className={`bg-gray-100 dark:bg-gray-700 px-3 py-2 flex items-center gap-2 text-gray-600 dark:text-gray-300 ${style.bubbleLoading} ${style.textSize}`}>
                  <Loader2 className="w-4 h-4 animate-spin" />
                  Thinking...
                </div>
              </div>
            )}
            {error && (
              <p className="text-xs text-amber-600 dark:text-amber-400 text-center">{error}</p>
            )}
            <div ref={messagesEndRef} />
          </div>

          {liveAgentFormRequired && (
            <div className="flex-shrink-0 px-3 pb-2">
              <LiveAgentContactForm
                tenantId={tenantId}
                projectId={projectParam}
                sessionId={sessionId}
                conversationId={conversationId}
                primaryColor={primaryColor}
                compact
                onSuccess={(answer, handoff) => {
                  setLiveAgentFormRequired(false);
                  setHandoffActive(handoff);
                  setMessages((m) => [...m, { role: 'assistant', content: answer }]);
                }}
              />
            </div>
          )}

          {/* Chat input */}
          <div className="flex-shrink-0 p-3 border-t border-gray-200 dark:border-gray-700">
            <div className="flex gap-2">
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && !e.shiftKey && sendMessage()}
                placeholder="Type your question..."
                className={`flex-1 px-3 py-2 text-sm border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 focus:ring-2 focus:ring-primary-500 focus:border-transparent ${style.inputArea}`}
              />
              <button
                onClick={sendMessage}
                disabled={loading || !input.trim()}
                className={`px-4 py-2 text-white disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2 hover:opacity-90 ${style.sendBtn}`}
                style={{ backgroundColor: primaryColor }}
              >
                {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                Send
              </button>
            </div>
          </div>
        </>
      ) : (
        /* WhatsApp Tab */
        <div className="flex-1 min-h-0 overflow-y-auto overflow-x-hidden">
          <AnimatePresence mode="wait">
            {whatsappSent ? (
              <motion.div
                key="success"
                initial={{ opacity: 0, scale: 0.9 }}
                animate={{ opacity: 1, scale: 1 }}
                className="flex flex-col items-center justify-center h-full p-6 text-center"
              >
                <div className="w-16 h-16 rounded-full flex items-center justify-center mb-4" style={{ backgroundColor: primaryColor + '20' }}>
                  <CheckCircle className="w-8 h-8" style={{ color: primaryColor }} />
                </div>
                <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-2">
                  Check your WhatsApp!
                </h3>
                <p className="text-sm text-gray-600 dark:text-gray-400">
                  We sent you a WhatsApp message. <strong>Reply there</strong> to browse products and chat with our AI.
                </p>
                <button
                  onClick={() => { setWhatsappSent(false); setWhatsappPhone(''); }}
                  className="mt-4 text-sm underline"
                  style={{ color: primaryColor }}
                >
                  Send to another number
                </button>
              </motion.div>
            ) : (
              <motion.div
                key="form"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                className="p-4 min-w-0"
              >
                {/* Product Cards */}
                {productsLoading ? (
                  <div className="flex items-center justify-center py-8">
                    <Loader2 className="w-6 h-6 animate-spin text-gray-400" />
                  </div>
                ) : products.length > 0 ? (
                  <div className="mb-4">
                    <p className="text-xs font-medium text-gray-500 dark:text-gray-400 mb-2 uppercase tracking-wide">
                      Our Products
                    </p>
                    <div className="space-y-3 max-h-[320px] overflow-y-auto pr-1">
                      {products.map((p) => (
                        <ProductCard key={p.id} p={p} className="" />
                      ))}
                    </div>
                  </div>
                ) : null}

                {liveAgentFormRequired && (
                  <LiveAgentContactForm
                    tenantId={tenantId}
                    projectId={projectParam}
                    sessionId={sessionId}
                    conversationId={conversationId}
                    primaryColor={primaryColor}
                    onSuccess={(answer, handoff) => {
                      setLiveAgentFormRequired(false);
                      setHandoffActive(handoff);
                      setActiveTab('chat');
                      setMessages((m) => [...m, { role: 'assistant', content: answer }]);
                    }}
                  />
                )}

                {/* WhatsApp phone input */}
                <div className="border-t border-gray-200 dark:border-gray-700 pt-4 min-w-0">
                  <p className="text-sm font-medium text-gray-900 dark:text-gray-100 mb-1">
                    Continue on WhatsApp
                  </p>
                  <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                    Enter your WhatsApp number with country code (e.g. +1…). We&apos;ll send an approved welcome message — reply on WhatsApp to start chatting.
                  </p>
                  <div className="flex flex-col gap-2 min-w-0">
                    <input
                      type="tel"
                      value={whatsappPhone}
                      onChange={(e) => setWhatsappPhone(e.target.value)}
                      onKeyDown={(e) => e.key === 'Enter' && startWhatsApp()}
                      placeholder="+1 555 123 4567"
                      className="w-full min-w-0 px-3 py-2.5 text-sm border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-800 text-gray-900 dark:text-gray-100 rounded-lg focus:ring-2 focus:border-transparent"
                      style={{ ['--tw-ring-color' as string]: primaryColor }}
                    />
                    <button
                      type="button"
                      onClick={startWhatsApp}
                      disabled={whatsappSending || !whatsappPhone.trim()}
                      className="w-full min-w-0 px-3 py-2.5 text-white rounded-lg disabled:opacity-50 disabled:cursor-not-allowed flex items-center justify-center gap-2 hover:opacity-90 text-sm font-medium"
                      style={{ backgroundColor: WHATSAPP_GREEN }}
                    >
                      {whatsappSending ? (
                        <Loader2 className="w-4 h-4 animate-spin shrink-0" />
                      ) : (
                        <WhatsAppIcon className="w-4 h-4 shrink-0" />
                      )}
                      Subscribe to WhatsApp
                    </button>
                  </div>
                  {whatsappError && (
                    <p className="text-xs text-red-500 mt-2">{whatsappError}</p>
                  )}
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>
      )}
    </div>
  );
}
