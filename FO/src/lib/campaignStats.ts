import type { Campaign, CampaignActivity } from '../types';

export function statsFromActivity(data: CampaignActivity): {
  leads_assigned: number;
  leads_callable: number;
  leads_skipped_dial: number;
  lead_status_breakdown?: Record<string, number>;
} {
  const fromBreakdown = data.lead_status_breakdown
    ? Object.values(data.lead_status_breakdown).reduce((sum, n) => sum + (n || 0), 0)
    : 0;
  const leadCount = data.leads?.length ?? 0;
  const assigned = Math.max(data.leads_assigned ?? 0, leadCount, fromBreakdown);
  const callable = Math.max(data.leads_callable ?? 0, data.total_leads ?? 0);
  const skipped = Math.max(data.leads_skipped_dial ?? 0, assigned > 0 ? assigned - callable : 0);
  return {
    leads_assigned: assigned,
    leads_callable: callable,
    leads_skipped_dial: skipped,
    lead_status_breakdown: data.lead_status_breakdown,
  };
}

/** Assigned vs callable counts; list API may omit fields until activity/stats load. */
export function deriveCampaignStats(campaign: Campaign, activity?: CampaignActivity | null) {
  const breakdown =
    campaign.lead_status_breakdown ?? activity?.lead_status_breakdown;
  const fromBreakdown = breakdown
    ? Object.values(breakdown).reduce((sum, n) => sum + (n || 0), 0)
    : 0;

  const assigned = Math.max(
    campaign.leads_assigned ?? 0,
    activity?.leads_assigned ?? 0,
    activity?.leads?.length ?? 0,
    fromBreakdown,
  );

  const callable = Math.max(
    campaign.leads_callable ?? 0,
    activity?.leads_callable ?? 0,
    campaign.total_leads ?? 0,
  );

  const skipped = Math.max(
    campaign.leads_skipped_dial ?? 0,
    activity?.leads_skipped_dial ?? 0,
    assigned > 0 ? assigned - callable : 0,
  );

  const waiting = breakdown
    ? (breakdown.queued || 0) + (breakdown.new || 0)
    : 0;
  const dialed = breakdown
    ? Math.max(0, assigned - waiting)
    : Math.min(campaign.completed_calls ?? 0, assigned);

  return { assigned, callable, skipped, breakdown, dialed };
}