import { useEffect, useState } from 'react';
import {
  CheckCircle,
  XCircle,
  ExternalLink,
  Sheet,
  Calendar,
  Mail,
  Unplug,
  Loader2,
  Key,
  Eye,
  EyeOff,
  X,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { getApiErrorMessage, handleApiError } from '../utils/limitReached';
import { integrationApi, crmApi, tenantApi } from '../services/api';
import type { GoogleIntegrationStatus, CRMStatus, Tenant } from '../types';

// ── CRM brand config ────────────────────────────────────────────────
const CRM_BRANDS = {
  zoho: {
    name: 'Zoho CRM',
    color: 'bg-red-100',
    textColor: 'text-red-700',
    borderColor: 'border-red-200',
    logo: (
      <svg viewBox="0 0 24 24" className="w-7 h-7" fill="none">
        <rect width="24" height="24" rx="4" fill="#E42527" />
        <text x="4" y="17" fontFamily="Arial" fontWeight="bold" fontSize="12" fill="white">Z</text>
      </svg>
    ),
    description: 'Sync leads, contacts, and call outcomes with Zoho CRM.',
    authType: 'oauth' as const,
  },
  salesforce: {
    name: 'Salesforce',
    color: 'bg-blue-100',
    textColor: 'text-blue-700',
    borderColor: 'border-blue-200',
    logo: (
      <svg viewBox="0 0 24 24" className="w-7 h-7" fill="none">
        <rect width="24" height="24" rx="4" fill="#00A1E0" />
        <text x="3" y="17" fontFamily="Arial" fontWeight="bold" fontSize="12" fill="white">Sf</text>
      </svg>
    ),
    description: 'Push leads, log calls as Tasks, and sync data with Salesforce.',
    authType: 'oauth' as const,
  },
  hubspot: {
    name: 'HubSpot',
    color: 'bg-orange-100',
    textColor: 'text-orange-700',
    borderColor: 'border-orange-200',
    logo: (
      <svg viewBox="0 0 24 24" className="w-7 h-7" fill="none">
        <rect width="24" height="24" rx="4" fill="#FF7A59" />
        <text x="3" y="17" fontFamily="Arial" fontWeight="bold" fontSize="12" fill="white">Hs</text>
      </svg>
    ),
    description: 'Sync contacts and log call engagements in HubSpot CRM.',
    authType: 'oauth' as const,
  },
  brevo: {
    name: 'Brevo',
    color: 'bg-indigo-100',
    textColor: 'text-indigo-700',
    borderColor: 'border-indigo-200',
    logo: (
      <svg viewBox="0 0 24 24" className="w-7 h-7" fill="none">
        <rect width="24" height="24" rx="4" fill="#0B996E" />
        <text x="4" y="17" fontFamily="Arial" fontWeight="bold" fontSize="12" fill="white">B</text>
      </svg>
    ),
    description: 'Sync contacts and track call events with Brevo (Sendinblue).',
    authType: 'apikey' as const,
  },
  apollo: {
    name: 'Apollo.io',
    color: 'bg-violet-100',
    textColor: 'text-violet-700',
    borderColor: 'border-violet-200',
    logo: (
      <svg viewBox="0 0 24 24" className="w-7 h-7" fill="none">
        <rect width="24" height="24" rx="4" fill="#6C3FCF" />
        <text x="4" y="17" fontFamily="Arial" fontWeight="bold" fontSize="12" fill="white">A</text>
      </svg>
    ),
    description: 'Sync contacts, enrich lead data, and log call outcomes with Apollo.io.',
    authType: 'apikey' as const,
  },
} as const;

type CRMKey = keyof typeof CRM_BRANDS;

export default function Integrations() {
  const [googleStatus, setGoogleStatus] = useState<GoogleIntegrationStatus | null>(null);
  const [crmStatus, setCrmStatus] = useState<CRMStatus | null>(null);
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [loading, setLoading] = useState(true);
  const [sheetId, setSheetId] = useState('');
  const [sheetName, setSheetName] = useState('Leads');
  const [sheetCallsId, setSheetCallsId] = useState('');
  const [sheetCallsName, setSheetCallsName] = useState('Call Outcomes');
  const [sheetOrdersId, setSheetOrdersId] = useState('');
  const [sheetOrdersName, setSheetOrdersName] = useState('Orders');
  const [saving, setSaving] = useState(false);

  // API key modal (shared by Brevo and Apollo)
  const [apiKeyModalCrm, setApiKeyModalCrm] = useState<CRMKey | null>(null);
  const [apiKeyValue, setApiKeyValue] = useState('');
  const [apiKeyConnecting, setApiKeyConnecting] = useState(false);
  const [showApiKey, setShowApiKey] = useState(false);

  // Google OAuth credentials modal
  const [showGoogleOAuthModal, setShowGoogleOAuthModal] = useState(false);
  const [showGoogleAccountModal, setShowGoogleAccountModal] = useState(false);
  const [googleClientId, setGoogleClientId] = useState('');
  const [googleClientSecret, setGoogleClientSecret] = useState('');
  const [showGoogleSecret, setShowGoogleSecret] = useState(false);
  const [savingGoogleOAuth, setSavingGoogleOAuth] = useState(false);

  // Loading state per CRM button
  const [connectingCrm, setConnectingCrm] = useState<string | null>(null);

  useEffect(() => {
    loadData();
    // Check URL params for callback success
    const params = new URLSearchParams(window.location.search);
    const successCrm = ['zoho', 'salesforce', 'hubspot'].find((k) => params.get(k) === 'connected');
    if (successCrm) {
      toast.success(`${CRM_BRANDS[successCrm as CRMKey].name} connected successfully!`);
      window.history.replaceState({}, '', '/app/integrations');
    }
    if (params.get('google') === 'connected') {
      toast.success('Google Workspace connected successfully!');
      window.history.replaceState({}, '', '/app/integrations');
    }
  }, []);

  const loadData = async () => {
    try {
      const [statusRes, tenantRes, crmRes] = await Promise.all([
        integrationApi.getGoogleStatus(),
        tenantApi.getCurrent(),
        crmApi.getAllStatus(),
      ]);
      setGoogleStatus(statusRes.data);
      setTenant(tenantRes.data);
      setCrmStatus(crmRes.data);
      setSheetId(tenantRes.data.google_sheet_id || '');
      setSheetName(tenantRes.data.google_sheet_name || 'Leads');
      setSheetCallsId(tenantRes.data.google_sheet_calls_id || '');
      setSheetCallsName(tenantRes.data.google_sheet_calls_name || 'Call Outcomes');
      // Load Google OAuth credentials if tenant has custom ones
      if (tenantRes.data.google_client_id) {
        setGoogleClientId(tenantRes.data.google_client_id);
      }
    } catch (err) {
      console.error('Failed to load integration data', err);
    } finally {
      setLoading(false);
    }
  };

  // ── Google handlers ───────────────────────────────────────────────

  const handleConnectGoogle = async () => {
    try {
      const { data } = await integrationApi.getGoogleAuthUrl();
      // Open OAuth flow in popup window
      const width = 600;
      const height = 700;
      const left = window.screenX + (window.outerWidth - width) / 2;
      const top = window.screenY + (window.outerHeight - height) / 2;
      
      const popup = window.open(
        data.auth_url,
        'Google OAuth',
        `width=${width},height=${height},left=${left},top=${top},toolbar=no,menubar=no,scrollbars=yes,resizable=yes`
      );

      if (!popup) {
        toast.error('Popup blocked. Please allow popups for this site.');
        return;
      }

      // Show loading message
      toast.loading('Opening Google sign-in...', { id: 'google-oauth' });

      // Listen for OAuth callback - check popup URL for success
      const checkPopup = setInterval(() => {
        if (popup.closed) {
          clearInterval(checkPopup);
          toast.dismiss('google-oauth');
          // Reload data to check if connection was successful
          setTimeout(() => {
            loadData();
          }, 1000);
        } else {
          try {
            // Check if popup redirected to success page
            const popupUrl = popup.location.href;
            if (popupUrl.includes('/app/integrations?google=connected')) {
              popup.close();
              clearInterval(checkPopup);
              toast.dismiss('google-oauth');
              toast.success('Google Workspace connected successfully!');
              loadData();
            }
          } catch (e) {
            // Cross-origin error is expected during OAuth flow - ignore
          }
        }
      }, 500);
    } catch (err: unknown) {
      const errorMsg = getApiErrorMessage(err, 'Failed to get auth URL');
      if (errorMsg.includes('not configured')) {
        // If platform doesn't have credentials, show configuration modal
        setShowGoogleOAuthModal(true);
        toast.error('Google OAuth not configured. Please contact support or configure your own credentials.');
      } else {
        toast.error(errorMsg);
      }
    }
  };

  const handleSaveGoogleOAuth = async () => {
    if (!googleClientId || !googleClientSecret) {
      toast.error('Please enter both Client ID and Client Secret');
      return;
    }
    setSavingGoogleOAuth(true);
    try {
      await tenantApi.update({
        google_client_id: googleClientId,
        google_client_secret: googleClientSecret,
      });
      toast.success('Google OAuth credentials saved');
      setShowGoogleOAuthModal(false);
      setGoogleClientSecret(''); // Clear secret from UI
      loadData();
      // Automatically proceed to connect after saving credentials
      setTimeout(() => {
        handleConnectGoogle();
      }, 500);
    } catch (err: unknown) {
      handleApiError(err, 'Failed to save credentials');
    } finally {
      setSavingGoogleOAuth(false);
    }
  };

  const handleDisconnectGoogle = async () => {
    if (!confirm('Disconnect Google integration?')) return;
    try {
      await integrationApi.disconnectGoogle();
      toast.success('Google disconnected');
      loadData();
    } catch (err) {
      toast.error('Failed to disconnect');
    }
  };

  const handleSaveSheetConfig = async () => {
    setSaving(true);
    try {
      await tenantApi.update({
        google_sheet_id: sheetId,
        google_sheet_name: sheetName,
        google_sheet_calls_id: sheetCallsId || undefined,
        google_sheet_calls_name: sheetCallsName || 'Call Outcomes',
        google_sheet_orders_id: sheetOrdersId || undefined,
        google_sheet_orders_name: sheetOrdersName || 'Orders',
      });
      toast.success('Sheet configuration saved');
    } catch (err) {
      toast.error('Failed to save configuration');
    } finally {
      setSaving(false);
    }
  };

  // ── CRM handlers ─────────────────────────────────────────────────

  const handleConnectCRM = async (crm: CRMKey) => {
    if (crm === 'brevo' || crm === 'apollo') {
      setApiKeyModalCrm(crm);
      return;
    }
    setConnectingCrm(crm);
    try {
      const apiCall = {
        zoho: crmApi.zohoAuthUrl,
        salesforce: crmApi.salesforceAuthUrl,
        hubspot: crmApi.hubspotAuthUrl,
      }[crm];
      if (!apiCall) return;
      const { data } = await apiCall();
      
      // Open OAuth flow in popup window
      const width = 600;
      const height = 700;
      const left = window.screenX + (window.outerWidth - width) / 2;
      const top = window.screenY + (window.outerHeight - height) / 2;
      
      const popup = window.open(
        data.auth_url,
        `${CRM_BRANDS[crm].name} OAuth`,
        `width=${width},height=${height},left=${left},top=${top},toolbar=no,menubar=no,scrollbars=yes,resizable=yes`
      );

      if (!popup) {
        toast.error('Popup blocked. Please allow popups for this site.');
        setConnectingCrm(null);
        return;
      }

      // Show loading message
      toast.loading(`Opening ${CRM_BRANDS[crm].name} sign-in...`, { id: `crm-oauth-${crm}` });

      // Listen for OAuth callback - check popup URL for success
      const checkPopup = setInterval(() => {
        if (popup.closed) {
          clearInterval(checkPopup);
          toast.dismiss(`crm-oauth-${crm}`);
          setConnectingCrm(null);
          // Reload data to check if connection was successful
          setTimeout(() => {
            loadData();
          }, 1000);
        } else {
          try {
            // Check if popup redirected to success page
            const popupUrl = popup.location.href;
            const successParams = {
              zoho: '/app/integrations?zoho=connected',
              salesforce: '/app/integrations?salesforce=connected',
              hubspot: '/app/integrations?hubspot=connected',
            }[crm];
            
            if (successParams && popupUrl.includes(successParams)) {
              popup.close();
              clearInterval(checkPopup);
              toast.dismiss(`crm-oauth-${crm}`);
              setConnectingCrm(null);
              toast.success(`${CRM_BRANDS[crm].name} connected successfully!`);
              loadData();
            }
          } catch (e) {
            // Cross-origin error is expected during OAuth flow - ignore
          }
        }
      }, 500);
    } catch (err: unknown) {
      const errorMsg = getApiErrorMessage(err, `Failed to connect ${CRM_BRANDS[crm].name}`);
      if (errorMsg.includes('not configured')) {
        toast.error(`${CRM_BRANDS[crm].name} is not configured. Please contact support.`);
      } else {
        toast.error(errorMsg);
      }
      setConnectingCrm(null);
    }
  };

  const handleDisconnectCRM = async (crm: CRMKey) => {
    if (!confirm(`Disconnect ${CRM_BRANDS[crm].name}?`)) return;
    try {
      const apiCall = {
        zoho: crmApi.zohoDisconnect,
        salesforce: crmApi.salesforceDisconnect,
        hubspot: crmApi.hubspotDisconnect,
        brevo: crmApi.brevoDisconnect,
        apollo: crmApi.apolloDisconnect,
      }[crm];
      await apiCall();
      toast.success(`${CRM_BRANDS[crm].name} disconnected`);
      loadData();
    } catch (err) {
      toast.error('Failed to disconnect');
    }
  };

  const handleApiKeyConnect = async () => {
    if (!apiKeyValue.trim() || !apiKeyModalCrm) {
      toast.error('Please enter your API key');
      return;
    }
    setApiKeyConnecting(true);
    try {
      const connectFn = apiKeyModalCrm === 'brevo' ? crmApi.brevoConnect : crmApi.apolloConnect;
      await connectFn(apiKeyValue.trim());
      toast.success(`${CRM_BRANDS[apiKeyModalCrm].name} connected successfully!`);
      setApiKeyModalCrm(null);
      setApiKeyValue('');
      loadData();
    } catch (err: unknown) {
      handleApiError(err, `Failed to connect ${CRM_BRANDS[apiKeyModalCrm].name}`);
    } finally {
      setApiKeyConnecting(false);
    }
  };

  // ── Render ────────────────────────────────────────────────────────

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <div className="relative">
          <div className="w-10 h-10 border-4 border-primary-200/40 border-t-primary-600 rounded-full animate-spin" />
          <div className="absolute inset-0 w-10 h-10 border-4 border-transparent border-b-purple-400/50 rounded-full animate-spin" style={{ animationDirection: 'reverse', animationDuration: '1.5s' }} />
        </div>
        <p className="text-sm text-gray-400 animate-pulse" style={{ animationDuration: '2s' }}>Loading...</p>
      </div>
    );
  }

  const isGoogleConnected = googleStatus?.connected;

  const isCrmConnected = (crm: CRMKey) => crmStatus?.[crm]?.connected ?? false;

  return (
    <div className="space-y-8">
      {/* Header */}
      <div>
        <h1 className="text-2xl font-bold text-gray-900">Integrations</h1>
        <p className="text-sm text-gray-500 mt-1">
          Connect Google services and CRM platforms to sync leads, log calls, and schedule meetings.
        </p>
      </div>

      {/* ═══ GOOGLE WORKSPACE ═══ */}
      <section>
        <h2 className="text-lg font-semibold text-gray-800 mb-3">Google Workspace</h2>

        <div className="card">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-4">
              <div className="flex items-center justify-center w-12 h-12 bg-white border border-gray-200 rounded-xl">
                <svg viewBox="0 0 24 24" className="w-7 h-7">
                  <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92a5.06 5.06 0 0 1-2.2 3.32v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.1z"/>
                  <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                  <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
                  <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
                </svg>
              </div>
              <div>
                <h3 className="text-lg font-semibold text-gray-900">Google Workspace</h3>
                <p className="text-sm text-gray-500">
                  {isGoogleConnected 
                    ? 'Connected - Sheets, Calendar, and Gmail are active' 
                    : 'Click Connect to sign in with your Google account'}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-3">
              {isGoogleConnected ? (
                <>
                  <span className="flex items-center gap-1 text-sm text-green-600">
                    <CheckCircle className="w-4 h-4" /> Connected
                  </span>
                  <button
                    type="button"
                    onClick={() => setShowGoogleAccountModal(true)}
                    className="text-sm text-primary-600 hover:text-primary-700 underline"
                  >
                    View account
                  </button>
                  <button onClick={handleDisconnectGoogle} className="btn-secondary flex items-center gap-1 text-sm">
                    <Unplug className="w-4 h-4" /> Disconnect
                  </button>
                </>
              ) : (
                <div className="flex items-center gap-2">
                  <button 
                    onClick={handleConnectGoogle} 
                    className="btn-primary flex items-center gap-2"
                    title="Sign in with your Google account (email & password)"
                  >
                    <ExternalLink className="w-4 h-4" /> Connect Google
                  </button>
                  <button
                    onClick={() => setShowGoogleOAuthModal(true)}
                    className="text-xs text-gray-500 hover:text-gray-700 underline"
                    title="Use your own Google Cloud project (advanced)"
                  >
                    Advanced
                  </button>
                </div>
              )}
            </div>
          </div>
          {isGoogleConnected && (
            <p className="mt-3 pt-3 border-t border-gray-100 text-sm text-gray-600">
              Google account:{' '}
              <span className="font-medium text-gray-900">
                {googleStatus?.account_name ? `${googleStatus.account_name} · ` : ''}
                {googleStatus?.account_email || 'Loading account details…'}
              </span>
            </p>
          )}
        </div>

        {/* Google Services */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mt-4">
          {[
            { icon: Sheet, color: 'bg-green-100', iconColor: 'text-green-600', name: 'Google Sheets', desc: 'Lead tracking & call outcomes' },
            { icon: Calendar, color: 'bg-blue-100', iconColor: 'text-blue-600', name: 'Google Calendar', desc: 'Meeting scheduling' },
            { icon: Mail, color: 'bg-red-100', iconColor: 'text-red-600', name: 'Gmail', desc: 'Meeting confirmations' },
          ].map((svc) => (
            <div key={svc.name} className="card">
              <div className="flex items-center gap-3 mb-3">
                <div className={`flex items-center justify-center w-10 h-10 ${svc.color} rounded-lg`}>
                  <svc.icon className={`w-5 h-5 ${svc.iconColor}`} />
                </div>
                <div>
                  <h4 className="text-sm font-semibold text-gray-900">{svc.name}</h4>
                  <p className="text-xs text-gray-500">{svc.desc}</p>
                </div>
              </div>
              <div className="flex items-center gap-1">
                {isGoogleConnected ? (
                  <CheckCircle className="w-4 h-4 text-green-500" />
                ) : (
                  <XCircle className="w-4 h-4 text-gray-300" />
                )}
                <span className="text-xs text-gray-500">{isGoogleConnected ? 'Active' : 'Not connected'}</span>
              </div>
            </div>
          ))}
        </div>

        {/* Sheet Configuration - Two sheets */}
        {isGoogleConnected && (
          <div className="space-y-6 mt-4">
            {/* Sheet 1: Leads Import */}
            <div className="card">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-2">1. Leads Import Sheet</h3>
              <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
                Google Sheet to import leads from. Used when you click &quot;Google Sheets&quot; in Sync from CRM.
              </p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Google Sheet ID</label>
                  <input
                    type="text"
                    value={sheetId}
                    onChange={(e) => setSheetId(e.target.value)}
                    className="input-field"
                    placeholder="1BxiMVs0XRA5nFMdKvBdBZjgmUUqptlbs74OgVE2upms"
                  />
                  <p className="text-xs text-gray-400 mt-1">Found in the Sheet URL after /d/</p>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Sheet Tab Name</label>
                  <input
                    type="text"
                    value={sheetName}
                    onChange={(e) => setSheetName(e.target.value)}
                    className="input-field"
                    placeholder="Leads"
                  />
                </div>
              </div>
            </div>

            {/* Sheet 2: Call Outcomes */}
            <div className="card">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-2">2. Call Outcomes Sheet</h3>
              <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
                When a meeting is scheduled, AI notes, summary, and transcript are appended here. Create a sheet with columns: Lead Name, Email, Phone, Company, Meeting Time, Summary, Transcript, AI Notes.
              </p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Google Sheet ID</label>
                  <input
                    type="text"
                    value={sheetCallsId}
                    onChange={(e) => setSheetCallsId(e.target.value)}
                    className="input-field"
                    placeholder="Optional - same or different sheet"
                  />
                  <p className="text-xs text-gray-400 mt-1">Can be same sheet (different tab) or a separate sheet</p>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Sheet Tab Name</label>
                  <input
                    type="text"
                    value={sheetCallsName}
                    onChange={(e) => setSheetCallsName(e.target.value)}
                    className="input-field"
                    placeholder="Call Outcomes"
                  />
                </div>
              </div>
            </div>

            {/* Sheet 3: Ecommerce Orders */}
            <div className="card">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-2">3. Ecommerce Orders Sheet</h3>
              <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
                When using the Ecommerce Order Taker agent, orders are appended here. Create a sheet with columns: Order Date, Customer Name, Phone, Product ID, Product Name, Quantity, Price, Address, Status, Call ID.
              </p>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Google Sheet ID</label>
                  <input
                    type="text"
                    value={sheetOrdersId}
                    onChange={(e) => setSheetOrdersId(e.target.value)}
                    className="input-field"
                    placeholder="Optional - same or different sheet"
                  />
                  <p className="text-xs text-gray-400 mt-1">Can be same sheet (different tab) or a separate sheet</p>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 mb-1">Sheet Tab Name</label>
                  <input
                    type="text"
                    value={sheetOrdersName}
                    onChange={(e) => setSheetOrdersName(e.target.value)}
                    className="input-field"
                    placeholder="Orders"
                  />
                </div>
              </div>
            </div>

            <button onClick={handleSaveSheetConfig} disabled={saving} className="btn-primary">
              {saving ? <Loader2 className="w-4 h-4 animate-spin inline mr-2" /> : null}
              Save Configuration
            </button>
          </div>
        )}
      </section>

      {/* ═══ CRM INTEGRATIONS ═══ */}
      <section>
        <h2 className="text-lg font-semibold text-gray-800 mb-3">CRM Integrations</h2>
        <p className="text-sm text-gray-500 mb-4">
          Connect your CRM to automatically sync leads and push call outcomes after each AI call.
        </p>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {(Object.keys(CRM_BRANDS) as CRMKey[]).map((crm) => {
            const brand = CRM_BRANDS[crm];
            const connected = isCrmConnected(crm);

            return (
              <div
                key={crm}
                className={`card border ${connected ? 'border-green-200 bg-green-50/30' : 'border-gray-200'} transition-colors`}
              >
                <div className="flex items-start justify-between">
                  <div className="flex items-center gap-3">
                    <div className={`flex items-center justify-center w-12 h-12 ${brand.color} rounded-xl border ${brand.borderColor}`}>
                      {brand.logo}
                    </div>
                    <div>
                      <h3 className="text-base font-semibold text-gray-900">{brand.name}</h3>
                      <p className="text-xs text-gray-500 mt-0.5">
                        {connected ? brand.description : brand.authType === 'oauth' ? 'Click Connect to sign in' : brand.description}
                      </p>
                    </div>
                  </div>
                </div>

                <div className="flex items-center justify-between mt-4 pt-3 border-t border-gray-100">
                  <div className="flex items-center gap-1.5">
                    {connected ? (
                      <>
                        <CheckCircle className="w-4 h-4 text-green-500" />
                        <span className="text-sm font-medium text-green-600">Connected</span>
                      </>
                    ) : (
                      <>
                        <XCircle className="w-4 h-4 text-gray-300" />
                        <span className="text-sm text-gray-400">Not connected</span>
                      </>
                    )}
                  </div>

                  <div className="flex items-center gap-2">
                    {connected ? (
                      <button
                        onClick={() => handleDisconnectCRM(crm)}
                        className="btn-secondary flex items-center gap-1 text-sm py-1.5 px-3"
                      >
                        <Unplug className="w-3.5 h-3.5" /> Disconnect
                      </button>
                    ) : (
                      <button
                        onClick={() => handleConnectCRM(crm)}
                        disabled={connectingCrm === crm}
                        className="btn-primary flex items-center gap-1.5 text-sm py-1.5 px-3"
                      >
                        {connectingCrm === crm ? (
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                        ) : brand.authType === 'apikey' ? (
                          <Key className="w-3.5 h-3.5" />
                        ) : (
                          <ExternalLink className="w-3.5 h-3.5" />
                        )}
                        {brand.authType === 'apikey' ? 'Enter API Key' : 'Connect'}
                      </button>
                    )}
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* ═══ API KEY MODAL (Brevo / Apollo) ═══ */}
      {apiKeyModalCrm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
          <div className="bg-white rounded-2xl shadow-xl w-full max-w-md p-6 mx-4">
            <h3 className="text-lg font-semibold text-gray-900 mb-2">
              Connect {CRM_BRANDS[apiKeyModalCrm].name}
            </h3>
            <p className="text-sm text-gray-500 mb-4">
              {apiKeyModalCrm === 'brevo' ? (
                <>
                  Enter your Brevo API key. You can find it in{' '}
                  <a href="https://app.brevo.com/settings/keys/api" target="_blank" rel="noopener noreferrer" className="text-primary-600 hover:underline">
                    Brevo &rarr; Settings &rarr; API Keys
                  </a>.
                </>
              ) : (
                <>
                  Enter your Apollo.io API key. You can find it in{' '}
                  <a href="https://app.apollo.io/#/settings/integrations/api" target="_blank" rel="noopener noreferrer" className="text-primary-600 hover:underline">
                    Apollo &rarr; Settings &rarr; Integrations &rarr; API
                  </a>.
                </>
              )}
            </p>

            <div className="relative">
              <input
                type={showApiKey ? 'text' : 'password'}
                value={apiKeyValue}
                onChange={(e) => setApiKeyValue(e.target.value)}
                className="input-field pr-10"
                placeholder={apiKeyModalCrm === 'brevo' ? 'xkeysib-xxxxxxxxxxxxxxxx...' : 'your-apollo-api-key...'}
                autoFocus
              />
              <button
                type="button"
                onClick={() => setShowApiKey(!showApiKey)}
                className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
              >
                {showApiKey ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
              </button>
            </div>

            <div className="flex items-center justify-end gap-3 mt-5">
              <button
                onClick={() => {
                  setApiKeyModalCrm(null);
                  setApiKeyValue('');
                }}
                className="btn-secondary text-sm"
              >
                Cancel
              </button>
              <button
                onClick={handleApiKeyConnect}
                disabled={apiKeyConnecting}
                className="btn-primary flex items-center gap-2 text-sm"
              >
                {apiKeyConnecting && <Loader2 className="w-4 h-4 animate-spin" />}
                Connect
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Connected Google account */}
      {showGoogleAccountModal && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-xl max-w-md w-full mx-4">
            <div className="flex items-center justify-between p-6 border-b border-gray-200">
              <h2 className="text-xl font-semibold text-gray-900">Connected Google account</h2>
              <button
                type="button"
                onClick={() => setShowGoogleAccountModal(false)}
                className="text-gray-400 hover:text-gray-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-6 space-y-4">
              <p className="text-sm text-gray-500">
                This Google account is used for Sheets, Calendar, and Gmail in Advancall.
              </p>
              <dl className="space-y-3">
                <div>
                  <dt className="text-xs font-medium uppercase tracking-wide text-gray-500">Name</dt>
                  <dd className="mt-1 text-sm font-medium text-gray-900">
                    {googleStatus?.account_name || 'Not provided'}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs font-medium uppercase tracking-wide text-gray-500">Email</dt>
                  <dd className="mt-1 text-sm font-medium text-gray-900 break-all">
                    {googleStatus?.account_email || 'Could not load email. Refresh the page or reconnect Google.'}
                  </dd>
                </div>
              </dl>
            </div>
            <div className="flex justify-end p-6 border-t border-gray-200">
              <button
                type="button"
                onClick={() => setShowGoogleAccountModal(false)}
                className="btn-primary text-sm"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Google OAuth Credentials Modal */}
      {showGoogleOAuthModal && (
        <div className="fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50">
          <div className="bg-white rounded-lg shadow-xl max-w-2xl w-full mx-4">
            <div className="flex items-center justify-between p-6 border-b border-gray-200">
              <div>
                <h2 className="text-xl font-semibold text-gray-900">Configure Google OAuth</h2>
                <p className="text-sm text-gray-500 mt-1">
                  Enter your Google Cloud OAuth credentials to connect your own Google account
                </p>
              </div>
              <button
                onClick={() => {
                  setShowGoogleOAuthModal(false);
                  setGoogleClientSecret('');
                }}
                className="text-gray-400 hover:text-gray-600"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-6 space-y-4">
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
                <h3 className="text-sm font-semibold text-blue-900 mb-2">Advanced: Use Your Own Google Cloud Project</h3>
                <p className="text-sm text-blue-800 mb-2">
                  <strong>Default:</strong> Just click "Connect Google" and sign in with your email/password. No configuration needed!
                </p>
                <p className="text-sm text-blue-800 mb-2">
                  <strong>Advanced:</strong> If you prefer to use your own Google Cloud project (for custom quotas or branding), follow these steps:
                </p>
                <ol className="text-sm text-blue-800 space-y-1 list-decimal list-inside">
                  <li>Go to <a href="https://console.cloud.google.com" target="_blank" rel="noopener noreferrer" className="underline">Google Cloud Console</a></li>
                  <li>Create a project or select existing one</li>
                  <li>Enable APIs: Sheets API, Calendar API, Gmail API</li>
                  <li>Go to <strong>APIs & Services → Credentials</strong></li>
                  <li>Click <strong>Create Credentials → OAuth client ID</strong></li>
                  <li>Application type: <strong>Web application</strong></li>
                  <li>Add redirect URI: <code className="bg-blue-100 px-1 rounded">http://localhost:8000/api/integrations/google/callback</code></li>
                  <li>Copy the <strong>Client ID</strong> and <strong>Client Secret</strong></li>
                </ol>
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Google OAuth Client ID <span className="text-red-500">*</span>
                </label>
                <input
                  type="text"
                  value={googleClientId}
                  onChange={(e) => setGoogleClientId(e.target.value)}
                  placeholder="123456789-xxxxxxx.apps.googleusercontent.com"
                  className="w-full px-3 py-2 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                />
              </div>

              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">
                  Google OAuth Client Secret <span className="text-red-500">*</span>
                </label>
                <div className="relative">
                  <input
                    type={showGoogleSecret ? "text" : "password"}
                    value={googleClientSecret}
                    onChange={(e) => setGoogleClientSecret(e.target.value)}
                    placeholder="GOCSPX-xxxxxxxxxxxxxxx"
                    className="w-full px-3 py-2 pr-10 border border-gray-300 rounded-lg focus:ring-2 focus:ring-primary-500 focus:border-transparent"
                  />
                  <button
                    type="button"
                    onClick={() => setShowGoogleSecret(!showGoogleSecret)}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-gray-400 hover:text-gray-600"
                  >
                    {showGoogleSecret ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                  </button>
                </div>
              </div>

              <div className="bg-gray-50 border border-gray-200 rounded-lg p-3">
                <p className="text-xs text-gray-600">
                  <strong>Note:</strong> These credentials are stored securely and encrypted. Each customer can use their own Google Cloud project, avoiding shared quotas and verification issues.
                </p>
              </div>

              <div className="flex gap-3 pt-4">
                <button
                  type="button"
                  onClick={() => {
                    setShowGoogleOAuthModal(false);
                    setGoogleClientSecret('');
                  }}
                  className="flex-1 px-4 py-2 border border-gray-300 rounded-lg text-gray-700 hover:bg-gray-50"
                >
                  Cancel
                </button>
                <button
                  onClick={handleSaveGoogleOAuth}
                  disabled={savingGoogleOAuth || !googleClientId || !googleClientSecret}
                  className="flex-1 btn-primary disabled:opacity-50 disabled:cursor-not-allowed"
                >
                  {savingGoogleOAuth ? (
                    <>
                      <Loader2 className="w-4 h-4 animate-spin inline mr-2" />
                      Saving...
                    </>
                  ) : (
                    'Save & Connect'
                  )}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
