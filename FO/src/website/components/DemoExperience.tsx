import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import {
  Loader2,
  MessageCircle,
  Mic2,
  PhoneCall,
  Send,
  Volume2,
  Zap,
} from 'lucide-react';
import { demoAgents, type DemoAgent } from '../data/demoAgents';
import { EmbedProductCard, type EmbedProduct } from '../../components/embed/EmbedProductCard';
import {
  DEMO_CALL_TERMINAL,
  fetchDemoCallStatus,
  fetchDemoConfig,
  getDemoSessionId,
  startDemoWhatsApp,
  LIVE_CHAT_AGENT_IDS,
  sendDemoChat,
  setDemoSessionId,
  startDemoCall,
} from '../lib/demoApi';
import { dialCodeForCountry, getPhoneCountryOptions } from '../../utils/phoneCountryOptions';

type Mode = 'chat' | 'call' | 'whatsapp';

function WhatsAppIcon({ className }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="currentColor" aria-hidden>
      <path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347m-5.421 7.403h-.004a9.87 9.87 0 01-5.031-1.378l-.361-.214-3.741.982.998-3.648-.235-.374a9.86 9.86 0 01-1.51-5.26c.001-5.45 4.436-9.884 9.888-9.884 2.64 0 5.122 1.03 6.988 2.898a9.825 9.825 0 012.893 6.994c-.003 5.45-4.435 9.884-9.885 9.884m8.413-18.297A11.815 11.815 0 0012.05 0C5.495 0 .16 5.335.157 11.892c0 2.096.547 4.142 1.588 5.945L.057 24l6.305-1.654a11.882 11.882 0 005.683 1.448h.005c6.554 0 11.89-5.335 11.893-11.893a11.821 11.821 0 00-3.48-8.413z" />
    </svg>
  );
}
type ChatMessage = {
  from: 'agent' | 'user';
  text: string;
  time: string;
  products?: EmbedProduct[];
};

function formatTime() {
  return new Date().toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' });
}

function seedMessages(agent: DemoAgent): ChatMessage[] {
  return [{ from: 'agent', text: agent.greeting, time: formatTime() }];
}

const DEFAULT_CALL_AGENT_ID = demoAgents[0].id;
const DEFAULT_CHAT_AGENT_ID =
  demoAgents.find((a) => LIVE_CHAT_AGENT_IDS.has(a.id))?.id ?? 'customer-support';

function resolveDemoAgentSlug(raw: string | undefined): string | null {
  if (!raw) return null;
  const slug = decodeURIComponent(raw).trim().toLowerCase().replace(/\s+/g, '-');
  const hit = demoAgents.find((a) => a.id === slug);
  return hit ? hit.id : null;
}

export default function DemoExperience() {
  const navigate = useNavigate();
  const { agentSlug } = useParams<{ agentSlug?: string }>();
  const [mode, setMode] = useState<Mode>('call');
  const [activeId, setActiveId] = useState(
    () => resolveDemoAgentSlug(agentSlug) ?? DEFAULT_CALL_AGENT_ID,
  );
  const [messagesByAgent, setMessagesByAgent] = useState<Record<string, ChatMessage[]>>(() =>
    Object.fromEntries(demoAgents.map((a) => [a.id, seedMessages(a)])),
  );
  const [draft, setDraft] = useState('');
  const [phone, setPhone] = useState('');
  const [visitorEmail, setVisitorEmail] = useState('');
  const [countryIso, setCountryIso] = useState('US');
  const phoneCountryOptions = useMemo(() => getPhoneCountryOptions(), []);
  const [callStatus, setCallStatus] = useState('Ready when you are  -  pick an agent and enter your number.');
  const [isCalling, setIsCalling] = useState(false);
  const [activeCallId, setActiveCallId] = useState<string | null>(null);
  const [demoLive, setDemoLive] = useState(false);
  const [whatsappLive, setWhatsappLive] = useState(false);
  const [chatLoading, setChatLoading] = useState(false);
  const [callSubmitting, setCallSubmitting] = useState(false);
  const [whatsappOpening, setWhatsappOpening] = useState(false);
  const [whatsappSent, setWhatsappSent] = useState(false);
  const [whatsappStatus, setWhatsappStatus] = useState(
    'Enter your WhatsApp number  -  we send a welcome message on the demo business line.',
  );

  const rosterAgents = useMemo(
    () =>
      mode === 'chat' || mode === 'whatsapp'
        ? demoAgents.filter((a) => LIVE_CHAT_AGENT_IDS.has(a.id))
        : demoAgents,
    [mode],
  );

  const agent = useMemo(
    () => demoAgents.find((a) => a.id === activeId) ?? demoAgents[0],
    [activeId],
  );
  const messages = messagesByAgent[agent.id] ?? seedMessages(agent);
  const chatThreadRef = useRef<HTMLDivElement>(null);
  const chatLive = demoLive && LIVE_CHAT_AGENT_IDS.has(agent.id);

  useEffect(() => {
    fetchDemoConfig().then((cfg) => {
      setDemoLive(cfg.enabled);
      setWhatsappLive(Boolean(cfg.enabled && cfg.whatsapp_enabled));
    });
  }, []);

  useEffect(() => {
    const fromRoute = resolveDemoAgentSlug(agentSlug);
    if (fromRoute) setActiveId(fromRoute);
  }, [agentSlug]);

  useEffect(() => {
    const hash = window.location.hash;
    if (hash.startsWith('#agent-')) {
      const id = hash.slice('#agent-'.length);
      if (demoAgents.some((a) => a.id === id)) setActiveId(id);
    }
  }, []);

  useEffect(() => {
    if (mode !== 'chat') return;
    const el = chatThreadRef.current;
    if (!el) return;
    el.scrollTop = el.scrollHeight;
  }, [mode, agent.id, messages]);

  useEffect(() => {
    if (!activeCallId || !isCalling) return;
    let cancelled = false;
    const poll = async () => {
      try {
        const status = await fetchDemoCallStatus(activeCallId);
        if (cancelled) return;
        if (status === 'ringing' || status === 'initiated') {
          setCallStatus(`${agent.name} is ringing your phone…`);
        } else if (status === 'in_progress') {
          setCallStatus(`You're connected with ${agent.name}.`);
        } else if (DEMO_CALL_TERMINAL.has(status)) {
          setIsCalling(false);
          setActiveCallId(null);
          if (status === 'completed') {
            setCallStatus(`Thanks for trying ${agent.name}. Hope you enjoyed the demo!`);
          } else if (status === 'no_answer') {
            setCallStatus('No answer  -  check your number and try again.');
          } else {
            setCallStatus('Call ended. Try again or pick another agent.');
          }
        }
      } catch {
        /* keep polling */
      }
    };
    poll();
    const t = window.setInterval(poll, 3000);
    return () => {
      cancelled = true;
      window.clearInterval(t);
    };
  }, [activeCallId, isCalling, agent.name]);

  function selectAgent(id: string) {
    setActiveId(id);
    if (demoAgents.some((a) => a.id === id)) {
      navigate(`/demo/${id}`, { replace: true });
    }
    setCallStatus('Ready when you are  -  pick an agent and enter your number.');
    setIsCalling(false);
    setActiveCallId(null);
    setWhatsappSent(false);
    setWhatsappStatus(
      'Enter your WhatsApp number  -  we send a welcome message on the demo business line.',
    );
  }

  function switchMode(next: Mode) {
    setMode(next);
    if (
      (next === 'chat' || next === 'whatsapp') &&
      !LIVE_CHAT_AGENT_IDS.has(activeId)
    ) {
      setActiveId(DEFAULT_CHAT_AGENT_ID);
    }
    if (next === 'whatsapp') {
      setWhatsappSent(false);
      const waAgent =
        demoAgents.find((a) => a.id === activeId && LIVE_CHAT_AGENT_IDS.has(a.id)) ??
        demoAgents.find((a) => a.id === DEFAULT_CHAT_AGENT_ID)!;
      setWhatsappStatus(
        `Enter your WhatsApp number to start with ${waAgent.name} on the demo business line.`,
      );
    }
  }

  async function startWhatsAppDemo() {
    if (!phone.trim()) {
      setWhatsappStatus('Enter your WhatsApp number (with country code).');
      return;
    }
    if (!LIVE_CHAT_AGENT_IDS.has(agent.id)) {
      setWhatsappStatus('WhatsApp demo is only for Customer Support and Ecommerce Order Taker.');
      return;
    }
    if (!whatsappLive) {
      setWhatsappStatus('WhatsApp demo is not configured yet. Use Chat or Call, or contact us.');
      return;
    }
    if (whatsappOpening) return;
    setWhatsappOpening(true);
    setWhatsappStatus(`Sending welcome message for ${agent.name}…`);
    try {
      const data = await startDemoWhatsApp({
        agentId: agent.id,
        phone: phone.trim(),
        countryDialCode: dialCodeForCountry(countryIso),
      });
      setWhatsappSent(true);
      setWhatsappStatus(data.message);
    } catch (err) {
      setWhatsappSent(false);
      setWhatsappStatus(err instanceof Error ? err.message : 'Could not start WhatsApp demo.');
    } finally {
      setWhatsappOpening(false);
    }
  }

  async function sendMessage(e: React.FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text || chatLoading) return;

    if (!chatLive) {
      setMessagesByAgent((prev) => ({
        ...prev,
        [agent.id]: [
          ...(prev[agent.id] ?? seedMessages(agent)),
          { from: 'user', text, time: formatTime() },
          {
            from: 'agent',
            text: LIVE_CHAT_AGENT_IDS.has(agent.id)
              ? 'Live chat is temporarily unavailable. Please try again later or use Call for a voice demo.'
              : `${agent.name} is voice-first on this demo  -  switch to Call for a live conversation, or chat with Customer Support or Ecommerce Order Taker.`,
            time: formatTime(),
          },
        ],
      }));
      setDraft('');
      return;
    }

    setMessagesByAgent((prev) => ({
      ...prev,
      [agent.id]: [
        ...(prev[agent.id] ?? seedMessages(agent)),
        { from: 'user', text, time: formatTime() },
      ],
    }));
    setDraft('');
    setChatLoading(true);

    try {
      const sessionId = getDemoSessionId(agent.id);
      const data = await sendDemoChat({ agentId: agent.id, message: text, sessionId });
      if (data.session_id) {
        setDemoSessionId(agent.id, data.session_id);
      }
      setMessagesByAgent((prev) => ({
        ...prev,
        [agent.id]: [
          ...(prev[agent.id] ?? seedMessages(agent)),
          {
            from: 'agent',
            text: data.answer,
            time: formatTime(),
            products: data.products?.length ? data.products : undefined,
          },
        ],
      }));
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Something went wrong.';
      setMessagesByAgent((prev) => ({
        ...prev,
        [agent.id]: [
          ...(prev[agent.id] ?? seedMessages(agent)),
          { from: 'agent', text: msg, time: formatTime() },
        ],
      }));
    } finally {
      setChatLoading(false);
    }
  }

  async function startCall() {
    if (!phone.trim()) {
      setCallStatus('Enter your phone number to start the live voice demo.');
      return;
    }
    const emailTrim = visitorEmail.trim();
    if (!emailTrim || !emailTrim.includes('@')) {
      setCallStatus('Enter your email address so the agent can confirm it on the call.');
      return;
    }
    if (!demoLive) {
      setCallStatus('Live voice demo is not available right now. Please try again later.');
      return;
    }
    if (callSubmitting) return;

    setCallSubmitting(true);
    setIsCalling(true);
    setCallStatus(`Connecting you with ${agent.name}…`);

    try {
      const data = await startDemoCall({
        agentId: agent.id,
        phone: phone.trim(),
        countryDialCode: dialCodeForCountry(countryIso),
        email: emailTrim,
      });
      setActiveCallId(data.call_id);
      setCallStatus(`${agent.name} is ringing your phone…`);
    } catch (err) {
      setIsCalling(false);
      setActiveCallId(null);
      setCallStatus(err instanceof Error ? err.message : 'Could not start your call.');
    } finally {
      setCallSubmitting(false);
    }
  }

  function playSample() {
    setCallStatus(`Sample preview  -  ${agent.callPitch} Use Call me now for a live call.`);
  }

  return (
    <div className="v5-demo" id="live-demo">
      <div className="v5-demo__glow v5-demo__glow--a" aria-hidden />
      <div className="v5-demo__glow v5-demo__glow--b" aria-hidden />

      <div className="v5-demo__page mx-auto max-w-7xl px-4 sm:px-6">
        <div className="v5-demo__intro">
          <h1 className="v5-demo__title">
            Try all <span className="ws-gradient-text">8 AI agents</span>  -  WhatsApp, chat, or call live
          </h1>
        </div>

        <div className="v5-demo__shell">
        <div className="v5-demo__roster-column">
          <aside className="v5-demo__roster" aria-label="Choose an AI agent">
            <header className="v5-demo__roster-head">
              <h2>Your agents</h2>
              <p>
                {mode === 'chat'
                  ? 'Live chat  -  Customer Support & Ecommerce'
                  : mode === 'whatsapp'
                    ? 'WhatsApp  -  Customer Support & Ecommerce only'
                    : 'Tap to switch  -  each with a unique voice & personality'}
              </p>
            </header>
          <div className="v5-demo__agent-list">
            {rosterAgents.map((a) => (
              <button
                key={a.id}
                type="button"
                className={`v5-demo-agent ${activeId === a.id ? 'v5-demo-agent--active' : ''}`}
                onClick={() => selectAgent(a.id)}
                style={{ '--agent-color': a.color } as React.CSSProperties}
              >
                <span className="v5-demo-agent__photo-wrap">
                  <img src={a.photo} alt="" className="v5-demo-agent__photo" loading="lazy" />
                  {activeId === a.id && <span className="v5-demo-agent__live">Live</span>}
                </span>
                <span className="v5-demo-agent__name">{a.name}</span>
              </button>
            ))}
          </div>
          </aside>
        </div>

        <div className="v5-demo__stage">
          <div className="v5-demo__stage-head">
            <div className="v5-demo__active-agent">
              <img src={agent.photo} alt="" className="v5-demo__active-photo" />
              <div>
                <div className="v5-demo__active-name">{agent.name}</div>
                <div className="v5-demo__active-role">{agent.role}</div>
              </div>
            </div>

            <div className="v5-demo-mode" role="tablist" aria-label="Demo mode">
              {whatsappLive && (
                <button
                  type="button"
                  role="tab"
                  aria-selected={mode === 'whatsapp'}
                  className={
                    mode === 'whatsapp'
                      ? 'v5-demo-mode__btn v5-demo-mode__btn--active v5-demo-mode__btn--whatsapp'
                      : 'v5-demo-mode__btn v5-demo-mode__btn--whatsapp-idle'
                  }
                  onClick={() => switchMode('whatsapp')}
                >
                  <WhatsAppIcon className="h-4 w-4" />
                  WhatsApp
                </button>
              )}
              <button
                type="button"
                role="tab"
                aria-selected={mode === 'chat'}
                className={mode === 'chat' ? 'v5-demo-mode__btn v5-demo-mode__btn--active' : 'v5-demo-mode__btn'}
                onClick={() => switchMode('chat')}
              >
                <MessageCircle className="h-4 w-4" />
                Chat
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={mode === 'call'}
                className={mode === 'call' ? 'v5-demo-mode__btn v5-demo-mode__btn--active' : 'v5-demo-mode__btn'}
                onClick={() => switchMode('call')}
              >
                <PhoneCall className="h-4 w-4" />
                Call
              </button>
            </div>
          </div>

          <div className="v5-demo__panel" role="tabpanel">
            {mode === 'whatsapp' ? (
              <div className="v5-demo-call v5-demo-whatsapp">
                <div className="v5-demo-call__copy">
                  <h3>WhatsApp demo</h3>
                  {whatsappSent ? (
                    <>
                      <p className="v5-demo-whatsapp__success-lead">
                        <strong>Check your WhatsApp.</strong> We sent a welcome message from the Advancall
                        demo account for <strong>{agent.name}</strong>.
                      </p>
                      <ul className="v5-demo-whatsapp__tips">
                        <li>Reply with text  -  same AI as embed chat</li>
                        <li>Send product photos for catalog search (ecommerce agent)</li>
                        <li>Send voice notes  -  transcribed and answered like production</li>
                      </ul>
                      <div className="v5-demo-call__actions">
                        <button
                          type="button"
                          className="v5-demo-call__secondary"
                          onClick={() => {
                            setWhatsappSent(false);
                            setPhone('');
                            setWhatsappStatus(
                              'Enter your WhatsApp number  -  we send a welcome message on the demo business line.',
                            );
                          }}
                        >
                          Use another number
                        </button>
                      </div>
                    </>
                  ) : (
                    <>
                      <p>
                        Same flow as the embed chatbot: enter <strong>your WhatsApp number</strong>, we send
                        an approved welcome message from the demo tenant, then you continue in the WhatsApp app
                        with <strong>{agent.name}</strong>.
                      </p>
                      <div className="v5-demo-call__phone">
                        <select
                          className="v5-demo-call__country"
                          value={countryIso}
                          onChange={(e) => setCountryIso(e.target.value)}
                          aria-label="Country code"
                        >
                          {phoneCountryOptions.map(({ iso, label }) => (
                            <option key={iso} value={iso}>
                              {label}
                            </option>
                          ))}
                        </select>
                        <input
                          type="tel"
                          value={phone}
                          onChange={(e) => setPhone(e.target.value)}
                          placeholder="Your WhatsApp number"
                          aria-label="WhatsApp phone number"
                        />
                      </div>
                      <div className="v5-demo-call__actions">
                        <button
                          type="button"
                          className="v5-demo-call__primary v5-demo-whatsapp__open"
                          onClick={startWhatsAppDemo}
                          disabled={whatsappOpening}
                          style={{ '--agent-color': '#25D366' } as React.CSSProperties}
                        >
                          {whatsappOpening ? (
                            <Loader2 className="h-4 w-4 animate-spin" />
                          ) : (
                            <WhatsAppIcon className="h-4 w-4" />
                          )}
                          Send to my WhatsApp
                        </button>
                      </div>
                    </>
                  )}
                  <p className="v5-demo-call__status">{whatsappStatus}</p>
                </div>
                <div
                  className="v5-demo-call__visual"
                  style={{ '--agent-color': '#25D366' } as React.CSSProperties}
                >
                  <div className="v5-demo-call__rings" aria-hidden>
                    <span />
                    <span />
                    <span />
                  </div>
                  <div
                    className="v5-demo-call__orb"
                    style={{ '--agent-color': '#25D366' } as React.CSSProperties}
                  >
                    <img src={agent.photo} alt="" className="v5-demo-call__orb-photo" />
                    <WhatsAppIcon className="v5-demo-call__orb-icon h-8 w-8" />
                  </div>
                  <div className="v5-demo-call__visual-label">
                    <Zap className="h-3.5 w-3.5" />
                    {agent.name} on WhatsApp
                  </div>
                </div>
              </div>
            ) : mode === 'chat' ? (
              <div className="v5-demo-chat">
                <div className="v5-demo-chat__thread" ref={chatThreadRef}>
                  {messages.map((msg, i) => (
                    <div key={`${agent.id}-${i}`} className={`v5-demo-chat__row v5-demo-chat__row--${msg.from}`}>
                      {msg.from === 'agent' && (
                        <img src={agent.photo} alt="" className="v5-demo-chat__avatar" />
                      )}
                      <div className="v5-demo-chat__content">
                        <div className={`v5-demo-chat__bubble v5-demo-chat__bubble--${msg.from}`}>{msg.text}</div>
                        {msg.from === 'agent' && msg.products && msg.products.length > 0 && (
                          <div className="v5-demo-chat__products">
                            {msg.products.map((p) => (
                              <EmbedProductCard
                                key={p.id}
                                product={p}
                                primaryColor={agent.color}
                                className="v5-demo-chat__product-card"
                                onViewDetails={() => {}}
                              />
                            ))}
                          </div>
                        )}
                        <span className="v5-demo-chat__time">{msg.time}</span>
                      </div>
                    </div>
                  ))}
                  {chatLoading && (
                    <div className="v5-demo-chat__row v5-demo-chat__row--agent">
                      <img src={agent.photo} alt="" className="v5-demo-chat__avatar" />
                      <div className="v5-demo-chat__bubble v5-demo-chat__bubble--agent v5-demo-chat__typing">
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden />
                        <span className="sr-only">Agent is typing</span>
                      </div>
                    </div>
                  )}
                </div>
                <form className="v5-demo-chat__composer" onSubmit={sendMessage}>
                  <input
                    value={draft}
                    onChange={(e) => setDraft(e.target.value)}
                    placeholder={`Message ${agent.name}…`}
                    aria-label={`Message ${agent.name}`}
                    disabled={chatLoading}
                  />
                  <button
                    type="submit"
                    className="v5-demo-chat__send"
                    aria-label="Send message"
                    disabled={chatLoading || !draft.trim()}
                  >
                    <Send className="h-4 w-4" />
                  </button>
                </form>
              </div>
            ) : (
              <div className="v5-demo-call">
                <div className="v5-demo-call__copy">
                  <h3>Live voice demo</h3>
                  <p>{agent.callPitch}</p>
                  <div className="v5-demo-call__phone">
                    <select
                      className="v5-demo-call__country"
                      value={countryIso}
                      onChange={(e) => setCountryIso(e.target.value)}
                      aria-label="Country code"
                    >
                      {phoneCountryOptions.map(({ iso, label }) => (
                        <option key={iso} value={iso}>
                          {label}
                        </option>
                      ))}
                    </select>
                    <input
                      type="tel"
                      value={phone}
                      onChange={(e) => setPhone(e.target.value)}
                      placeholder="Your phone number"
                      aria-label="Phone number"
                    />
                  </div>
                  <div className="v5-demo-call__email">
                    <input
                      type="email"
                      value={visitorEmail}
                      onChange={(e) => setVisitorEmail(e.target.value)}
                      placeholder="Your email address"
                      aria-label="Email address"
                      autoComplete="email"
                    />
                  </div>
                  <div className="v5-demo-call__actions">
                    <button
                      type="button"
                      className="v5-demo-call__primary"
                      onClick={startCall}
                      disabled={callSubmitting}
                      style={{ '--agent-color': agent.color } as React.CSSProperties}
                    >
                      {callSubmitting ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <PhoneCall className="h-4 w-4" />
                      )}
                      Call me now
                    </button>
                    <button type="button" className="v5-demo-call__secondary" onClick={playSample}>
                      <Volume2 className="h-4 w-4" />
                      Sample call
                    </button>
                  </div>
                  <p className="v5-demo-call__status">{callStatus}</p>
                </div>

                <div
                  className={`v5-demo-call__visual ${isCalling ? 'v5-demo-call__visual--active' : ''}`}
                  style={{ '--agent-color': agent.color } as React.CSSProperties}
                >
                  <div className="v5-demo-call__rings" aria-hidden>
                    <span />
                    <span />
                    <span />
                  </div>
                  <div
                    className="v5-demo-call__orb"
                    style={{ '--agent-color': agent.color } as React.CSSProperties}
                  >
                    <img src={agent.photo} alt="" className="v5-demo-call__orb-photo" />
                    <Mic2 className="v5-demo-call__orb-icon" />
                  </div>
                  <div className="v5-demo-call__wave" aria-hidden>
                    {Array.from({ length: 24 }).map((_, i) => (
                      <span key={i} style={{ '--i': i } as React.CSSProperties} />
                    ))}
                  </div>
                  <div className="v5-demo-call__visual-label">
                    <Zap className="h-3.5 w-3.5" />
                    {isCalling ? `${agent.name} connecting…` : `${agent.name} ready for voice`}
                  </div>
                </div>
              </div>
            )}
          </div>
        </div>
        </div>
      </div>
    </div>
  );
}
