import { useMemo, useState, useEffect } from 'react';
import { dialCodeForCountry, getPhoneCountryOptions } from '../utils/phoneCountryOptions';
import { useOutletContext, useParams } from 'react-router-dom';
import { Phone, CheckCircle, XCircle, Loader2, Send, Wifi, WifiOff, BookOpen } from 'lucide-react';
import toast from 'react-hot-toast';
import { whatsappApi } from '../services/api';
import type { ChatProjectOutletContext } from './chat/ChatProjectLayout';
import WhatsAppSetupGuideModal from '../components/chat/WhatsAppSetupGuideModal';

interface WAStatus {
  enabled: boolean;
  configured: boolean;
  phone_number_id: string;
  business_account_id: string;
  welcome_template_name?: string;
  welcome_template_language?: string;
  effective_welcome_template?: string;
  effective_welcome_template_language?: string;
  platform_default_welcome_template?: string;
  platform_default_welcome_template_language?: string;
  embed_welcome_template?: string;
  embed_welcome_template_language?: string;
  webhook_verify_token?: string;
}

/** Must match Meta template body; {{1}} = company name filled by Khuruf on embed send. */
const EMBED_WELCOME_TEMPLATE_BODY =
  'Hi! Welcome to {{1}}. Reply to this message to browse our product catalog and chat with our AI assistant.';

const DEFAULT_EMBED_TEMPLATE_NAME = 'embed_catalog_welcome';
const DEFAULT_EMBED_TEMPLATE_LANGUAGE = 'en';

interface TestResult {
  status: string;
  phone_number?: string;
  quality_rating?: string;
  verified_name?: string;
  detail?: string;
}

export default function WhatsAppSettings() {
  const { projectId } = useParams<{ projectId?: string }>();
  const outlet = useOutletContext<ChatProjectOutletContext | undefined>();
  const chatProjectId = projectId || outlet?.project?.id;
  const [status, setStatus] = useState<WAStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<TestResult | null>(null);

  const [phoneNumberId, setPhoneNumberId] = useState('');
  const [accessToken, setAccessToken] = useState('');
  const [businessAccountId, setBusinessAccountId] = useState('');
  const [enabled, setEnabled] = useState(false);
  const [welcomeTemplateName, setWelcomeTemplateName] = useState('');
  const [welcomeTemplateLanguage, setWelcomeTemplateLanguage] = useState('');

  const [testCountryIso, setTestCountryIso] = useState('PK');
  const [testPhone, setTestPhone] = useState('');
  const [testMsg, setTestMsg] = useState('');
  const phoneCountryOptions = useMemo(() => getPhoneCountryOptions(), []);
  const [sendingTest, setSendingTest] = useState(false);
  const [guideOpen, setGuideOpen] = useState(false);

  useEffect(() => {
    loadStatus();
  }, [chatProjectId]);

  const loadStatus = async () => {
    try {
      const { data } = await whatsappApi.getStatus(chatProjectId);
      setStatus(data);
      setPhoneNumberId(data.phone_number_id || '');
      setBusinessAccountId(data.business_account_id || '');
      setEnabled(data.enabled);
      setWelcomeTemplateName(data.welcome_template_name || '');
      setWelcomeTemplateLanguage(data.welcome_template_language || '');
    } catch {
      toast.error('Failed to load WhatsApp status');
    } finally {
      setLoading(false);
    }
  };

  const saveConfig = async () => {
    setSaving(true);
    try {
      await whatsappApi.updateConfig({
        whatsapp_phone_number_id: phoneNumberId,
        whatsapp_access_token: accessToken || undefined,
        whatsapp_business_account_id: businessAccountId,
        whatsapp_enabled: enabled,
        whatsapp_welcome_template_name: welcomeTemplateName,
        whatsapp_welcome_template_language: welcomeTemplateLanguage,
        chat_project_id: chatProjectId,
      });
      toast.success('WhatsApp configuration saved');
      setAccessToken('');
      loadStatus();
    } catch {
      toast.error('Failed to save configuration');
    } finally {
      setSaving(false);
    }
  };

  const testConnection = async () => {
    setTesting(true);
    setTestResult(null);
    try {
      const { data } = await whatsappApi.testConnection(chatProjectId);
      setTestResult(data);
    } catch {
      setTestResult({ status: 'error', detail: 'Connection test failed' });
    } finally {
      setTesting(false);
    }
  };

  const sendTestMessage = async () => {
    if (!testPhone.trim() || !testMsg.trim()) return;
    const local = testPhone.replace(/\D/g, '').replace(/^0+/, '');
    if (!local) {
      toast.error('Enter a valid mobile number');
      return;
    }
    const to = `+${dialCodeForCountry(testCountryIso)}${local}`;
    setSendingTest(true);
    try {
      await whatsappApi.sendMessage({ to, message: testMsg, chat_project_id: chatProjectId });
      toast.success(`Test message sent to ${to}`);
    } catch {
      toast.error('Failed to send test message');
    } finally {
      setSendingTest(false);
    }
  };

  const apiBase = import.meta.env.VITE_API_URL || '/api';
  const webhookUrl = apiBase.startsWith('http')
    ? `${apiBase.replace(/\/api\/?$/, '')}/api/whatsapp/webhook`
    : `${typeof window !== 'undefined' ? window.location.origin : ''}/api/whatsapp/webhook`;

  const embedTemplateName =
    status?.effective_welcome_template || status?.embed_welcome_template || DEFAULT_EMBED_TEMPLATE_NAME;
  const embedTemplateLanguage =
    status?.effective_welcome_template_language ||
    status?.embed_welcome_template_language ||
    DEFAULT_EMBED_TEMPLATE_LANGUAGE;
  const platformDefaultTemplate = status?.platform_default_welcome_template || '';
  const platformDefaultLanguage = status?.platform_default_welcome_template_language || 'en';

  if (loading) {
    return (
      <div className="flex justify-center py-16">
        <Loader2 className="w-10 h-10 animate-spin text-primary-500" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {chatProjectId && outlet?.project && (
        <p className="text-sm text-gray-500">
          WhatsApp settings for <strong>{outlet.project.company_name}</strong> — isolated from other chat agents.
        </p>
      )}
      <div className="card">
        <div className="flex items-start gap-3 mb-6 flex-wrap">
          <Phone className="w-6 h-6 text-green-600 shrink-0 mt-0.5" />
          <div className="flex-1 min-w-[12rem]">
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">WhatsApp Business</h2>
            <p className="text-sm text-gray-500">Connect Meta WhatsApp Business API for this agent.</p>
          </div>
          <div className="ml-auto flex items-center gap-2 flex-wrap justify-end">
            <button
              type="button"
              onClick={() => setGuideOpen(true)}
              className="btn-secondary flex items-center gap-2 text-sm py-2"
            >
              <BookOpen className="w-4 h-4 shrink-0" />
              WhatsApp setup guide
            </button>
            {status?.configured ? (
              <span className="flex items-center gap-1 text-sm text-green-600 whitespace-nowrap">
                <CheckCircle className="w-4 h-4" /> Configured
              </span>
            ) : (
              <span className="flex items-center gap-1 text-sm text-gray-400 whitespace-nowrap">
                <XCircle className="w-4 h-4" /> Not configured
              </span>
            )}
          </div>
        </div>

        <WhatsAppSetupGuideModal
          open={guideOpen}
          onClose={() => setGuideOpen(false)}
          webhookUrl={webhookUrl}
          webhookVerifyToken={status?.webhook_verify_token || ''}
          embedTemplateName={embedTemplateName}
          embedTemplateLanguage={embedTemplateLanguage}
          embedTemplateBody={EMBED_WELCOME_TEMPLATE_BODY}
        />

        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium mb-1">Phone Number ID</label>
            <input className="input-field font-mono text-sm" value={phoneNumberId} onChange={(e) => setPhoneNumberId(e.target.value)} placeholder="From Meta Developer Console" />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Access Token</label>
            <input type="password" className="input-field font-mono text-sm" value={accessToken} onChange={(e) => setAccessToken(e.target.value)} placeholder={status?.configured ? 'Leave blank to keep existing' : 'Permanent token'} />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Business Account ID</label>
            <input className="input-field font-mono text-sm" value={businessAccountId} onChange={(e) => setBusinessAccountId(e.target.value)} />
          </div>

          <div className="pt-2 border-t border-gray-100 dark:border-gray-700 space-y-4">
            <div>
              <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Welcome message template</h3>
              <p className="text-xs text-gray-500 mt-1">
                Approved template in <strong>your</strong> Meta WhatsApp account for website embed and first contact
                (outside the 24-hour window). Per project — other agents can use different templates.
              </p>
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Template name</label>
              <input
                className="input-field font-mono text-sm"
                value={welcomeTemplateName}
                onChange={(e) => setWelcomeTemplateName(e.target.value)}
                placeholder={platformDefaultTemplate || 'e.g. embed_catalog_welcome or hello_world'}
              />
            </div>
            <div>
              <label className="block text-sm font-medium mb-1">Template language</label>
              <input
                className="input-field font-mono text-sm"
                value={welcomeTemplateLanguage}
                onChange={(e) => setWelcomeTemplateLanguage(e.target.value)}
                placeholder={platformDefaultLanguage || 'e.g. en_US'}
                maxLength={10}
              />
              <p className="text-xs text-gray-500 mt-1">
                Must match Meta exactly (e.g. <code className="text-xs">en_US</code>). Leave both fields empty to use
                the platform default
                {platformDefaultTemplate ? (
                  <>
                    {' '}
                    (<code className="text-xs">{platformDefaultTemplate}</code> /{' '}
                    <code className="text-xs">{platformDefaultLanguage}</code>)
                  </>
                ) : (
                  ' from server env (if set)'
                )}
                .
              </p>
              {(status?.effective_welcome_template || welcomeTemplateName) && (
                <p className="text-xs text-green-700 dark:text-green-400 mt-2">
                  Active after save:{' '}
                  <code className="text-xs">{embedTemplateName}</code> /{' '}
                  <code className="text-xs">{embedTemplateLanguage}</code>
                </p>
              )}
            </div>
          </div>

          <label className="flex items-center gap-2">
            <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} className="rounded" />
            <span className="text-sm">Enable WhatsApp for {chatProjectId ? 'this project' : 'tenant'}</span>
          </label>
          <div className="flex gap-3 flex-wrap">
            <button type="button" onClick={saveConfig} disabled={saving} className="btn-primary">{saving ? 'Saving...' : 'Save configuration'}</button>
            <button type="button" onClick={testConnection} disabled={testing} className="btn-secondary flex items-center gap-2">
              {testing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Wifi className="w-4 h-4" />}
              Test connection
            </button>
          </div>
          {testResult && (
            <div className={`p-3 rounded-lg text-sm ${testResult.status === 'connected' ? 'bg-green-50 text-green-800' : 'bg-red-50 text-red-800'}`}>
              {testResult.status === 'connected' ? (
                <span className="flex items-center gap-2"><Wifi className="w-4 h-4" /> Connected: {testResult.phone_number} ({testResult.verified_name})</span>
              ) : (
                <span className="flex items-center gap-2"><WifiOff className="w-4 h-4" /> {testResult.detail || 'Error'}</span>
              )}
            </div>
          )}
        </div>
      </div>

      <div className="card">
        <h3 className="font-semibold mb-3 flex items-center gap-2"><Send className="w-4 h-4" /> Send test message</h3>
        <p className="text-xs text-gray-500 mb-3">
          Sends plain text only (not a template). Works if that number messaged your business line within ~24 hours; otherwise
          use Meta templates or the website embed welcome flow. Pick country and enter the mobile number without country code
          (e.g. Pakistan: <span className="font-mono">3247441482</span>). Reply from your phone to test AI auto-replies.
        </p>
        <div className="grid gap-3 sm:grid-cols-3">
          <select
            className="input-field"
            value={testCountryIso}
            onChange={(e) => setTestCountryIso(e.target.value)}
            aria-label="Country"
          >
            {phoneCountryOptions.map(({ iso, label }) => (
              <option key={iso} value={iso}>{label}</option>
            ))}
          </select>
          <input
            className="input-field sm:col-span-1"
            placeholder="Mobile number"
            value={testPhone}
            onChange={(e) => setTestPhone(e.target.value)}
          />
          <input className="input-field sm:col-span-3" placeholder="Message" value={testMsg} onChange={(e) => setTestMsg(e.target.value)} />
        </div>
        <button type="button" onClick={sendTestMessage} disabled={sendingTest} className="btn-secondary mt-3">{sendingTest ? 'Sending...' : 'Send test'}</button>
      </div>
    </div>
  );
}
