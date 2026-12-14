import { useCallback, useEffect, useState } from 'react';
import {
  Plus,
  Play,
  Pause,
  Trash2,
  X,
  Megaphone,
  Phone,
  PhoneForwarded,
  Pencil,
  Clock,
  Bot,
  FileText,
  ExternalLink,
  Eye,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { agentVoicesApi, campaignApi, documentApi, productProjectApi } from '../services/api';
import { AgentPresetIcon } from '../lib/agentPresetIcons';
import { handleApiError } from '../utils/limitReached';
import { cn, formatDate, getStatusColor } from '../lib/utils';
import { usePlanFeatures } from '../hooks/usePlanFeatures';
import type { AgentVoicePreset, Campaign, Document, ProductProject } from '../types';
import { deriveCampaignStats, statsFromActivity } from '../lib/campaignStats';

const WEEKDAYS = [
  { value: 0, label: 'Mon' },
  { value: 1, label: 'Tue' },
  { value: 2, label: 'Wed' },
  { value: 3, label: 'Thu' },
  { value: 4, label: 'Fri' },
  { value: 5, label: 'Sat' },
  { value: 6, label: 'Sun' },
];

const TIMEZONES = [
  'UTC',
  'America/New_York',
  'America/Chicago',
  'America/Denver',
  'America/Los_Angeles',
  'Europe/London',
  'Europe/Paris',
  'Asia/Kolkata',
  'Asia/Singapore',
  'Australia/Sydney',
];

interface CampaignFormState {
  name: string;
  description: string;
  campaign_type: string;
  max_calls_per_day: number;
  max_retries: number;
  calls_per_minute: number;
  schedule_enabled: boolean;
  schedule_days: number[];
  start_hour: number;
  end_hour: number;
  timezone: string;
  agent_prompt_override: string;
  agent_voice_preset: string;
  knowledge_document_id: string;
  product_project_id: string;
  catalog_knowledge_document_id: string;
}

const DEFAULT_FORM: CampaignFormState = {
  name: '',
  description: '',
  campaign_type: 'new_leads',
  max_calls_per_day: 100,
  max_retries: 3,
  calls_per_minute: 2,
  schedule_enabled: false,
  schedule_days: [0, 1, 2, 3, 4],
  start_hour: 9,
  end_hour: 17,
  timezone: 'UTC',
  agent_prompt_override: '',
  agent_voice_preset: '',
  knowledge_document_id: '',
  product_project_id: '',
  catalog_knowledge_document_id: '',
};

function campaignToForm(campaign: Campaign): CampaignFormState {
  const cfg = campaign.schedule_config as Record<string, unknown> | null;
  const days = Array.isArray(cfg?.days)
    ? (cfg.days as number[]).map((d) => Number(d))
    : [0, 1, 2, 3, 4];
  return {
    name: campaign.name,
    description: campaign.description || '',
    campaign_type: campaign.campaign_type,
    max_calls_per_day: campaign.max_calls_per_day,
    max_retries: campaign.max_retries,
    calls_per_minute: campaign.calls_per_minute,
    schedule_enabled: Boolean(cfg && Object.keys(cfg).length > 0),
    schedule_days: days,
    start_hour: Number(cfg?.start_hour ?? 9),
    end_hour: Number(cfg?.end_hour ?? 17),
    timezone: String(cfg?.timezone ?? 'UTC'),
    agent_prompt_override: campaign.agent_prompt_override || '',
    agent_voice_preset: campaign.agent_voice_preset || '',
    knowledge_document_id: campaign.knowledge_document_id || '',
    product_project_id: campaign.product_project_id || '',
    catalog_knowledge_document_id: campaign.catalog_knowledge_document_id || '',
  };
}

function formToPayload(form: CampaignFormState, opts: { scheduling: boolean; customPrompt: boolean }) {
  const payload: Record<string, unknown> = {
    name: form.name,
    description: form.description || null,
    campaign_type: form.campaign_type,
    max_calls_per_day: form.max_calls_per_day,
    max_retries: form.max_retries,
    calls_per_minute: form.calls_per_minute,
  };
  if (opts.scheduling && form.schedule_enabled) {
    payload.schedule_config = {
      days: form.schedule_days,
      start_hour: form.start_hour,
      end_hour: form.end_hour,
      timezone: form.timezone,
    };
  } else if (opts.scheduling) {
    payload.schedule_config = null;
  }
  if (opts.customPrompt) {
    payload.agent_prompt_override = form.agent_prompt_override.trim() || null;
  }
  payload.agent_voice_preset = form.agent_voice_preset.trim() || null;
  payload.knowledge_document_id = form.knowledge_document_id.trim() || null;
  payload.product_project_id = form.product_project_id.trim() || null;
  payload.catalog_knowledge_document_id = form.catalog_knowledge_document_id.trim() || null;
  return payload;
}

function openCampaignInNewTab(id: string) {
  window.open(`${window.location.origin}/app/campaigns/${id}/view`, '_blank', 'noopener,noreferrer');
}

function formatScheduleSummary(cfg: Record<string, unknown> | null): string | null {
  if (!cfg || Object.keys(cfg).length === 0) return null;
  const days = Array.isArray(cfg.days) ? (cfg.days as number[]) : [0, 1, 2, 3, 4];
  const dayLabels = days
    .map((d) => WEEKDAYS.find((w) => w.value === d)?.label)
    .filter(Boolean)
    .join(', ');
  const start = Number(cfg.start_hour ?? 9);
  const end = Number(cfg.end_hour ?? 17);
  const tz = String(cfg.timezone ?? 'UTC');
  return `${dayLabels || 'Mon–Fri'} · ${start}:00–${end}:00 · ${tz}`;
}

export default function Campaigns() {
  const { hasFeature } = usePlanFeatures();
  const canSchedule = hasFeature('campaign_scheduling');
  const canCustomPrompt = hasFeature('custom_agent_prompt');

  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [showTypeSelector, setShowTypeSelector] = useState(false);
  const [showFormModal, setShowFormModal] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<CampaignFormState>(DEFAULT_FORM);
  const [voicePresets, setVoicePresets] = useState<AgentVoicePreset[]>([]);
  const [callingDocuments, setCallingDocuments] = useState<Document[]>([]);
  const [catalogs, setCatalogs] = useState<ProductProject[]>([]);
  const [catalogDocuments, setCatalogDocuments] = useState<Document[]>([]);
  const [statsEnriching, setStatsEnriching] = useState(false);

  useEffect(() => {
    loadCampaigns();
  }, []);

  const enrichCampaignStats = useCallback(async (items: Campaign[]) => {
    if (items.length === 0) return;
    const needsEnrich = items.filter((c) => {
      const assigned = c.leads_assigned ?? 0;
      const fromBd = c.lead_status_breakdown
        ? Object.values(c.lead_status_breakdown).reduce((s, n) => s + (n || 0), 0)
        : 0;
      return assigned <= 0 && fromBd <= 0;
    });
    if (needsEnrich.length === 0) return;

    setStatsEnriching(true);
    const patches: Record<string, Partial<Campaign>> = {};
    await Promise.all(
      needsEnrich.map(async (c) => {
        try {
          const { data } = await campaignApi.getActivity(c.id);
          patches[c.id] = statsFromActivity(data);
        } catch {
          // ignore per-row failures
        }
      }),
    );
    if (Object.keys(patches).length > 0) {
      setCampaigns((prev) => prev.map((c) => (patches[c.id] ? { ...c, ...patches[c.id] } : c)));
    }
    setStatsEnriching(false);
  }, []);

  useEffect(() => {
    if (!showFormModal) return;
    void (async () => {
      try {
        const [presetsRes, docsRes, catalogsRes] = await Promise.all([
          agentVoicesApi.getPresets(),
          documentApi.list('calling'),
          productProjectApi.list({ page_size: 100 }),
        ]);
        const presets = presetsRes.data.presets || [];
        setVoicePresets(presets);
        setCallingDocuments(docsRes.data.documents || []);
        setCatalogs(catalogsRes.data.projects || []);
        setForm((prev) => ({
          ...prev,
          agent_voice_preset:
            prev.agent_voice_preset || presets[0]?.id || '',
        }));
      } catch (err) {
        console.error('Failed to load campaign agent/document options', err);
      }
    })();
  }, [showFormModal]);

  useEffect(() => {
    if (!form.product_project_id) {
      setCatalogDocuments([]);
      return;
    }
    void (async () => {
      try {
        const { data } = await documentApi.list('ecommerce', undefined, form.product_project_id);
        setCatalogDocuments(data.documents || []);
      } catch {
        setCatalogDocuments([]);
      }
    })();
  }, [form.product_project_id]);

  const loadCampaigns = async () => {
    try {
      const { data } = await campaignApi.list();
      const list = data.campaigns || [];
      setCampaigns(list);
      void enrichCampaignStats(list);
    } catch (err: unknown) {
      console.error('Failed to load campaigns:', err);
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Failed to load campaigns');
      setCampaigns([]);
    } finally {
      setLoading(false);
    }
  };

  const resetForm = () => {
    setForm(DEFAULT_FORM);
    setEditingId(null);
  };

  const openCreate = () => setShowTypeSelector(true);

  const selectCampaignType = (type: 'new_leads' | 'followup') => {
    resetForm();
    setForm({ ...DEFAULT_FORM, campaign_type: type });
    setShowTypeSelector(false);
    setShowFormModal(true);
  };

  const openEdit = (campaign: Campaign) => {
    if (campaign.status === 'active') {
      toast.error('Pause the campaign before editing');
      return;
    }
    setEditingId(campaign.id);
    setForm(campaignToForm(campaign));
    setShowFormModal(true);
  };

  const toggleDay = (day: number) => {
    setForm((prev) => ({
      ...prev,
      schedule_days: prev.schedule_days.includes(day)
        ? prev.schedule_days.filter((d) => d !== day)
        : [...prev.schedule_days, day].sort((a, b) => a - b),
    }));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const payload = formToPayload(form, {
      scheduling: canSchedule,
      customPrompt: canCustomPrompt,
    });
    try {
      if (editingId) {
        await campaignApi.update(editingId, payload);
        toast.success('Campaign updated');
      } else {
        await campaignApi.create(payload);
        toast.success('Campaign created');
      }
      setShowFormModal(false);
      resetForm();
      loadCampaigns();
    } catch (err: unknown) {
      handleApiError(err, editingId ? 'Failed to update campaign' : 'Failed to create campaign');
    }
  };

  const handleStart = async (id: string) => {
    try {
      await campaignApi.start(id);
      toast.success('Campaign is calling now.');
      loadCampaigns();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Failed to start campaign');
    }
  };

  const handlePause = async (id: string) => {
    try {
      await campaignApi.pause(id);
      toast.success('Campaign paused');
      loadCampaigns();
    } catch (err: unknown) {
      handleApiError(err, 'Failed to pause campaign');
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this campaign?')) return;
    try {
      await campaignApi.delete(id);
      toast.success('Campaign deleted');
      loadCampaigns();
    } catch (err: unknown) {
      handleApiError(err, 'Failed to delete campaign');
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
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Campaigns</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">Manage your calling and follow-up campaigns</p>
        </div>
        <button onClick={openCreate} className="btn-primary flex items-center gap-2">
          <Plus className="w-4 h-4" /> New Campaign
        </button>
      </div>

      {campaigns.length === 0 ? (
        <div className="card text-center py-12">
          <Megaphone className="w-12 h-12 text-gray-300 mx-auto mb-4" />
          <p className="text-gray-500">No campaigns yet. Create your first campaign to start calling leads.</p>
        </div>
      ) : (
        <div className="card p-0 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="bg-gray-50 dark:bg-gray-900/60 border-b border-gray-100 dark:border-gray-700 text-left text-xs text-gray-500 uppercase tracking-wide">
                <tr>
                  <th className="px-4 py-3 font-medium">Campaign</th>
                  <th className="px-4 py-3 font-medium">Type</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                  <th className="px-4 py-3 font-medium text-right">Assigned</th>
                  <th className="px-4 py-3 font-medium text-right">Eligible</th>
                  <th className="px-4 py-3 font-medium text-right">Not dialed</th>
                  <th className="px-4 py-3 font-medium text-right">Calls</th>
                  <th className="px-4 py-3 font-medium text-right">Meetings</th>
                  <th className="px-4 py-3 font-medium text-right">Progress</th>
                  <th className="px-4 py-3 font-medium">Created</th>
                  <th className="px-4 py-3 font-medium text-right w-56">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                {campaigns.map((campaign) => {
                  const { assigned, callable, skipped, dialed } = deriveCampaignStats(campaign);
                  const progressDenom = assigned;
                  const progressPct =
                    progressDenom > 0 ? Math.min(100, Math.round((dialed / progressDenom) * 100)) : 0;
                  return (
                    <tr key={campaign.id} className="hover:bg-gray-50/80 dark:hover:bg-gray-800/40">
                      <td className="px-4 py-3">
                        <span className="font-semibold text-gray-900 dark:text-white">{campaign.name}</span>
                        {campaign.description && (
                          <p className="text-xs text-gray-400 truncate max-w-[200px]">{campaign.description}</p>
                        )}
                      </td>
                      <td className="px-4 py-3 whitespace-nowrap">
                        {campaign.campaign_type === 'followup' ? (
                          <span className="inline-flex items-center gap-1 text-xs text-purple-700 dark:text-purple-300">
                            <PhoneForwarded className="w-3 h-3" /> Follow-up
                          </span>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-xs text-blue-700 dark:text-blue-300">
                            <Phone className="w-3 h-3" /> Cold
                          </span>
                        )}
                      </td>
                      <td className="px-4 py-3">
                        <span className={cn('badge text-xs', getStatusColor(campaign.status))}>{campaign.status}</span>
                      </td>
                      <td className="px-4 py-3 text-right font-medium tabular-nums">
                        {assigned > 0 ? assigned : statsEnriching ? '…' : 0}
                      </td>
                      <td className="px-4 py-3 text-right font-medium tabular-nums text-emerald-600 dark:text-emerald-400">
                        {statsEnriching && assigned === 0 ? '…' : callable}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-gray-500">
                        {statsEnriching && assigned === 0 ? '…' : skipped}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums">{campaign.completed_calls}</td>
                      <td className="px-4 py-3 text-right tabular-nums">{campaign.meetings_booked}</td>
                      <td className="px-4 py-3 text-right text-xs tabular-nums text-gray-500">
                        {progressDenom > 0 ? `${progressPct}%` : '—'}
                      </td>
                      <td className="px-4 py-3 text-xs text-gray-500 whitespace-nowrap">{formatDate(campaign.created_at)}</td>
                      <td className="px-4 py-3">
                        <div className="flex items-center justify-end gap-0.5">
                          <button
                            type="button"
                            onClick={() => openCampaignInNewTab(campaign.id)}
                            className="p-2 text-primary-600 hover:bg-primary-50 dark:hover:bg-primary-900/20 rounded-lg"
                            title="Open full view in new tab"
                          >
                            <ExternalLink className="w-4 h-4" />
                          </button>
                          <button
                            type="button"
                            onClick={() => openCampaignInNewTab(campaign.id)}
                            className="p-2 text-gray-600 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg text-xs font-medium hidden sm:inline-flex items-center gap-1"
                            title="View details"
                          >
                            <Eye className="w-4 h-4" />
                            View
                          </button>
                          {campaign.status !== 'active' && (
                            <button
                              type="button"
                              onClick={() => openEdit(campaign)}
                              className="p-2 text-gray-600 hover:bg-gray-50 rounded-lg"
                              title="Edit"
                            >
                              <Pencil className="w-4 h-4" />
                            </button>
                          )}
                          {(campaign.status === 'draft' || campaign.status === 'paused' || campaign.status === 'completed') && (
                            <button
                              type="button"
                              onClick={() => handleStart(campaign.id)}
                              className="p-2 rounded-full bg-green-600 text-white hover:bg-green-700"
                              aria-label={campaign.status === 'completed' ? 'Play again' : 'Start campaign'}
                              title={campaign.status === 'completed' ? 'Play again' : 'Start'}
                            >
                              <Play className="w-4 h-4 fill-current" />
                            </button>
                          )}
                          {campaign.status === 'active' && (
                            <button
                              type="button"
                              onClick={() => handlePause(campaign.id)}
                              className="p-2 rounded-full bg-yellow-100 text-yellow-800 hover:bg-yellow-200"
                              aria-label="Pause campaign"
                              title="Pause"
                            >
                              <Pause className="w-4 h-4 fill-current" />
                            </button>
                          )}
                          {campaign.status !== 'active' && (
                            <button
                              type="button"
                              onClick={() => handleDelete(campaign.id)}
                              className="p-2 text-red-500 hover:bg-red-50 rounded-lg"
                              title="Delete"
                            >
                              <Trash2 className="w-4 h-4" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {showTypeSelector && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-xl w-full max-w-lg p-6">
            <div className="flex items-center justify-between mb-6">
              <h3 className="text-lg font-semibold text-gray-900 dark:text-white">Choose Campaign Type</h3>
              <button onClick={() => setShowTypeSelector(false)} className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded">
                <X className="w-5 h-5 text-gray-500" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-4">
              <button
                onClick={() => selectCampaignType('new_leads')}
                className="flex flex-col items-center gap-3 p-6 border-2 border-gray-200 dark:border-gray-600 rounded-xl hover:border-primary-500 dark:hover:border-primary-500 hover:bg-primary-50 dark:hover:bg-primary-900/10 transition-all group"
              >
                <div className="w-14 h-14 rounded-full bg-blue-100 dark:bg-blue-900/30 flex items-center justify-center group-hover:scale-110 transition-transform">
                  <Phone className="w-7 h-7 text-blue-600 dark:text-blue-400" />
                </div>
                <div className="text-center">
                  <h4 className="font-semibold text-gray-900 dark:text-white">New Leads Campaign</h4>
                  <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                    Cold call new leads to introduce your services and book meetings
                  </p>
                </div>
              </button>
              <button
                onClick={() => selectCampaignType('followup')}
                className="flex flex-col items-center gap-3 p-6 border-2 border-gray-200 dark:border-gray-600 rounded-xl hover:border-purple-500 dark:hover:border-purple-500 hover:bg-purple-50 dark:hover:bg-purple-900/10 transition-all group"
              >
                <div className="w-14 h-14 rounded-full bg-purple-100 dark:bg-purple-900/30 flex items-center justify-center group-hover:scale-110 transition-transform">
                  <PhoneForwarded className="w-7 h-7 text-purple-600 dark:text-purple-400" />
                </div>
                <div className="text-center">
                  <h4 className="font-semibold text-gray-900 dark:text-white">Follow-up Calls</h4>
                  <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                    Call leads you&apos;ve already spoken with (contacted, interested, no answer, and more)
                  </p>
                </div>
              </button>
            </div>
          </div>
        </div>
      )}

      {showFormModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4 overflow-y-auto">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-xl w-full max-w-lg p-6 my-8">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                  {editingId
                    ? 'Edit Campaign'
                    : form.campaign_type === 'followup'
                      ? 'New Follow-up Campaign'
                      : 'New Leads Campaign'}
                </h3>
              </div>
              <button
                onClick={() => { setShowFormModal(false); resetForm(); }}
                className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded"
              >
                <X className="w-5 h-5 text-gray-500" />
              </button>
            </div>
            <form onSubmit={handleSubmit} className="space-y-4 max-h-[70vh] overflow-y-auto pr-1">
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Campaign Name *</label>
                <input
                  type="text"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="input-field"
                  required
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Description</label>
                <textarea
                  value={form.description}
                  onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className="input-field"
                  rows={2}
                />
              </div>

              <div className="rounded-lg border border-gray-200 dark:border-gray-600 p-4 space-y-3">
                <div className="flex items-center gap-2">
                  <Bot className="w-4 h-4 text-primary-600" />
                  <span className="text-sm font-semibold text-gray-900 dark:text-white">AI agent & knowledge</span>
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Calling agent</label>
                  {voicePresets.length === 0 ? (
                    <p className="text-xs text-amber-700 dark:text-amber-300">No voice agents in your package. Check Billing or Settings.</p>
                  ) : (
                    <select
                      value={form.agent_voice_preset}
                      onChange={(e) => setForm({ ...form, agent_voice_preset: e.target.value })}
                      className="input-field"
                      required
                    >
                      {voicePresets.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name}
                        </option>
                      ))}
                    </select>
                  )}
                  {form.agent_voice_preset && (
                    <div className="flex items-center gap-2 mt-2 text-xs text-gray-500 dark:text-gray-400">
                      <AgentPresetIcon presetId={form.agent_voice_preset} className="w-5 h-5" />
                      {voicePresets.find((p) => p.id === form.agent_voice_preset)?.description}
                    </div>
                  )}
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1 flex items-center gap-1">
                    <FileText className="w-3.5 h-3.5" />
                    Calling document (optional)
                  </label>
                  <select
                    value={form.knowledge_document_id}
                    onChange={(e) => setForm({ ...form, knowledge_document_id: e.target.value })}
                    className="input-field"
                  >
                    <option value="">All calling documents (default)</option>
                    {callingDocuments.map((doc) => (
                      <option key={doc.id} value={doc.id}>
                        {doc.original_filename || doc.filename || doc.id}
                      </option>
                    ))}
                  </select>
                  <p className="text-[11px] text-gray-400 mt-1">
                    Calling knowledge only — separate from chat or catalog docs. Upload under Calling → Documents.
                  </p>
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                    Product catalog (optional)
                  </label>
                  <select
                    value={form.product_project_id}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        product_project_id: e.target.value,
                        catalog_knowledge_document_id: '',
                      })
                    }
                    className="input-field"
                  >
                    <option value="">No catalog — all products</option>
                    {catalogs.map((c) => (
                      <option key={c.id} value={c.id}>
                        {c.name}
                      </option>
                    ))}
                  </select>
                  <p className="text-[11px] text-gray-400 mt-1">
                    Limits product answers to one catalog (e.g. Ecommerce Order Taker campaigns).
                  </p>
                </div>
                {form.product_project_id && (
                  <div>
                    <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                      Catalog document (optional)
                    </label>
                    <select
                      value={form.catalog_knowledge_document_id}
                      onChange={(e) => setForm({ ...form, catalog_knowledge_document_id: e.target.value })}
                      className="input-field"
                    >
                      <option value="">All documents in this catalog</option>
                      {catalogDocuments.map((doc) => (
                        <option key={doc.id} value={doc.id}>
                          {doc.original_filename || doc.filename}
                        </option>
                      ))}
                    </select>
                    <p className="text-[11px] text-gray-400 mt-1">
                      Upload under Chat → Product Catalogs → [catalog] → Knowledge Base (not calling documents).
                    </p>
                  </div>
                )}
              </div>

              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">Max Calls/Day</label>
                  <input
                    type="number"
                    value={form.max_calls_per_day}
                    onChange={(e) => setForm({ ...form, max_calls_per_day: parseInt(e.target.value, 10) || 1 })}
                    className="input-field"
                    min={1}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">Max Retries</label>
                  <input
                    type="number"
                    value={form.max_retries}
                    onChange={(e) => setForm({ ...form, max_retries: parseInt(e.target.value, 10) || 0 })}
                    className="input-field"
                    min={0}
                    max={10}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">Calls/Min</label>
                  <input
                    type="number"
                    value={form.calls_per_minute}
                    onChange={(e) => setForm({ ...form, calls_per_minute: parseInt(e.target.value, 10) || 1 })}
                    className="input-field"
                    min={1}
                    max={10}
                  />
                </div>
              </div>

              {canSchedule && (
                <div className="rounded-lg border border-gray-200 dark:border-gray-600 p-4 space-y-3">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <Clock className="w-4 h-4 text-amber-600" />
                      <span className="text-sm font-semibold text-gray-900 dark:text-white">Campaign Scheduling</span>
                    </div>
                    <label className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={form.schedule_enabled}
                        onChange={(e) => setForm({ ...form, schedule_enabled: e.target.checked })}
                        className="rounded border-gray-300 text-primary-600"
                      />
                      Enable schedule
                    </label>
                  </div>
                  {form.schedule_enabled && (
                    <>
                      <div>
                        <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-2">Allowed days</label>
                        <div className="flex flex-wrap gap-2">
                          {WEEKDAYS.map((d) => (
                            <button
                              key={d.value}
                              type="button"
                              onClick={() => toggleDay(d.value)}
                              className={cn(
                                'px-3 py-1 rounded-full text-xs font-medium border transition-colors',
                                form.schedule_days.includes(d.value)
                                  ? 'bg-amber-100 border-amber-400 text-amber-900 dark:bg-amber-900/30 dark:border-amber-600 dark:text-amber-200'
                                  : 'bg-gray-50 border-gray-200 text-gray-500 dark:bg-gray-700 dark:border-gray-600',
                              )}
                            >
                              {d.label}
                            </button>
                          ))}
                        </div>
                      </div>
                      <div className="grid grid-cols-2 gap-3">
                        <div>
                          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Start hour (0–23)</label>
                          <input
                            type="number"
                            value={form.start_hour}
                            onChange={(e) => setForm({ ...form, start_hour: parseInt(e.target.value, 10) || 0 })}
                            className="input-field"
                            min={0}
                            max={23}
                          />
                        </div>
                        <div>
                          <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">End hour (0–23)</label>
                          <input
                            type="number"
                            value={form.end_hour}
                            onChange={(e) => setForm({ ...form, end_hour: parseInt(e.target.value, 10) || 1 })}
                            className="input-field"
                            min={1}
                            max={24}
                          />
                        </div>
                      </div>
                      <div>
                        <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Timezone</label>
                        <select
                          value={form.timezone}
                          onChange={(e) => setForm({ ...form, timezone: e.target.value })}
                          className="input-field"
                        >
                          {TIMEZONES.map((tz) => (
                            <option key={tz} value={tz}>{tz}</option>
                          ))}
                        </select>
                      </div>
                    </>
                  )}
                </div>
              )}

              {canCustomPrompt && (
                <div className="rounded-lg border border-gray-200 dark:border-gray-600 p-4 space-y-2">
                  <div className="flex items-center gap-2">
                    <Bot className="w-4 h-4 text-indigo-600" />
                    <span className="text-sm font-semibold text-gray-900 dark:text-white">Custom Agent Prompt</span>
                  </div>
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Override the default AI system prompt for calls in this campaign only.
                  </p>
                  <textarea
                    value={form.agent_prompt_override}
                    onChange={(e) => setForm({ ...form, agent_prompt_override: e.target.value })}
                    className="input-field font-mono text-sm"
                    rows={4}
                    placeholder="e.g. Focus on booking demos. Mention our 30-day trial..."
                  />
                </div>
              )}

              <div className="flex gap-2 pt-2 sticky bottom-0 bg-white dark:bg-gray-800">
                <button
                  type="button"
                  onClick={() => { setShowFormModal(false); resetForm(); }}
                  className="btn-secondary flex-1"
                >
                  Cancel
                </button>
                <button type="submit" className="btn-primary flex-1">
                  {editingId ? 'Save Changes' : 'Create Campaign'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
