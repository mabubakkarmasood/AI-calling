import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { ArrowLeft, Loader2, Pause, Phone, PhoneForwarded, Play } from 'lucide-react';
import toast from 'react-hot-toast';
import { campaignApi } from '../services/api';
import type { Campaign, CampaignActivity } from '../types';
import { cn, formatDate, getStatusColor } from '../lib/utils';
import { deriveCampaignStats } from '../lib/campaignStats';
import { CampaignActivityPanel } from '../components/campaign/CampaignPanels';
import { handleApiError } from '../utils/limitReached';

export default function CampaignView() {
  const { campaignId = '' } = useParams<{ campaignId: string }>();
  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [activity, setActivity] = useState<CampaignActivity | null>(null);
  const [loading, setLoading] = useState(true);
  const [activityLoading, setActivityLoading] = useState(false);

  const loadActivity = useCallback(async (silent = false) => {
    if (!campaignId) return;
    if (!silent) setActivityLoading(true);
    try {
      const { data } = await campaignApi.getActivity(campaignId);
      setActivity(data);
    } catch (err) {
      console.error(err);
      if (!silent) toast.error('Failed to load live activity');
    } finally {
      if (!silent) setActivityLoading(false);
    }
  }, [campaignId]);

  const loadAll = useCallback(async () => {
    if (!campaignId) return;
    setLoading(true);
    try {
      const [campRes] = await Promise.all([campaignApi.get(campaignId)]);
      setCampaign(campRes.data);
      await loadActivity(true);
    } catch (err) {
      handleApiError(err, 'Campaign not found');
    } finally {
      setLoading(false);
    }
  }, [campaignId, loadActivity]);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!campaign?.status || campaign.status !== 'active') return;
    const timer = window.setInterval(() => void loadActivity(true), 4000);
    return () => window.clearInterval(timer);
  }, [campaign?.status, loadActivity]);

  const handleStart = async () => {
    if (!campaignId) return;
    try {
      await campaignApi.start(campaignId);
      toast.success(
        campaign?.status === 'completed'
          ? 'Running again. New leads and failed/no-answer numbers will be dialed.'
          : 'Campaign is calling now.',
      );
      await loadAll();
    } catch (err) {
      handleApiError(err, 'Failed to start');
    }
  };

  const handlePause = async () => {
    if (!campaignId) return;
    try {
      await campaignApi.pause(campaignId);
      toast.success('Campaign paused');
      await loadAll();
    } catch (err) {
      handleApiError(err, 'Failed to pause');
    }
  };

  if (loading && !campaign) {
    return (
      <div className="flex flex-col items-center justify-center min-h-[40vh] gap-3">
        <Loader2 className="w-8 h-8 animate-spin text-primary-600" />
        <p className="text-sm text-gray-500">Loading campaign…</p>
      </div>
    );
  }

  if (!campaign) {
    return (
      <div className="card text-center py-12">
        <p className="text-gray-500">Campaign not found.</p>
        <Link to="/app/campaigns" className="text-primary-600 text-sm mt-2 inline-block">
          Back to campaigns
        </Link>
      </div>
    );
  }

  const stats = deriveCampaignStats(campaign, activity);
  const progressDenom = stats.assigned;
  const progressPct =
    progressDenom > 0 ? Math.min(100, Math.round((stats.dialed / progressDenom) * 100)) : 0;

  return (
    <div className="space-y-6 max-w-6xl mx-auto p-4 md:p-6">
      <div>
        <Link
          to="/app/campaigns"
          className="inline-flex items-center gap-1 text-sm text-gray-500 hover:text-gray-800 dark:hover:text-gray-200"
        >
          <ArrowLeft className="w-4 h-4" /> All campaigns
        </Link>
      </div>

      <div className="card">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-3 flex-wrap mb-2">
              <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{campaign.name}</h1>
              {campaign.campaign_type === 'followup' ? (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-purple-100 text-purple-700 dark:bg-purple-900/30 dark:text-purple-400">
                  <PhoneForwarded className="w-3 h-3" /> Follow-up calls
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-blue-100 text-blue-700 dark:bg-blue-900/30 dark:text-blue-400">
                  <Phone className="w-3 h-3" /> Cold calling
                </span>
              )}
              <span className={cn('badge', getStatusColor(campaign.status))}>{campaign.status}</span>
            </div>
            {campaign.description && <p className="text-sm text-gray-500 mb-3">{campaign.description}</p>}
            <div className="flex flex-wrap gap-5 text-sm text-gray-600 dark:text-gray-300">
              <span>
                <strong className="text-gray-900 dark:text-white">{stats.assigned}</strong> assigned
              </span>
              <span>
                <strong className="text-emerald-600">{stats.callable}</strong> eligible to call
              </span>
              {stats.skipped > 0 && (
                <span>
                  <strong>{stats.skipped}</strong> not dialed
                </span>
              )}
              <span>{campaign.completed_calls} calls made</span>
              <span>{campaign.meetings_booked} meetings</span>
              <span className="text-gray-400">Created {formatDate(campaign.created_at)}</span>
            </div>
            {progressDenom > 0 && (
              <div className="mt-4 max-w-md">
                <div className="flex justify-between text-xs text-gray-500 mb-1">
                  <span>Dial progress</span>
                  <span>
                    {stats.dialed}/{progressDenom} ({progressPct}%)
                  </span>
                </div>
                <div className="w-full bg-gray-100 rounded-full h-2">
                  <div
                    className="bg-primary-500 h-2 rounded-full transition-all"
                    style={{ width: `${Math.min(100, progressPct)}%` }}
                  />
                </div>
              </div>
            )}
          </div>
          <div className="flex items-center gap-2">
            {(campaign.status === 'draft' || campaign.status === 'paused' || campaign.status === 'completed') && (
              <button
                type="button"
                onClick={() => void handleStart()}
                className="p-3 rounded-full bg-green-600 text-white hover:bg-green-700"
                aria-label={campaign.status === 'completed' ? 'Play again' : 'Start campaign'}
                title={campaign.status === 'completed' ? 'Play again' : 'Start'}
              >
                <Play className="w-5 h-5 fill-current" />
              </button>
            )}
            {campaign.status === 'active' && (
              <button
                type="button"
                onClick={() => void handlePause()}
                className="p-3 rounded-full bg-yellow-100 text-yellow-800 hover:bg-yellow-200"
                aria-label="Pause campaign"
                title="Pause"
              >
                <Pause className="w-5 h-5 fill-current" />
              </button>
            )}
          </div>
        </div>
      </div>

      <div className="card">
        <CampaignActivityPanel activity={activity} loading={activityLoading} />
      </div>
    </div>
  );
}