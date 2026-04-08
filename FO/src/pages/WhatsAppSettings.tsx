import { useState, useEffect } from 'react';
import { Phone, CheckCircle, XCircle, Loader2, Send, Wifi, WifiOff } from 'lucide-react';
import toast from 'react-hot-toast';
import { whatsappApi } from '../services/api';

interface WAStatus {
  enabled: boolean;
  configured: boolean;
  phone_number_id: string;
  business_account_id: string;
}

interface TestResult {
  status: string;
  phone_number?: string;
  quality_rating?: string;
  verified_name?: string;
  detail?: string;
}

export default function WhatsAppSettings() {
  const [status, setStatus] = useState<WAStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<TestResult | null>(null);

  const [phoneNumberId, setPhoneNumberId] = useState('');
  const [accessToken, setAccessToken] = useState('');
  const [businessAccountId, setBusinessAccountId] = useState('');
  const [enabled, setEnabled] = useState(false);

  // Test send
  const [testPhone, setTestPhone] = useState('');
  const [testMsg, setTestMsg] = useState('');
  const [sendingTest, setSendingTest] = useState(false);

  useEffect(() => {
    loadStatus();
  }, []);

  const loadStatus = async () => {
    try {
      const { data } = await whatsappApi.getStatus();
      setStatus(data);
      setPhoneNumberId(data.phone_number_id || '');
      setBusinessAccountId(data.business_account_id || '');
      setEnabled(data.enabled);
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
      const { data } = await whatsappApi.testConnection();
      setTestResult(data);
    } catch {
      setTestResult({ status: 'error', detail: 'Connection test failed' });
    } finally {
      setTesting(false);
    }
  };

  const sendTestMessage = async () => {
    if (!testPhone.trim() || !testMsg.trim()) return;
    setSendingTest(true);
    try {
      await whatsappApi.sendMessage({ to: testPhone.trim(), message: testMsg.trim() });
      toast.success('Test message sent!');
      setTestMsg('');
    } catch {
      toast.error('Failed to send test message');
    } finally {
      setSendingTest(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 className="w-8 h-8 animate-spin text-gray-400" />
      </div>
    );
  }

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">WhatsApp Integration</h1>
        <p className="text-gray-500 dark:text-gray-400 mt-1">Connect your WhatsApp Business API to chat with visitors.</p>
      </div>

      {/* Status Banner */}
      <div className={`flex items-center gap-3 p-4 rounded-xl border ${status?.configured ? 'bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 dark:border-emerald-800' : 'bg-amber-50 dark:bg-amber-900/20 border-amber-200 dark:border-amber-800'}`}>
        {status?.configured ? (
          <>
            <Wifi className="w-5 h-5 text-emerald-600 dark:text-emerald-400" />
            <div>
              <p className="font-medium text-emerald-800 dark:text-emerald-300">WhatsApp Connected</p>
              <p className="text-sm text-emerald-600 dark:text-emerald-400">{status.enabled ? 'Enabled in embed widget' : 'Connected but disabled in widget'}</p>
            </div>
          </>
        ) : (
          <>
            <WifiOff className="w-5 h-5 text-amber-600 dark:text-amber-400" />
            <div>
              <p className="font-medium text-amber-800 dark:text-amber-300">WhatsApp Not Configured</p>
              <p className="text-sm text-amber-600 dark:text-amber-400">Enter your WhatsApp Business API credentials below.</p>
            </div>
          </>
        )}
      </div>

      {/* Configuration Form */}
      <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-6 space-y-4">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white">API Configuration</h2>

        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Phone Number ID</label>
          <input
            type="text"
            value={phoneNumberId}
            onChange={(e) => setPhoneNumberId(e.target.value)}
            placeholder="e.g., 123456789012345"
            className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm"
          />
          <p className="text-xs text-gray-500 mt-1">Found in Meta Business Suite &gt; WhatsApp &gt; API Setup</p>
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Permanent Access Token</label>
          <input
            type="password"
            value={accessToken}
            onChange={(e) => setAccessToken(e.target.value)}
            placeholder={status?.configured ? '••••••••  (leave blank to keep existing)' : 'Enter your access token'}
            className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm"
          />
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Business Account ID</label>
          <input
            type="text"
            value={businessAccountId}
            onChange={(e) => setBusinessAccountId(e.target.value)}
            placeholder="e.g., 987654321098765"
            className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm"
          />
        </div>

        <div className="flex items-center gap-3 pt-2">
          <label className="relative inline-flex items-center cursor-pointer">
            <input
              type="checkbox"
              checked={enabled}
              onChange={(e) => setEnabled(e.target.checked)}
              className="sr-only peer"
            />
            <div className="w-11 h-6 bg-gray-300 dark:bg-gray-600 peer-checked:bg-emerald-500 rounded-full peer peer-focus:ring-2 peer-focus:ring-emerald-300 after:content-[''] after:absolute after:top-0.5 after:left-[2px] after:bg-white after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:after:translate-x-full" />
          </label>
          <span className="text-sm text-gray-700 dark:text-gray-300">Enable WhatsApp in embed widget</span>
        </div>

        <div className="flex gap-3 pt-2">
          <button
            onClick={saveConfig}
            disabled={saving}
            className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 text-sm font-medium flex items-center gap-2"
          >
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <CheckCircle className="w-4 h-4" />}
            Save Configuration
          </button>
          {status?.configured && (
            <button
              onClick={testConnection}
              disabled={testing}
              className="px-4 py-2 bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300 rounded-lg hover:bg-gray-200 dark:hover:bg-gray-600 disabled:opacity-50 text-sm font-medium flex items-center gap-2"
            >
              {testing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Wifi className="w-4 h-4" />}
              Test Connection
            </button>
          )}
        </div>

        {testResult && (
          <div className={`mt-4 p-3 rounded-lg border text-sm ${testResult.status === 'connected' ? 'bg-emerald-50 dark:bg-emerald-900/20 border-emerald-200 dark:border-emerald-800' : 'bg-red-50 dark:bg-red-900/20 border-red-200 dark:border-red-800'}`}>
            {testResult.status === 'connected' ? (
              <div className="space-y-1">
                <p className="font-medium text-emerald-700 dark:text-emerald-300 flex items-center gap-2">
                  <CheckCircle className="w-4 h-4" /> Connected
                </p>
                {testResult.verified_name && <p className="text-emerald-600 dark:text-emerald-400">Name: {testResult.verified_name}</p>}
                {testResult.phone_number && <p className="text-emerald-600 dark:text-emerald-400">Phone: {testResult.phone_number}</p>}
                {testResult.quality_rating && <p className="text-emerald-600 dark:text-emerald-400">Quality: {testResult.quality_rating}</p>}
              </div>
            ) : (
              <p className="font-medium text-red-700 dark:text-red-300 flex items-center gap-2">
                <XCircle className="w-4 h-4" /> {testResult.detail || 'Connection failed'}
              </p>
            )}
          </div>
        )}
      </div>

      {/* Send Test Message */}
      {status?.configured && status?.enabled && (
        <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-6 space-y-4">
          <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Send Test Message</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Phone Number</label>
              <input
                type="tel"
                value={testPhone}
                onChange={(e) => setTestPhone(e.target.value)}
                placeholder="+1234567890"
                className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm"
              />
            </div>
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Message</label>
              <input
                type="text"
                value={testMsg}
                onChange={(e) => setTestMsg(e.target.value)}
                placeholder="Hello from AI Caller!"
                className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm"
              />
            </div>
          </div>
          <button
            onClick={sendTestMessage}
            disabled={sendingTest || !testPhone.trim() || !testMsg.trim()}
            className="px-4 py-2 bg-green-600 text-white rounded-lg hover:bg-green-700 disabled:opacity-50 text-sm font-medium flex items-center gap-2"
          >
            {sendingTest ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            Send Test
          </button>
        </div>
      )}

      {/* Instructions */}
      <div className="bg-gray-50 dark:bg-gray-800/50 rounded-xl border border-gray-200 dark:border-gray-700 p-6">
        <h3 className="text-sm font-semibold text-gray-900 dark:text-white mb-3">Setup Guide</h3>
        <ol className="space-y-2 text-sm text-gray-600 dark:text-gray-400 list-decimal list-inside">
          <li>Create a Meta Business account at <span className="font-mono text-xs">business.facebook.com</span></li>
          <li>Set up WhatsApp Business API in Meta Business Suite</li>
          <li>Get your Phone Number ID and generate a permanent access token</li>
          <li>Paste credentials above and save</li>
          <li>Enable WhatsApp in the embed widget toggle</li>
          <li>Visitors can now enter their number in your chat widget to continue on WhatsApp</li>
        </ol>
      </div>
    </div>
  );
}
