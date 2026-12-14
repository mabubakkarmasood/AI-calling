import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Save, Loader2, Building2, Bot, Key, Phone, Search, CheckCircle, AlertTriangle, Trash2, Bug, Unlink } from 'lucide-react';
import toast from 'react-hot-toast';
import { tenantApi, phoneNumberApi, authApi, agentVoicesApi } from '../services/api';
import { useAuthStore } from '../store/authStore';
import type { Tenant, PhoneNumberStatus, AgentVoicePreset } from '../types';
import { AgentPresetIcon } from '../lib/agentPresetIcons';
import { clearPlanFeaturesCache, usePlanFeatures } from '../hooks/usePlanFeatures';

interface TwilioNumber {
  phone_number: string;
  friendly_name: string;
  locality?: string;
  region?: string;
  sid?: string;
  assignment?: 'current' | 'available' | 'taken';
}

type SettingsModal =
  | { type: 'detach' }
  | { type: 'change' }
  | { type: 'number_taken'; phone: string }
  | null;

function apiErrorDetail(err: unknown): string | undefined {
  if (err && typeof err === 'object' && 'response' in err) {
    return (err as { response?: { data?: { detail?: string }; status?: number } }).response?.data?.detail;
  }
  return undefined;
}

function isNumberTakenError(err: unknown): boolean {
  if (err && typeof err === 'object' && 'response' in err) {
    const res = (err as { response?: { status?: number } }).response;
    return res?.status === 409;
  }
  return false;
}

export default function Settings() {
  const user = useAuthStore((s) => s.user);
  const { loading: featureLoading, planSlug, features, hasFeature } = usePlanFeatures();
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [form, setForm] = useState({
    name: '',
    domain: '',
    company_description: '',
    agent_name: '',
    agent_system_prompt: '',
  });

  // Phone number state
  const [phoneStatus, setPhoneStatus] = useState<PhoneNumberStatus | null>(null);
  const [searchResults, setSearchResults] = useState<TwilioNumber[]>([]);
  const [ownedNumbers, setOwnedNumbers] = useState<TwilioNumber[]>([]);
  const [searchAreaCode, setSearchAreaCode] = useState('415');
  const [searching, setSearching] = useState(false);
  const [buying, setBuying] = useState('');
  const [loadingOwned, setLoadingOwned] = useState(false);
  const [changingNumber, setChangingNumber] = useState(false);
  const [detachingNumber, setDetachingNumber] = useState(false);
  const [settingsModal, setSettingsModal] = useState<SettingsModal>(null);
  const [deletingAccount, setDeletingAccount] = useState(false);
  const [showDeleteConfirm, setShowDeleteConfirm] = useState(false);
  const showFeatureDebug = user?.role === 'admin' || import.meta.env.DEV;
  const isDeveloperOrAdmin = user?.role === 'admin' || import.meta.env.DEV;

  // Agent voice presets
  const [presets, setPresets] = useState<AgentVoicePreset[]>([]);
  const [selectedPresetId, setSelectedPresetId] = useState<string>('marketing_pro');

  useEffect(() => {
    loadTenant();
    loadPhoneStatus();
    loadPresets();
  }, []);

  const loadPresets = async () => {
    try {
      const { data } = await agentVoicesApi.getPresets();
      const list = data.presets || [];
      setPresets(list);
      if (list.length === 1) {
        setSelectedPresetId(list[0].id);
      } else if (list.length > 0 && !list.some((p) => p.id === selectedPresetId)) {
        setSelectedPresetId(list[0].id);
      }
    } catch (err) {
      console.error('Failed to load voice presets', err);
    }
  };

  const loadTenant = async () => {
    try {
      const { data } = await tenantApi.getCurrent();
      setTenant(data);
      setForm({
        name: data.name || '',
        domain: data.domain || '',
        company_description: data.company_description || '',
        agent_name: data.agent_name || '',
        agent_system_prompt: '',
      });
      setSelectedPresetId(data.agent_voice_preset || 'marketing_pro');
      // Reload phone status after tenant loads (in case it was just auto-provisioned)
      loadPhoneStatus();
    } catch (err) {
      toast.error('Failed to load settings');
    } finally {
      setLoading(false);
    }
  };

  const loadPhoneStatus = async () => {
    try {
      const { data } = await phoneNumberApi.getCurrent();
      setPhoneStatus(data);
    } catch (err) {
      console.error('Failed to load phone status', err);
    }
  };

  const handleSearchNumbers = async () => {
    setSearching(true);
    setSearchResults([]);
    try {
      const { data } = await phoneNumberApi.search(searchAreaCode);
      setSearchResults(data.numbers || []);
      if ((data.numbers || []).length === 0) {
        const hint = (data as { hint?: string }).hint;
        toast.error(hint || 'No numbers found for this area code. Try another (e.g. 512, 646) or a toll-free search.');
      }
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Search failed. Check your Twilio credentials.');
    } finally {
      setSearching(false);
    }
  };

  const handleBuyNumber = async (phoneNumber: string) => {
    setBuying(phoneNumber);
    try {
      const { data } = await phoneNumberApi.buy(phoneNumber);
      toast.success(`Added ${data.phone_number} to your account`);
      setSearchResults([]);
      loadPhoneStatus();
    } catch (err: unknown) {
      if (isNumberTakenError(err)) {
        setSettingsModal({ type: 'number_taken', phone: phoneNumber });
      } else {
        toast.error(apiErrorDetail(err) || 'Failed to add number');
      }
    } finally {
      setBuying('');
    }
  };

  const handleClaimOwned = async (num: TwilioNumber) => {
    if (num.assignment === 'taken') {
      setSettingsModal({ type: 'number_taken', phone: num.phone_number });
      return;
    }
    setBuying(num.phone_number);
    try {
      const { data } = await phoneNumberApi.claim(num.phone_number, num.sid);
      toast.success(`Added ${data.phone_number} to your account`);
      setOwnedNumbers([]);
      loadPhoneStatus();
    } catch (err: unknown) {
      if (isNumberTakenError(err)) {
        setSettingsModal({ type: 'number_taken', phone: num.phone_number });
      } else {
        toast.error(apiErrorDetail(err) || 'Failed to add number');
      }
    } finally {
      setBuying('');
    }
  };

  const handleLoadOwned = async () => {
    setLoadingOwned(true);
    try {
      const { data } = await phoneNumberApi.listOwned();
      setOwnedNumbers(data.numbers || []);
      if ((data.numbers || []).length === 0) {
        toast('No numbers in your Twilio account yet.', { icon: 'i' });
      }
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to load numbers');
    } finally {
      setLoadingOwned(false);
    }
  };

  const runDetachNumber = async () => {
    setSettingsModal(null);
    setDetachingNumber(true);
    try {
      const { data } = await phoneNumberApi.detach();
      toast.success(data.message || 'Phone number detached');
      setSearchResults([]);
      setOwnedNumbers([]);
      loadPhoneStatus();
      loadTenant();
    } catch (err: unknown) {
      toast.error(apiErrorDetail(err) || 'Failed to detach number');
    } finally {
      setDetachingNumber(false);
    }
  };

  const runChangeNumber = async () => {
    setSettingsModal(null);
    setChangingNumber(true);
    try {
      const { data } = await phoneNumberApi.change('US');
      toast.success(`Phone number changed to ${data.phone_number}`);
      loadPhoneStatus();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to change number');
    } finally {
      setChangingNumber(false);
    }
  };

  const handleSave = async () => {
    if (!tenant) {
      toast.error('Please wait for settings to load');
      return;
    }
    setSaving(true);
    try {
      const updateData: Record<string, unknown> = {};
      if (form.name !== tenant.name) updateData.name = form.name;
      if (form.domain !== (tenant.domain || '')) updateData.domain = form.domain;
      // Always include company_description when saving - ensures it persists (fixes disappear-on-refresh bug)
      updateData.company_description = form.company_description ?? '';
      if (form.agent_system_prompt) updateData.agent_system_prompt = form.agent_system_prompt;
      if (form.agent_name !== (tenant.agent_name ?? '')) updateData.agent_name = form.agent_name;
      if (selectedPresetId !== (tenant.agent_voice_preset || 'marketing_pro'))
        updateData.agent_voice_preset = selectedPresetId;

      await tenantApi.update(updateData);
      toast.success('Settings saved');
      loadTenant();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to save settings');
    } finally {
      setSaving(false);
    }
  };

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

  return (
    <div className="space-y-6 max-w-3xl">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Settings</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">Manage your company, phone number, and agent settings</p>
        </div>
        <button onClick={handleSave} disabled={saving} className="btn-primary flex items-center justify-center gap-2 self-start sm:self-center">
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
          {saving ? 'Saving...' : 'Save Settings'}
        </button>
      </div>

      {/* ───── Phone Number (developer/admin only) ───── */}
      {isDeveloperOrAdmin && (
      <div className="card border-2 border-primary-100 dark:border-primary-800">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-2">
          <Phone className="w-5 h-5 text-primary-600" />
          Outbound Phone Number
        </h3>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
          This is the number leads see when the AI agent calls them.{' '}
          {phoneStatus?.is_auto_provisioned && (
            <span className="text-primary-600 font-medium">✓ Auto-provisioned with your subscription</span>
          )}
          {!phoneStatus?.is_auto_provisioned && (!phoneStatus?.phone_number || phoneStatus.status !== 'active') && (
            <span>Paid plans include an auto-provisioned number, or you can buy one manually below.</span>
          )}
        </p>

        {phoneStatus?.phone_number ? (
          <div className="flex items-start gap-3 p-4 bg-green-50 dark:bg-green-900/40 rounded-lg border border-green-200 dark:border-green-800">
            <CheckCircle className="w-5 h-5 text-green-600 flex-shrink-0 mt-0.5" />
            <div className="flex-1 min-w-0">
              <div className="flex items-center gap-2 mb-1 flex-wrap">
                <p className="text-sm font-semibold text-green-800 dark:text-green-200">Active Number</p>
                {phoneStatus.is_auto_provisioned && phoneStatus.status === 'active' && (
                  <span className="px-2 py-0.5 text-xs font-medium bg-green-200 dark:bg-green-800/60 text-green-800 dark:text-green-200 rounded">
                    Auto-Provisioned
                  </span>
                )}
                {phoneStatus.status === 'pending' && (
                  <span className="px-2 py-0.5 text-xs font-medium bg-yellow-200 dark:bg-yellow-800/60 text-yellow-800 dark:text-yellow-200 rounded">
                    Provisioning...
                  </span>
                )}
                {phoneStatus.status === 'releasing' && (
                  <span className="px-2 py-0.5 text-xs font-medium bg-orange-200 dark:bg-orange-800/60 text-orange-800 dark:text-orange-200 rounded">
                    Releasing Soon
                  </span>
                )}
              </div>
              <p className="text-lg font-mono font-bold text-green-900 dark:text-green-100">{phoneStatus.phone_number}</p>
              <p className="text-xs text-green-600 mt-0.5">
                All outbound calls will come from this number
                {phoneStatus.provider && ` • Provider: ${phoneStatus.provider}`}
                {phoneStatus.region && ` • Region: ${phoneStatus.region}`}
              </p>
              <div className="mt-3 flex flex-wrap gap-2">
                {phoneStatus.is_auto_provisioned && phoneStatus.status === 'active' && (
                  <button
                    type="button"
                    onClick={() => setSettingsModal({ type: 'change' })}
                    disabled={changingNumber || detachingNumber}
                    className="px-3 py-1.5 text-xs font-medium text-green-700 dark:text-green-200 bg-green-100 dark:bg-green-800/50 hover:bg-green-200 dark:hover:bg-green-700/50 rounded border border-green-300 dark:border-green-700 flex items-center gap-1.5"
                  >
                    {changingNumber ? (
                      <>
                        <Loader2 className="w-3 h-3 animate-spin" />
                        Changing...
                      </>
                    ) : (
                      'Change Number'
                    )}
                  </button>
                )}
                {phoneStatus.status === 'active' && (
                  <button
                    type="button"
                    onClick={() => setSettingsModal({ type: 'detach' })}
                    disabled={detachingNumber || changingNumber}
                    className="px-3 py-1.5 text-xs font-medium text-red-700 dark:text-red-200 bg-red-50 dark:bg-red-900/30 hover:bg-red-100 dark:hover:bg-red-900/50 rounded border border-red-200 dark:border-red-800 flex items-center gap-1.5"
                  >
                    {detachingNumber ? (
                      <>
                        <Loader2 className="w-3 h-3 animate-spin" />
                        Detaching...
                      </>
                    ) : (
                      <>
                        <Unlink className="w-3 h-3" />
                        Detach from account
                      </>
                    )}
                  </button>
                )}
              </div>
            </div>
          </div>
        ) : phoneStatus?.status === 'pending' ? (
          <div className="flex items-center gap-3 p-4 bg-yellow-50 dark:bg-yellow-900/40 rounded-lg border border-yellow-200 dark:border-yellow-800">
            <Loader2 className="w-5 h-5 text-yellow-600 flex-shrink-0 animate-spin" />
            <div>
              <p className="text-sm font-semibold text-yellow-800 dark:text-yellow-200">Phone Number Provisioning</p>
              <p className="text-xs text-yellow-600 dark:text-yellow-300">Your phone number is being set up. This usually takes a few seconds.</p>
            </div>
          </div>
        ) : (
          <div className="flex items-center gap-3 p-4 bg-amber-50 dark:bg-amber-900/40 rounded-lg border border-amber-200 dark:border-amber-800">
            <AlertTriangle className="w-5 h-5 text-amber-600 dark:text-amber-400 flex-shrink-0" />
            <div>
              <p className="text-sm font-semibold text-amber-800 dark:text-amber-200">No phone number configured</p>
              <p className="text-xs text-amber-600 dark:text-amber-300">
                {tenant?.subscription_plan && tenant.subscription_plan !== 'free'
                  ? 'A phone number should be auto-provisioned with your subscription. Contact support if this is missing.'
                  : 'Subscribe to a paid plan to get a phone number auto-provisioned, or buy one manually below.'}
              </p>
            </div>
          </div>
        )}

        {/* Search and Buy */}
        <div className="mt-4 p-4 bg-gray-50 dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-600">
          <p className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Get a new phone number</p>
          <div className="flex gap-2">
            <input
              type="text"
              value={searchAreaCode}
              onChange={(e) => setSearchAreaCode(e.target.value)}
              placeholder="Area code"
              className="input-field w-28"
              maxLength={3}
            />
            <button onClick={handleSearchNumbers} disabled={searching} className="btn-primary flex items-center gap-2">
              {searching ? <Loader2 className="w-4 h-4 animate-spin" /> : <Search className="w-4 h-4" />}
              Search Numbers
            </button>
            <button onClick={handleLoadOwned} disabled={loadingOwned} className="btn-secondary flex items-center gap-2">
              {loadingOwned ? <Loader2 className="w-4 h-4 animate-spin" /> : <Phone className="w-4 h-4" />}
              My phone numbers
            </button>
          </div>
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">
            Enter a US area code (e.g. 415, 212, 310). Monthly number fees apply per your plan.
          </p>
        </div>

        {/* Search Results */}
        {searchResults.length > 0 && (
          <div className="mt-3 border border-gray-200 dark:border-gray-600 rounded-lg divide-y divide-gray-100 dark:divide-gray-600">
            <div className="px-4 py-2 bg-gray-50 dark:bg-gray-800 rounded-t-lg">
              <p className="text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Available Numbers ({searchResults.length})</p>
            </div>
            {searchResults.map((num) => (
              <div key={num.phone_number} className="flex items-center justify-between px-4 py-3">
                <div>
                  <p className="text-sm font-mono font-medium text-gray-900 dark:text-white">{num.phone_number}</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">{num.locality}{num.region ? `, ${num.region}` : ''}</p>
                </div>
                <button
                  onClick={() => handleBuyNumber(num.phone_number)}
                  disabled={buying === num.phone_number}
                  className="btn-primary text-xs flex items-center gap-1"
                >
                  {buying === num.phone_number ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : null}
                  {buying === num.phone_number ? 'Buying...' : 'Buy This Number'}
                </button>
              </div>
            ))}
          </div>
        )}

        {/* Owned Numbers */}
        {ownedNumbers.length > 0 && (
          <div className="mt-3 border border-gray-200 rounded-lg divide-y divide-gray-100">
            <div className="px-4 py-2 bg-gray-50 rounded-t-lg">
              <p className="text-xs font-medium text-gray-500 dark:text-gray-400 uppercase">Your phone numbers</p>
            </div>
            {ownedNumbers.map((num) => (
              <div key={num.sid} className="flex items-center justify-between px-4 py-3">
                <div>
                  <p className="text-sm font-mono font-medium text-gray-900 dark:text-white">{num.phone_number}</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">{num.friendly_name}</p>
                </div>
                {num.assignment === 'current' || phoneStatus?.phone_number === num.phone_number ? (
                  <span className="text-xs font-medium text-green-600 dark:text-green-400 flex items-center gap-1">
                    <CheckCircle className="w-3.5 h-3.5" /> Current
                  </span>
                ) : num.assignment === 'taken' ? (
                  <button
                    type="button"
                    onClick={() => setSettingsModal({ type: 'number_taken', phone: num.phone_number })}
                    className="btn-secondary text-xs opacity-80"
                  >
                    Unavailable
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => handleClaimOwned(num)}
                    disabled={buying === num.phone_number}
                    className="btn-primary text-xs flex items-center gap-1"
                  >
                    {buying === num.phone_number ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : null}
                    {buying === num.phone_number ? 'Adding...' : 'Buy This Number'}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </div>
      )}

      {/* ───── Company Info ───── */}
      <div className="card">
        <h3 className="text-lg font-semibold text-gray-900 mb-4 flex items-center gap-2">
          <Building2 className="w-5 h-5 text-gray-500" />
          Company Information
        </h3>
        <div className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Company Name</label>
            <input type="text" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="input-field" placeholder="Your company name" />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Domain</label>
            <input type="text" value={form.domain} onChange={(e) => setForm({ ...form, domain: e.target.value })} className="input-field" placeholder="company.com" />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Company Description</label>
            <textarea value={form.company_description} onChange={(e) => setForm({ ...form, company_description: e.target.value })} className="input-field" rows={4} placeholder="Describe your company, products, and services. This is what the AI agent knows about you." />
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">The more detail you provide, the smarter the AI agent will be during calls.</p>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Agent Name</label>
            <input type="text" value={form.agent_name} onChange={(e) => setForm({ ...form, agent_name: e.target.value })} className="input-field" placeholder="e.g. Sarah — AI will say 'Hi, this is Sarah from [Company]'" />
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">The name the AI uses when introducing itself on calls.</p>
          </div>
        </div>
      </div>

      {/* ───── AI Agent Config ───── */}
      <div className="card">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
          <Bot className="w-5 h-5 text-gray-500 dark:text-gray-400" />
          AI Agent Configuration
        </h3>

        {/* Voice Preset Picker */}
        <div className="mb-6">
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Agent Voice & Persona</label>
          <p className="text-xs text-gray-400 dark:text-gray-500 mb-3">
            Default agent for calls when a campaign does not specify one. Per-campaign agent and document are set under Calling → Campaign.
          </p>
          {presets.length === 0 ? (
            <p className="text-sm text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg p-4">
              No AI agent voices are included in your current package. Add AI Agent modules in Billing or contact your administrator.
            </p>
          ) : (
            <div className="space-y-2">
              <select
                value={selectedPresetId}
                onChange={(e) => setSelectedPresetId(e.target.value)}
                className="input-field"
              >
                {presets.map((preset) => (
                  <option key={preset.id} value={preset.id}>
                    {preset.name} — {preset.description}
                  </option>
                ))}
              </select>
              {selectedPresetId && (
                <div className="flex items-start gap-3 p-3 rounded-lg border border-gray-200 dark:border-gray-600 bg-gray-50 dark:bg-gray-800/50">
                  <AgentPresetIcon presetId={selectedPresetId} className="w-10 h-10 shrink-0 text-primary-600 dark:text-primary-400" />
                  <div>
                    <p className="text-sm font-semibold text-gray-900 dark:text-white">
                      {presets.find((p) => p.id === selectedPresetId)?.name}
                    </p>
                    <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                      {presets.find((p) => p.id === selectedPresetId)?.description}
                    </p>
                    <p className="text-[10px] text-gray-400 mt-1">
                      {presets.find((p) => p.id === selectedPresetId)?.voice_display ||
                        `Voice: ${presets.find((p) => p.id === selectedPresetId)?.voice}`}
                    </p>
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <div>
          <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Custom System Prompt (Optional)</label>
          <textarea value={form.agent_system_prompt} onChange={(e) => setForm({ ...form, agent_system_prompt: e.target.value })} className="input-field font-mono text-sm" rows={8} placeholder="Leave empty to use the default cold-calling prompt. Customize how the AI agent behaves on calls." />
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">The default prompt includes professional cold-calling scripts. Only override if you need custom behavior.</p>
        </div>
      </div>

      {/* ───── Account Info ───── */}
      <div className="card">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
          <Key className="w-5 h-5 text-gray-500 dark:text-gray-400" />
          Account Details
        </h3>
        <div className="space-y-3">
          <div className="flex items-center justify-between py-2 border-b border-gray-100 dark:border-gray-700">
            <span className="text-sm text-gray-500 dark:text-gray-400">Email</span>
            <span className="text-sm text-gray-900 dark:text-white">{user?.email}</span>
          </div>
          <div className="flex items-center justify-between py-2 border-b border-gray-100 dark:border-gray-700">
            <span className="text-sm text-gray-500 dark:text-gray-400">Role</span>
            <span className="text-sm text-gray-900 dark:text-white capitalize">{user?.role}</span>
          </div>
          <div className="flex items-center justify-between py-2 border-b border-gray-100 dark:border-gray-700">
            <span className="text-sm text-gray-500 dark:text-gray-400">Plan</span>
            <Link to="/billing" className="text-sm text-gray-900 dark:text-white capitalize hover:text-primary-400">
              {tenant?.subscription_plan || 'Free'} →
            </Link>
          </div>
          {(() => {
            const snap = tenant?.subscription_plan_snapshot as Record<string, unknown> | null | undefined;
            const bpm = typeof snap?.billing_period_months === 'number' ? snap.billing_period_months : null;
            if (!bpm || bpm <= 1) return null;
            return (
              <div className="py-2 border-b border-gray-100 dark:border-gray-700">
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Billing period: <strong className="text-gray-800 dark:text-gray-200">{bpm} months</strong> — feature limits reset each 30-day month; unused allowance expires (see{' '}
                  <Link to="/billing" className="text-primary-600 dark:text-primary-400 hover:underline">
                    Billing
                  </Link>
                  ).
                </p>
              </div>
            );
          })()}
          <div className="flex items-center justify-between py-2">
            <span className="text-sm text-gray-500 dark:text-gray-400">Tenant ID</span>
            <span className="text-xs text-gray-400 dark:text-gray-500 font-mono">{tenant?.id}</span>
          </div>
        </div>
      </div>

      {/* ───── Package Features Debug ───── */}
      {showFeatureDebug && (
        <div className="card border-indigo-200 dark:border-indigo-900 bg-indigo-50/40 dark:bg-indigo-900/20">
          <div className="flex items-center justify-between gap-3 mb-3">
            <h3 className="text-lg font-semibold text-indigo-900 dark:text-indigo-300 flex items-center gap-2">
              <Bug className="w-5 h-5" />
              Package Features Debug
            </h3>
            <button
              onClick={() => {
                clearPlanFeaturesCache();
                window.location.reload();
              }}
              className="btn-secondary text-xs dark:!bg-gray-700 dark:!text-white dark:!border-gray-600"
            >
              Refresh Features
            </button>
          </div>
          <p className="text-xs text-indigo-700 dark:text-indigo-300 mb-3">
            Shows the exact feature keys active for this logged-in account based on selected package.
          </p>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-sm mb-3">
            <div className="p-3 rounded-lg bg-white/70 dark:bg-gray-800/60 border border-indigo-100 dark:border-indigo-800/50">
              <span className="text-xs text-gray-500">Active Package Slug</span>
              <p className="font-mono font-semibold text-gray-900 dark:text-white">{featureLoading ? 'Loading...' : planSlug}</p>
            </div>
            <div className="p-3 rounded-lg bg-white/70 dark:bg-gray-800/60 border border-indigo-100 dark:border-indigo-800/50">
              <span className="text-xs text-gray-500">Feature Keys Count</span>
              <p className="font-semibold text-gray-900 dark:text-white">{featureLoading ? 'Loading...' : features.length}</p>
            </div>
          </div>
          {!featureLoading && (
            <>
              <div className="flex flex-wrap gap-1.5 mb-3">
                {features.length === 0 ? (
                  <span className="text-xs text-gray-500">No features assigned.</span>
                ) : (
                  features.map((f) => (
                    <span key={f} className="px-2 py-0.5 rounded-full text-xs bg-indigo-100 dark:bg-indigo-900/40 text-indigo-700 dark:text-indigo-300 font-mono">
                      {f}
                    </span>
                  ))
                )}
              </div>
              <div className="grid grid-cols-2 md:grid-cols-3 gap-2 text-xs">
                {[
                  ['Inbound', 'inbound_calling'],
                  ['Outbound / Leads', 'outbound_calling'],
                  ['Lead Management', 'lead_management'],
                  ['CSV Import', 'csv_import'],
                  ['CSV Export', 'csv_export'],
                  ['Campaigns', 'campaigns'],
                  ['Lists', 'lists'],
                  ['WhatsApp', 'whatsapp'],
                ].map(([label, key]) => (
                  <div key={key} className="flex items-center justify-between p-2 rounded border border-indigo-100 dark:border-indigo-800/50 bg-white/70 dark:bg-gray-800/60">
                    <span className="text-gray-600 dark:text-gray-300">{label}</span>
                    <span className={hasFeature(key) ? 'text-emerald-600 font-semibold' : 'text-gray-400'}>
                      {hasFeature(key) ? 'ENABLED' : 'OFF'}
                    </span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}

      {/* ───── Danger Zone ───── */}
      <div className="card border-red-200 dark:border-red-900 bg-red-50/50 dark:bg-red-900/20">
        <h3 className="text-lg font-semibold text-red-800 dark:text-red-300 mb-2 flex items-center gap-2">
          <Trash2 className="w-5 h-5" />
          Danger Zone
        </h3>
        <p className="text-sm text-red-700 dark:text-red-300 mb-4">
          Deleting your account will permanently remove all your data including leads, campaigns, calls, and documents. This cannot be undone.
        </p>
        {!showDeleteConfirm ? (
          <button
            onClick={() => setShowDeleteConfirm(true)}
            className="btn-secondary border-red-300 dark:border-red-800 text-red-700 dark:text-red-300 hover:bg-red-100 dark:hover:bg-red-900/40"
          >
            Delete my account
          </button>
        ) : (
          <div className="space-y-3">
            <p className="text-sm font-medium text-red-800 dark:text-red-300">Are you sure? Type "DELETE" to confirm.</p>
            <div className="flex gap-2">
              <input
                type="text"
                placeholder="Type DELETE"
                id="delete-confirm"
                className="input-field flex-1"
                maxLength={6}
              />
              <button
                onClick={async () => {
                  const confirm = (document.getElementById('delete-confirm') as HTMLInputElement)?.value;
                  if (confirm !== 'DELETE') {
                    toast.error('Please type DELETE to confirm');
                    return;
                  }
                  setDeletingAccount(true);
                  try {
                    await authApi.deleteAccount();
                    toast.success('Account deleted');
                    localStorage.removeItem('access_token');
                    localStorage.removeItem('user');
                    window.location.href = '/login';
                  } catch (err: any) {
                    toast.error(err.response?.data?.detail || 'Failed to delete account');
                  } finally {
                    setDeletingAccount(false);
                  }
                }}
                disabled={deletingAccount}
                className="px-4 py-2 bg-red-600 text-white rounded-lg hover:bg-red-700 disabled:opacity-50"
              >
                {deletingAccount ? 'Deleting...' : 'Confirm Delete'}
              </button>
            </div>
            <button
              onClick={() => setShowDeleteConfirm(false)}
              className="text-sm text-gray-600 dark:text-gray-400 hover:text-gray-800 dark:hover:text-gray-200"
            >
              Cancel
            </button>
          </div>
        )}
      </div>

      {settingsModal && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50"
          role="dialog"
          aria-modal
          aria-labelledby="settings-modal-title"
          onClick={() => setSettingsModal(null)}
        >
          <div
            className="w-full max-w-md rounded-xl bg-white dark:bg-gray-900 shadow-xl border border-gray-200 dark:border-gray-700 p-6"
            onClick={(e) => e.stopPropagation()}
          >
            {settingsModal.type === 'detach' && (
              <>
                <h2 id="settings-modal-title" className="text-lg font-semibold text-gray-900 dark:text-white">
                  Detach phone number?
                </h2>
                <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
                  <span className="font-mono font-medium text-gray-900 dark:text-white">{phoneStatus?.phone_number}</span>{' '}
                  will be removed from your account. Outbound and inbound calls will stop until you add a number again.
                </p>
                {phoneStatus?.is_auto_provisioned ? (
                  <p className="mt-2 text-sm text-gray-500 dark:text-gray-500">
                    This number may be claimed by another account. You can add it again from My phone numbers if it is
                    still available.
                  </p>
                ) : (
                  <p className="mt-2 text-sm text-gray-500 dark:text-gray-500">
                    You can add the same number again anytime from My phone numbers.
                  </p>
                )}
                <div className="mt-6 flex justify-end gap-2">
                  <button type="button" className="btn-secondary" onClick={() => setSettingsModal(null)}>
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="px-4 py-2 text-sm font-medium rounded-lg bg-red-600 text-white hover:bg-red-700"
                    onClick={runDetachNumber}
                    disabled={detachingNumber}
                  >
                    {detachingNumber ? 'Detaching...' : 'Detach'}
                  </button>
                </div>
              </>
            )}

            {settingsModal.type === 'change' && (
              <>
                <h2 id="settings-modal-title" className="text-lg font-semibold text-gray-900 dark:text-white">
                  Change phone number?
                </h2>
                <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
                  Your current number will be released and a new one will be assigned from the pool.
                </p>
                <div className="mt-6 flex justify-end gap-2">
                  <button type="button" className="btn-secondary" onClick={() => setSettingsModal(null)}>
                    Cancel
                  </button>
                  <button type="button" className="btn-primary" onClick={runChangeNumber} disabled={changingNumber}>
                    {changingNumber ? 'Changing...' : 'Change number'}
                  </button>
                </div>
              </>
            )}

            {settingsModal.type === 'number_taken' && (
              <>
                <h2 id="settings-modal-title" className="text-lg font-semibold text-gray-900 dark:text-white">
                  Number unavailable
                </h2>
                <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
                  <span className="font-mono font-medium">{settingsModal.phone}</span> is already assigned to another
                  account. Choose a different number or search for a new one.
                </p>
                <div className="mt-6 flex justify-end">
                  <button type="button" className="btn-primary" onClick={() => setSettingsModal(null)}>
                    OK
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
