import { useEffect, useState } from 'react';
import {
  Plus,
  Play,
  Pause,
  Trash2,
  X,
  Megaphone,
  Phone,
  MailCheck,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { campaignApi } from '../services/api';
import { handleApiError } from '../utils/limitReached';
import { cn, formatDate, getStatusColor } from '../lib/utils';
import type { Campaign } from '../types';

export default function Campaigns() {
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);
  const [showTypeSelector, setShowTypeSelector] = useState(false);
  const [showCreateModal, setShowCreateModal] = useState(false);
  const [selectedType, setSelectedType] = useState<'new_leads' | 'followup'>('new_leads');
  const [form, setForm] = useState({
    name: '',
    description: '',
    campaign_type: 'new_leads' as string,
    max_calls_per_day: 100,
    max_retries: 3,
    calls_per_minute: 2,
  });

  useEffect(() => {
    loadCampaigns();
  }, []);

  const loadCampaigns = async () => {
    try {
      const { data } = await campaignApi.list();
      setCampaigns(data.campaigns || []);
    } catch (err: any) {
      console.error('Failed to load campaigns:', err);
      toast.error(err.response?.data?.detail || 'Failed to load campaigns');
      setCampaigns([]);
    } finally {
      setLoading(false);
    }
  };

  const openTypeSelector = () => setShowTypeSelector(true);

  const selectCampaignType = (type: 'new_leads' | 'followup') => {
    setSelectedType(type);
    setShowTypeSelector(false);
    setForm({ ...form, campaign_type: type });
    setShowCreateModal(true);
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await campaignApi.create(form);
      toast.success('Campaign created');
      setShowCreateModal(false);
      setForm({ name: '', description: '', campaign_type: 'new_leads', max_calls_per_day: 100, max_retries: 3, calls_per_minute: 2 });
      loadCampaigns();
    } catch (err: unknown) {
      handleApiError(err, 'Failed to create campaign');
    }
  };

  const handleStart = async (id: string) => {
    try {
      await campaignApi.start(id);
      toast.success('Campaign started');
      loadCampaigns();
    } catch (err: any) {
      toast.error(err.response?.data?.detail || 'Failed to start campaign');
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
        <button onClick={openTypeSelector} className="btn-primary flex items-center gap-2">
          <Plus className="w-4 h-4" /> New Campaign
        </button>
      </div>

      {campaigns.length === 0 ? (
        <div className="card text-center py-12">
          <Megaphone className="w-12 h-12 text-gray-300 mx-auto mb-4" />
          <p className="text-gray-500">No campaigns yet. Create your first campaign to start calling leads.</p>
        </div>
      ) : (
        <div className="grid gap-4">
          {campaigns.map((campaign) => (
            <div key={campaign.id} className="card">
              <div className="flex items-start justify-between">
                <div className="flex-1">
                  <div className="flex items-center gap-3 mb-2">
                    <h3 className="text-lg font-semibold text-gray-900 dark:text-white">{campaign.name}</h3>
                    {campaign.campaign_type === 'followup' ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400">
                        <MailCheck className="w-3 h-3" /> Follow-up
                      </span>
                    ) : (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400">
                        <Phone className="w-3 h-3" /> Cold Calling
                      </span>
                    )}
                    <span className={cn('badge', getStatusColor(campaign.status))}>{campaign.status}</span>
                  </div>
                  {campaign.description && (
                    <p className="text-sm text-gray-500 mb-3">{campaign.description}</p>
                  )}
                  <div className="flex flex-wrap gap-6 text-sm">
                    <div>
                      <span className="text-gray-500">Total Leads:</span>
                      <span className="ml-1 font-medium text-gray-700">{campaign.total_leads}</span>
                    </div>
                    <div>
                      <span className="text-gray-500">Calls Made:</span>
                      <span className="ml-1 font-medium text-gray-700">{campaign.completed_calls}</span>
                    </div>
                    <div>
                      <span className="text-gray-500">Meetings:</span>
                      <span className="ml-1 font-medium text-emerald-600">{campaign.meetings_booked}</span>
                    </div>
                    <div>
                      <span className="text-gray-500">Max/Day:</span>
                      <span className="ml-1 font-medium text-gray-700">{campaign.max_calls_per_day}</span>
                    </div>
                    <div>
                      <span className="text-gray-500">Created:</span>
                      <span className="ml-1 font-medium text-gray-700">{formatDate(campaign.created_at)}</span>
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-1 ml-4">
                  {(campaign.status === 'draft' || campaign.status === 'paused') && (
                    <button
                      onClick={() => handleStart(campaign.id)}
                      className="p-2 text-green-600 hover:bg-green-50 rounded-lg transition-colors"
                      title="Start campaign"
                    >
                      <Play className="w-5 h-5" />
                    </button>
                  )}
                  {campaign.status === 'active' && (
                    <button
                      onClick={() => handlePause(campaign.id)}
                      className="p-2 text-yellow-600 hover:bg-yellow-50 rounded-lg transition-colors"
                      title="Pause campaign"
                    >
                      <Pause className="w-5 h-5" />
                    </button>
                  )}
                  {campaign.status !== 'active' && (
                    <button
                      onClick={() => handleDelete(campaign.id)}
                      className="p-2 text-red-500 hover:bg-red-50 rounded-lg transition-colors"
                      title="Delete campaign"
                    >
                      <Trash2 className="w-5 h-5" />
                    </button>
                  )}
                </div>
              </div>

              {/* Progress bar */}
              {campaign.total_leads > 0 && (
                <div className="mt-4">
                  <div className="flex justify-between text-xs text-gray-500 mb-1">
                    <span>Progress</span>
                    <span>{Math.round((campaign.completed_calls / campaign.total_leads) * 100)}%</span>
                  </div>
                  <div className="w-full bg-gray-100 rounded-full h-2">
                    <div
                      className="bg-primary-500 h-2 rounded-full transition-all"
                      style={{ width: `${Math.min(100, (campaign.completed_calls / campaign.total_leads) * 100)}%` }}
                    />
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Campaign Type Selector Modal */}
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
                  <MailCheck className="w-7 h-7 text-purple-600 dark:text-purple-400" />
                </div>
                <div className="text-center">
                  <h4 className="font-semibold text-gray-900 dark:text-white">Lead Follow-up</h4>
                  <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                    Send follow-up emails to leads you've already called
                  </p>
                </div>
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Create Modal */}
      {showCreateModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-xl w-full max-w-md p-6">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-3">
                <h3 className="text-lg font-semibold text-gray-900 dark:text-white">
                  {form.campaign_type === 'followup' ? 'New Follow-up Campaign' : 'New Leads Campaign'}
                </h3>
                {form.campaign_type === 'followup' ? (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400">
                    <MailCheck className="w-3 h-3" /> Follow-up
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400">
                    <Phone className="w-3 h-3" /> Calling
                  </span>
                )}
              </div>
              <button onClick={() => setShowCreateModal(false)} className="p-1 hover:bg-gray-100 dark:hover:bg-gray-700 rounded">
                <X className="w-5 h-5 text-gray-500" />
              </button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3">
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Campaign Name *</label>
                <input
                  type="text"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="input-field"
                  placeholder={form.campaign_type === 'followup' ? 'Q1 Follow-up Campaign' : 'Q1 Outreach Campaign'}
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
                  placeholder={form.campaign_type === 'followup' ? 'Follow up with interested leads from last month...' : 'Campaign description...'}
                />
              </div>
              <div className="grid grid-cols-3 gap-3">
                <div>
                  <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                    {form.campaign_type === 'followup' ? 'Max Emails/Day' : 'Max Calls/Day'}
                  </label>
                  <input
                    type="number"
                    value={form.max_calls_per_day}
                    onChange={(e) => setForm({ ...form, max_calls_per_day: parseInt(e.target.value) })}
                    className="input-field"
                    min={1}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">Max Retries</label>
                  <input
                    type="number"
                    value={form.max_retries}
                    onChange={(e) => setForm({ ...form, max_retries: parseInt(e.target.value) })}
                    className="input-field"
                    min={0}
                    max={10}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">
                    {form.campaign_type === 'followup' ? 'Emails/Min' : 'Calls/Min'}
                  </label>
                  <input
                    type="number"
                    value={form.calls_per_minute}
                    onChange={(e) => setForm({ ...form, calls_per_minute: parseInt(e.target.value) })}
                    className="input-field"
                    min={1}
                    max={10}
                  />
                </div>
              </div>
              <div className="flex gap-2 pt-2">
                <button type="button" onClick={() => setShowCreateModal(false)} className="btn-secondary flex-1">Cancel</button>
                <button type="submit" className="btn-primary flex-1">Create Campaign</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
