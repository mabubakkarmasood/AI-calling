import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Mail,
  Send,
  List,
  Building2,
  User,
  Sparkles,
  Loader2,
  CheckCircle,
  AlertCircle,
  Filter,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { emailApi, tenantApi } from '../services/api';
import { handleApiError } from '../utils/limitReached';
import { cn } from '../lib/utils';

type Tab = 'send' | 'lists';

export default function BulkEmail({ tab }: { tab?: Tab }) {
  const [activeTab, setActiveTab] = useState<Tab>(tab || 'send');
  const [lists, setLists] = useState<Array<{ id: string; name: string; description?: string; total_leads: number; leads_with_email: number }>>([]);
  const [byIndustry, setByIndustry] = useState<Record<string, Array<{ id: string; name: string; email: string; company?: string; industry?: string; title?: string }>>>({});
  const [totalWithEmail, setTotalWithEmail] = useState(0);
  const [loading, setLoading] = useState(true);
  const [sending, setSending] = useState(false);

  // Send form
  const [sendMode, setSendMode] = useState<'list' | 'industry'>('list');
  const [selectedListIds, setSelectedListIds] = useState<Set<string>>(new Set());
  const [industryFilter, setIndustryFilter] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [useAiPersonalization, setUseAiPersonalization] = useState(true);
  const [lastResult, setLastResult] = useState<{ sent: number; failed: number } | null>(null);
  const [emailProvider, setEmailProvider] = useState<'gmail' | 'smtp' | 'sendgrid' | 'brevo'>('smtp');
  const [sendingEmail, setSendingEmail] = useState('');
  const [smtpHost, setSmtpHost] = useState('');
  const [smtpPort, setSmtpPort] = useState(587);
  const [smtpSecurity, setSmtpSecurity] = useState<'auto' | 'ssl' | 'starttls' | 'none'>('auto');
  const [smtpUser, setSmtpUser] = useState('');
  const [smtpPassword, setSmtpPassword] = useState('');
  const [sendgridApiKey, setSendgridApiKey] = useState('');
  const [smtpPasswordConfigured, setSmtpPasswordConfigured] = useState(false);
  const [sendgridKeyConfigured, setSendgridKeyConfigured] = useState(false);
  const [savingEmail, setSavingEmail] = useState(false);
  const [testingEmail, setTestingEmail] = useState(false);

  const applyTenantEmailFromApi = (data: Record<string, unknown> | null | undefined) => {
    if (!data) return;
    const provider = data.email_provider as string | null | undefined;
    if (provider === 'gmail' || provider === 'smtp' || provider === 'sendgrid' || provider === 'brevo') {
      setEmailProvider(provider);
    }
    if (typeof data.sending_email === 'string') setSendingEmail(data.sending_email);
    if (typeof data.smtp_host === 'string') setSmtpHost(data.smtp_host);
    if (typeof data.smtp_port === 'number') setSmtpPort(data.smtp_port);
    if (typeof data.smtp_user === 'string') setSmtpUser(data.smtp_user);
    const sec = data.smtp_security as string | null | undefined;
    if (sec === 'auto' || sec === 'ssl' || sec === 'starttls' || sec === 'none') {
      setSmtpSecurity(sec);
    }
    setSmtpPasswordConfigured(Boolean(data.smtp_password_configured));
    setSendgridKeyConfigured(Boolean(data.sendgrid_api_key_configured));
    setSmtpPassword('');
    setSendgridApiKey('');
  };

  useEffect(() => {
    if (tab) setActiveTab(tab);
  }, [tab]);

  useEffect(() => {
    loadData();
  }, []);

  const loadData = async () => {
    setLoading(true);
    try {
      const [emailListsRes, tenantRes] = await Promise.all([
        emailApi.getEmailLists(),
        tenantApi.getCurrent().catch(() => ({ data: null })),
      ]);
      const el = emailListsRes.data;
      setByIndustry(el.by_industry || {});
      setTotalWithEmail(el.total_with_email || 0);
      setLists((el.lists || []).map((l: { id: string; name: string; description?: string; total_leads: number; leads_with_email: number }) => ({
        id: l.id,
        name: l.name,
        description: l.description,
        total_leads: l.total_leads || 0,
        leads_with_email: l.leads_with_email || 0,
      })));
      if (tenantRes?.data) applyTenantEmailFromApi(tenantRes.data as Record<string, unknown>);
    } catch (err) {
      toast.error('Failed to load email lists');
    } finally {
      setLoading(false);
    }
  };

  const handleSaveEmailConfig = async () => {
    setSavingEmail(true);
    try {
      const payload: Record<string, unknown> = {
        email_provider: emailProvider,
        sending_email: sendingEmail.trim() || null,
      };
      if (emailProvider === 'smtp') {
        payload.smtp_host = smtpHost.trim() || null;
        payload.smtp_port = smtpPort || 587;
        payload.smtp_security = smtpSecurity;
        payload.smtp_user = smtpUser.trim() || null;
        if (smtpPassword) payload.smtp_password = smtpPassword;
      } else if (emailProvider === 'sendgrid' && sendgridApiKey) {
        payload.sendgrid_api_key = sendgridApiKey;
      }
      await tenantApi.update(payload);
      const refreshed = await tenantApi.getCurrent();
      applyTenantEmailFromApi(refreshed.data as Record<string, unknown>);
      toast.success('Email settings saved');
    } catch (err: any) {
      handleApiError(err, 'Failed to save');
    } finally {
      setSavingEmail(false);
    }
  };

  const handleTestEmailSettings = async () => {
    setTestingEmail(true);
    try {
      const to = sendingEmail.trim();
      const { data } = await emailApi.testSettings(to ? { to_email: to } : undefined);
      toast.success(`Test email sent to ${data.sent_to}`);
    } catch (err: unknown) {
      handleApiError(err, 'Test email failed');
    } finally {
      setTestingEmail(false);
    }
  };

  const handleBulkSend = async () => {
    if (!subject.trim() || !body.trim()) {
      toast.error('Subject and body are required');
      return;
    }
    setSending(true);
    setLastResult(null);
    try {
      const payload: { list_ids?: string[]; industry_filter?: string; subject: string; body: string; use_ai_personalization: boolean } = {
        subject: subject.trim(),
        body: body.trim(),
        use_ai_personalization: useAiPersonalization,
      };
      if (sendMode === 'list' && selectedListIds.size > 0) {
        payload.list_ids = Array.from(selectedListIds);
      } else if (sendMode === 'industry' && industryFilter.trim()) {
        payload.industry_filter = industryFilter.trim();
      } else {
        toast.error(sendMode === 'list' ? 'Select at least one list' : 'Enter an industry name (e.g. cleaning, car dealership)');
        setSending(false);
        return;
      }
      const { data } = await emailApi.bulkSend(payload);
      setLastResult({ sent: data.sent, failed: data.failed });
      if (data.sent > 0) toast.success(`Sent ${data.sent} emails`);
      if (data.failed > 0) toast.error(`${data.failed} failed`);
    } catch (err: any) {
      handleApiError(err, 'Failed to send bulk emails');
    } finally {
      setSending(false);
    }
  };

  const industries = Object.keys(byIndustry).sort();
  const recipientCount = sendMode === 'list'
    ? lists.filter((l) => selectedListIds.has(l.id)).reduce((s, l) => s + l.leads_with_email, 0)
    : industryFilter
      ? industries
          .filter((i) => i.toLowerCase().includes(industryFilter.toLowerCase()))
          .reduce((s, ind) => s + (byIndustry[ind]?.length || 0), 0)
      : 0;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Bulk Email Campaigns</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Send bulk personalized email campaigns to lead lists or industries. For one-to-one warm follow-ups after calls, use{' '}
          <a href="/leads/followup" className="text-primary-600 hover:underline">Followups</a> instead.
        </p>
      </div>

      {/* Tabs */}
      <div className="flex gap-2 border-b border-gray-200 dark:border-gray-700">
        <button
          type="button"
          onClick={() => setActiveTab('send')}
          className={cn(
            'px-4 py-2 text-sm font-medium transition-colors rounded-t-lg',
            activeTab === 'send'
              ? 'bg-primary-50 dark:bg-primary-900/30 text-primary-700 dark:text-primary-300 border-b-2 border-primary-500'
              : 'text-gray-500 hover:text-gray-700 dark:hover:text-gray-400'
          )}
        >
          <Send className="w-4 h-4 inline mr-2" />
          Send Campaign
        </button>
        <button
          type="button"
          onClick={() => setActiveTab('lists')}
          className={cn(
            'px-4 py-2 text-sm font-medium transition-colors rounded-t-lg',
            activeTab === 'lists'
              ? 'bg-primary-50 dark:bg-primary-900/30 text-primary-700 dark:text-primary-300 border-b-2 border-primary-500'
              : 'text-gray-500 hover:text-gray-700 dark:hover:text-gray-400'
          )}
        >
          <List className="w-4 h-4 inline mr-2" />
          Email Lists
        </button>
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-64">
          <Loader2 className="w-10 h-10 text-primary-500 animate-spin" />
        </div>
      ) : activeTab === 'send' ? (
        <div className="card space-y-6">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-white">Compose Bulk Email</h3>

          {/* Email configuration - use your company email */}
          <div className="space-y-4 p-4 rounded-lg bg-gray-50 dark:bg-gray-800/50">
            <h4 className="font-medium text-gray-900 dark:text-white">Email settings</h4>
            <p className="text-sm text-gray-600 dark:text-gray-400">
              Outbound mail for campaigns and appointment confirmations uses the provider below.{' '}
              <Link to="/app/integrations" className="text-primary-600 hover:underline">
                Google Integrations
              </Link>{' '}
              is for Sheets and Calendar only (not required for SMTP).
            </p>

            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Provider</label>
              <select
                value={emailProvider}
                onChange={(e) => setEmailProvider(e.target.value as 'gmail' | 'smtp' | 'sendgrid' | 'brevo')}
                className="input-field max-w-xs"
              >
                <option value="smtp">SMTP (any mail host — cPanel, M365, Google, etc.)</option>
                <option value="sendgrid">SendGrid</option>
                <option value="brevo">Brevo (connect in Integrations first)</option>
                <option value="gmail">Gmail (connect in Integrations)</option>
              </select>
            </div>

            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Send from</label>
              <input
                type="email"
                value={sendingEmail}
                onChange={(e) => setSendingEmail(e.target.value)}
                placeholder="e.g. marketing@yourcompany.com"
                className="input-field w-full max-w-md"
              />
            </div>

            {emailProvider === 'smtp' && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="md:col-span-2">
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Use the outgoing (SMTP) settings from your email provider. Example: host{' '}
                    <code className="bg-gray-200 dark:bg-gray-700 px-1 rounded">mail.yourdomain.com</code>, port{' '}
                    <code className="bg-gray-200 dark:bg-gray-700 px-1 rounded">465</code> with SSL/TLS or port{' '}
                    <code className="bg-gray-200 dark:bg-gray-700 px-1 rounded">587</code> with STARTTLS.
                  </p>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">SMTP host</label>
                  <input
                    type="text"
                    value={smtpHost}
                    onChange={(e) => setSmtpHost(e.target.value)}
                    placeholder="e.g. mail.yourdomain.com"
                    className="input-field w-full"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Port</label>
                  <input
                    type="number"
                    value={smtpPort}
                    onChange={(e) => setSmtpPort(parseInt(e.target.value) || 587)}
                    className="input-field w-full"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Security</label>
                  <select
                    value={smtpSecurity}
                    onChange={(e) =>
                      setSmtpSecurity(e.target.value as 'auto' | 'ssl' | 'starttls' | 'none')
                    }
                    className="input-field w-full"
                  >
                    <option value="auto">Auto (465 → SSL, else STARTTLS)</option>
                    <option value="ssl">SSL/TLS (typical for port 465)</option>
                    <option value="starttls">STARTTLS (typical for port 587)</option>
                    <option value="none">None (plain — rare)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Username</label>
                  <input
                    type="text"
                    value={smtpUser}
                    onChange={(e) => setSmtpUser(e.target.value)}
                    placeholder="Your email or username"
                    className="input-field w-full"
                  />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Password</label>
                  <input
                    type="password"
                    value={smtpPassword}
                    onChange={(e) => setSmtpPassword(e.target.value)}
                    placeholder={
                      smtpPasswordConfigured
                        ? 'Password saved — enter only to change'
                        : 'App password or SMTP password'
                    }
                    className="input-field w-full"
                  />
                  {smtpPasswordConfigured && !smtpPassword && (
                    <p className="text-xs text-green-600 dark:text-green-400 mt-1">SMTP password is stored securely.</p>
                  )}
                </div>
              </div>
            )}

            {emailProvider === 'sendgrid' && (
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">SendGrid API key</label>
                <input
                  type="password"
                  value={sendgridApiKey}
                  onChange={(e) => setSendgridApiKey(e.target.value)}
                  placeholder={
                    sendgridKeyConfigured ? 'API key saved — enter only to change' : 'SG.xxx...'
                  }
                  className="input-field w-full max-w-md"
                />
                {sendgridKeyConfigured && !sendgridApiKey && (
                  <p className="text-xs text-green-600 dark:text-green-400 mt-1">SendGrid API key is stored securely.</p>
                )}
              </div>
            )}

            {(emailProvider === 'brevo' || emailProvider === 'gmail') && (
              <p className="text-sm text-gray-500">
                {emailProvider === 'brevo' ? 'Connect Brevo in Integrations, then use it here.' : 'Connect Google in Integrations, then use it here.'}
              </p>
            )}

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={handleSaveEmailConfig}
                disabled={savingEmail}
                className="btn-secondary"
              >
                {savingEmail ? 'Saving...' : 'Save email settings'}
              </button>
              <button
                type="button"
                onClick={handleTestEmailSettings}
                disabled={testingEmail || savingEmail}
                className="btn-secondary"
              >
                {testingEmail ? 'Sending test...' : 'Send test email'}
              </button>
            </div>
          </div>

          {/* Recipient selection */}
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Recipients</label>
            <div className="flex gap-4 mb-4">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="radio"
                  name="sendMode"
                  checked={sendMode === 'list'}
                  onChange={() => setSendMode('list')}
                  className="radio"
                />
                <span>By List</span>
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="radio"
                  name="sendMode"
                  checked={sendMode === 'industry'}
                  onChange={() => setSendMode('industry')}
                  className="radio"
                />
                <span>By Industry</span>
              </label>
            </div>

            {sendMode === 'list' && (
              <div className="flex flex-wrap gap-2">
                {lists.filter((l) => l.leads_with_email > 0).map((list) => (
                  <button
                    key={list.id}
                    type="button"
                    onClick={() => {
                      setSelectedListIds((prev) => {
                        const next = new Set(prev);
                        if (next.has(list.id)) next.delete(list.id);
                        else next.add(list.id);
                        return next;
                      });
                    }}
                    className={cn(
                      'px-3 py-1.5 rounded-lg text-sm font-medium transition-colors',
                      selectedListIds.has(list.id)
                        ? 'bg-primary-600 text-white'
                        : 'bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600'
                    )}
                  >
                    {list.name} ({list.leads_with_email})
                  </button>
                ))}
                {lists.filter((l) => l.leads_with_email > 0).length === 0 && (
                  <p className="text-sm text-gray-500">No lists with email addresses. Create lists in <Link to="/lists" className="text-primary-600 hover:underline">Lists</Link> and add leads with emails.</p>
                )}
              </div>
            )}

            {sendMode === 'industry' && (
              <div>
                <input
                  type="text"
                  value={industryFilter}
                  onChange={(e) => setIndustryFilter(e.target.value)}
                  placeholder="e.g. cleaning, car dealership, plumbing"
                  className="input-field w-full max-w-md"
                />
                <p className="text-xs text-gray-500 mt-1">Leads with matching industry will receive the email.</p>
                {industryFilter && industries.filter((i) => i.toLowerCase().includes(industryFilter.toLowerCase())).length > 0 && (
                  <p className="text-sm text-gray-600 dark:text-gray-400 mt-2">
                    <Filter className="w-4 h-4 inline mr-1" />
                    {industries.filter((i) => i.toLowerCase().includes(industryFilter.toLowerCase())).map((ind) => (
                      <span key={ind} className="mr-2">
                        <span className="font-medium">{ind}</span>: {byIndustry[ind]?.length || 0} leads
                      </span>
                    ))}
                  </p>
                )}
              </div>
            )}

            {recipientCount > 0 && (
              <p className="text-sm text-primary-600 dark:text-primary-400 mt-2">
                <CheckCircle className="w-4 h-4 inline mr-1" />
                ~{recipientCount} recipients
              </p>
            )}
          </div>

          {/* Subject */}
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Subject</label>
            <input
              type="text"
              value={subject}
              onChange={(e) => setSubject(e.target.value)}
              placeholder="Hi {{name}} - Quick question about {{company}}"
              className="input-field w-full"
            />
            <p className="text-xs text-gray-500 mt-1">Use {"{{name}}, {{company}}, {{industry}}"} for personalization</p>
          </div>

          {/* Body */}
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Email Body</label>
            <textarea
              value={body}
              onChange={(e) => setBody(e.target.value)}
              placeholder="Hi {{name}},\n\nI noticed {{company}} is in the {{industry}} space..."
              rows={8}
              className="input-field w-full"
            />
          </div>

          {/* AI personalization */}
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={useAiPersonalization}
              onChange={(e) => setUseAiPersonalization(e.target.checked)}
              className="rounded border-gray-300"
            />
            <Sparkles className="w-4 h-4 text-amber-500" />
            <span className="text-sm font-medium">AI personalization</span>
            <span className="text-xs text-gray-500">(AI customizes name, company, industry per recipient)</span>
          </label>

          {lastResult && (
            <div className={cn(
              'p-4 rounded-lg flex items-center gap-3',
              lastResult.failed > 0 ? 'bg-amber-50 dark:bg-amber-900/20' : 'bg-green-50 dark:bg-green-900/20'
            )}>
              {lastResult.failed > 0 ? <AlertCircle className="w-5 h-5 text-amber-600" /> : <CheckCircle className="w-5 h-5 text-green-600" />}
              <span className="text-sm">
                Sent: {lastResult.sent} | Failed: {lastResult.failed}
              </span>
            </div>
          )}

          <button
            type="button"
            onClick={handleBulkSend}
            disabled={sending || recipientCount === 0}
            className="btn-primary flex items-center gap-2"
          >
            {sending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
            {sending ? 'Sending...' : `Send to ${recipientCount || '?'} recipients`}
          </button>
        </div>
      ) : (
        <div className="space-y-6">
          <div className="card">
            <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
              <List className="w-5 h-5" />
              Lists with Email Counts
            </h3>
            <div className="space-y-3">
              {lists.map((list) => (
                <div
                  key={list.id}
                  className="flex items-center justify-between p-3 rounded-lg bg-gray-50 dark:bg-gray-800/50"
                >
                  <div>
                    <p className="font-medium text-gray-900 dark:text-white">{list.name}</p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">
                      {list.leads_with_email} with email • {list.total_leads} total
                    </p>
                  </div>
                  <Link to="/lists" className="text-sm text-primary-600 hover:underline">Manage</Link>
                </div>
              ))}
              {lists.length === 0 && (
                <p className="text-sm text-gray-500">No lists yet. Create lists in <Link to="/lists" className="text-primary-600 hover:underline">Lists</Link>.</p>
              )}
            </div>
          </div>

          <div className="card">
            <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
              <Building2 className="w-5 h-5" />
              Leads by Industry (with email)
            </h3>
            <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
              Total: {totalWithEmail} leads with email. Use industry filter when sending (e.g. "cleaning list", "car dealership list").
            </p>
            <div className="space-y-4">
              {industries.map((industry) => (
                <div key={industry}>
                  <p className="font-medium text-gray-700 dark:text-gray-300 mb-2">
                    {industry} ({byIndustry[industry]?.length || 0})
                  </p>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2 max-h-48 overflow-y-auto">
                    {(byIndustry[industry] || []).slice(0, 20).map((lead) => (
                      <div
                        key={lead.id}
                        className="flex items-center gap-2 p-2 rounded bg-gray-50 dark:bg-gray-800/50 text-sm"
                      >
                        <User className="w-4 h-4 text-gray-400" />
                        <span className="font-medium">{lead.name}</span>
                        <span className="text-gray-500">{lead.company}</span>
                        <span className="text-xs text-gray-400 truncate">{lead.email}</span>
                      </div>
                    ))}
                    {(byIndustry[industry] || []).length > 20 && (
                      <p className="text-xs text-gray-500">+{(byIndustry[industry] || []).length - 20} more</p>
                    )}
                  </div>
                </div>
              ))}
              {industries.length === 0 && (
                <p className="text-sm text-gray-500">No leads with email. Add emails in <a href="/leads" className="text-primary-600 hover:underline">Leads</a>.</p>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
