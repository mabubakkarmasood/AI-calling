import { useMemo, useState } from 'react';
import { Loader2, Radio, Search } from 'lucide-react';
import { cn, formatDate, getStatusColor } from '../../lib/utils';
import type { CampaignActivity } from '../../types';
import { deriveCampaignStats } from '../../lib/campaignStats';

export function formatStatusLabel(status: string) {
  return status.replace(/_/g, ' ');
}

const LEAD_STATUS_BAR_COLORS: Record<string, string> = {
  queued: 'bg-blue-500',
  new: 'bg-sky-400',
  no_answer: 'bg-amber-400',
  contacted: 'bg-violet-500',
  interested: 'bg-emerald-500',
  meeting_scheduled: 'bg-teal-500',
  not_interested: 'bg-gray-400',
  calling: 'bg-orange-500',
  failed: 'bg-red-400',
};

const COMMON_LEAD_STATUSES = [
  'new',
  'queued',
  'calling',
  'contacted',
  'interested',
  'meeting_scheduled',
  'not_interested',
  'no_answer',
  'failed',
] as const;

export function CampaignLeadSummary({
  assigned,
  callable,
  skipped,
  breakdown,
  className,
}: {
  assigned: number;
  callable: number;
  skipped: number;
  breakdown?: Record<string, number>;
  className?: string;
}) {
  if (assigned <= 0) return null;
  const entries = Object.entries(breakdown || {}).sort((a, b) => b[1] - a[1]);

  return (
    <div
      className={cn(
        'rounded-lg border border-gray-100 dark:border-gray-700 bg-gray-50/80 dark:bg-gray-900/30 p-3 space-y-2',
        className,
      )}
    >
      <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Lead summary</p>
      <div className="flex flex-wrap gap-x-5 gap-y-1 text-sm">
        <div>
          <span className="text-gray-500">Assigned</span>{' '}
          <span className="font-semibold text-gray-900 dark:text-white">{assigned}</span>
        </div>
        <div>
          <span className="text-gray-500">Eligible to call</span>{' '}
          <span className="font-semibold text-emerald-600 dark:text-emerald-400">{callable}</span>
        </div>
        {skipped > 0 && (
          <div>
            <span className="text-gray-500">Not dialed</span>{' '}
            <span className="font-medium text-gray-600 dark:text-gray-300">{skipped}</span>
          </div>
        )}
      </div>
      {entries.length > 0 && (
        <>
          <div className="flex h-3 w-full overflow-hidden rounded-full bg-gray-200 dark:bg-gray-700">
            {entries.map(([status, count]) => (
              <div
                key={status}
                title={`${formatStatusLabel(status)}: ${count}`}
                className={cn('h-full min-w-[4px]', LEAD_STATUS_BAR_COLORS[status] || 'bg-gray-400')}
                style={{ width: `${Math.max(2, (count / assigned) * 100)}%` }}
              />
            ))}
          </div>
          <div className="flex flex-wrap gap-x-3 gap-y-1 text-xs text-gray-500 dark:text-gray-400">
            {entries.map(([status, count]) => (
              <span key={status} className="inline-flex items-center gap-1">
                <span
                  className={cn('h-2 w-2 rounded-full shrink-0', LEAD_STATUS_BAR_COLORS[status] || 'bg-gray-400')}
                />
                {formatStatusLabel(status)} ({count})
              </span>
            ))}
          </div>
        </>
      )}
    </div>
  );
}

export function CampaignActivityPanel({
  activity,
  loading,
}: {
  activity: CampaignActivity | null;
  loading: boolean;
}) {
  const [statusFilter, setStatusFilter] = useState('');
  const [leadSearch, setLeadSearch] = useState('');

  const statusOptions = useMemo(() => {
    if (!activity) return [];
    const fromLeads = new Set(activity.leads.map((r) => (r.lead_status || 'new').toLowerCase()));
    COMMON_LEAD_STATUSES.forEach((s) => fromLeads.add(s));
    if (activity.lead_status_breakdown) {
      Object.keys(activity.lead_status_breakdown).forEach((s) => fromLeads.add(s.toLowerCase()));
    }
    return Array.from(fromLeads).sort();
  }, [activity]);

  const filteredLeads = useMemo(() => {
    if (!activity) return [];
    const q = leadSearch.trim().toLowerCase();
    return activity.leads.filter((row) => {
      if (statusFilter && (row.lead_status || 'new').toLowerCase() !== statusFilter) {
        return false;
      }
      if (!q) return true;
      return (
        row.name.toLowerCase().includes(q) ||
        row.phone.toLowerCase().includes(q) ||
        (row.lead_status || '').toLowerCase().includes(q) ||
        (row.skip_reason || '').toLowerCase().includes(q)
      );
    });
  }, [activity, statusFilter, leadSearch]);

  if (loading && !activity) {
    return (
      <div className="flex items-center gap-2 text-sm text-gray-500 py-8 justify-center">
        <Loader2 className="w-4 h-4 animate-spin" />
        Loading campaign activity…
      </div>
    );
  }
  if (!activity) return null;

  const { assigned, callable, skipped, breakdown } = deriveCampaignStats(
    { id: activity.campaign_id, total_leads: activity.total_leads } as import('../../types').Campaign,
    activity,
  );
  const liveCount = activity.active_calls.length;

  return (
    <div className="space-y-4">
      <CampaignLeadSummary
        assigned={assigned}
        callable={callable}
        skipped={skipped}
        breakdown={breakdown ?? activity.lead_status_breakdown}
      />
      {liveCount > 0 && (
        <div>
          <h4 className="text-xs font-semibold uppercase tracking-wide text-gray-500 mb-2 flex items-center gap-1.5">
            <span className="relative flex h-2 w-2">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75" />
              <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500" />
            </span>
            Live calls ({liveCount})
          </h4>
          <ul className="space-y-2">
            {activity.active_calls.map((c) => (
              <li
                key={c.call_id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-emerald-50 dark:bg-emerald-900/20 px-3 py-2 text-sm"
              >
                <div className="font-medium text-gray-900 dark:text-white">
                  {c.lead_name || 'Unknown'}
                  <span className="ml-2 text-gray-500 font-normal">{c.lead_phone}</span>
                </div>
                <span className={cn('badge text-xs', getStatusColor(c.status))}>{formatStatusLabel(c.status)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div>
        <div className="flex flex-wrap items-center justify-between gap-3 mb-2">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-gray-500">
            All assigned leads ({assigned}) &mdash; {callable} eligible to dial
            {filteredLeads.length !== activity.leads.length && (
              <span className="ml-1 font-normal normal-case text-gray-400">
                (showing {filteredLeads.length})
              </span>
            )}
          </h4>
          <div className="flex flex-wrap items-center gap-2 ml-auto">
            <div className="relative min-w-[140px]">
              <Search className="w-3.5 h-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-gray-400 pointer-events-none" />
              <input
                type="search"
                value={leadSearch}
                onChange={(e) => setLeadSearch(e.target.value)}
                placeholder="Search name or phone…"
                className="input-field !py-1.5 !text-sm pl-8 w-full min-w-[160px] max-w-[220px]"
                aria-label="Search leads"
              />
            </div>
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="input-field !py-1.5 !text-sm w-auto min-w-[150px]"
              aria-label="Filter by lead status"
            >
              <option value="">All statuses</option>
              {statusOptions.map((s) => (
                <option key={s} value={s}>
                  {formatStatusLabel(s)}
                </option>
              ))}
            </select>
          </div>
        </div>
        {activity.leads.length === 0 ? (
          <p className="text-sm text-gray-500">No leads assigned yet. Add leads or attach a list before starting.</p>
        ) : filteredLeads.length === 0 ? (
          <p className="text-sm text-gray-500">No leads match your search or status filter.</p>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-gray-100 dark:border-gray-700">
            <table className="min-w-full text-sm">
              <thead className="bg-gray-50 dark:bg-gray-900/50 text-left text-xs text-gray-500 uppercase">
                <tr>
                  <th className="px-3 py-2 font-medium">Lead</th>
                  <th className="px-3 py-2 font-medium">Phone</th>
                  <th className="px-3 py-2 font-medium">Campaign status</th>
                  <th className="px-3 py-2 font-medium">Attempts</th>
                  <th className="px-3 py-2 font-medium">Last call</th>
                  <th className="px-3 py-2 font-medium">Call status</th>
                  <th className="px-3 py-2 font-medium">Why not dialed</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                {filteredLeads.map((row) => (
                  <tr
                    key={row.lead_id}
                    className={cn(row.is_live && 'bg-emerald-50/50 dark:bg-emerald-900/10')}
                  >
                    <td className="px-3 py-2 font-medium text-gray-900 dark:text-white">
                      <span className="inline-flex items-center gap-1.5">
                        {row.is_live && <Radio className="w-3.5 h-3.5 text-emerald-600" aria-hidden />}
                        {row.name}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-gray-600 dark:text-gray-300">{row.phone}</td>
                    <td className="px-3 py-2">
                      <span className={cn('badge text-xs', getStatusColor(row.lead_status))}>
                        {formatStatusLabel(row.lead_status)}
                      </span>
                    </td>
                    <td className="px-3 py-2 text-gray-600">{row.call_attempts}</td>
                    <td className="px-3 py-2 text-gray-500 text-xs whitespace-nowrap">
                      {row.last_called_at ? formatDate(row.last_called_at) : '—'}
                    </td>
                    <td className="px-3 py-2">
                      {row.latest_call_status ? (
                        <span className={cn('badge text-xs', getStatusColor(row.latest_call_status))}>
                          {formatStatusLabel(row.latest_call_status)}
                        </span>
                      ) : (
                        <span className="text-gray-400 text-xs">Not called</span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-xs text-amber-700 dark:text-amber-300 max-w-[220px]">
                      {row.is_live ? (
                        <span className="text-emerald-600">On a live call</span>
                      ) : row.skip_reason ? (
                        row.skip_reason
                      ) : (
                        <span className="text-gray-400">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}