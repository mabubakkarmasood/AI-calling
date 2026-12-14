import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { CalendarCheck, Loader2, Megaphone, MessageCircle, Phone, PhoneIncoming, PhoneOutgoing, Search } from 'lucide-react';
import toast from 'react-hot-toast';
import { appointmentApi, campaignApi } from '../services/api';
import type { Campaign, WorkspaceAppointment } from '../types';
import { cn, formatDate, getStatusColor } from '../lib/utils';

type SourceFilter = 'all' | 'campaign' | 'chat' | 'calling';

const FILTERS: { id: SourceFilter; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'campaign', label: 'Campaign' },
  { id: 'chat', label: 'Chat' },
  { id: 'calling', label: 'Calling' },
];

function sourceLabel(row: WorkspaceAppointment): string {
  if (row.source === 'campaign') return 'Campaign';
  if (row.source === 'chat') return 'Chat';
  return 'Calling';
}

function sourceClass(source: WorkspaceAppointment['source']): string {
  if (source === 'campaign') return 'bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-200';
  if (source === 'chat') return 'bg-purple-100 text-purple-800 dark:bg-purple-900/40 dark:text-purple-200';
  return 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-200';
}

export default function Appointments() {
  const [source, setSource] = useState<SourceFilter>('all');
  const [campaignId, setCampaignId] = useState('');
  const [chatChannel, setChatChannel] = useState<'' | 'embed' | 'whatsapp'>('');
  const [callDirection, setCallDirection] = useState<'' | 'inbound' | 'outbound'>('');
  const [search, setSearch] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [rows, setRows] = useState<WorkspaceAppointment[]>([]);
  const [counts, setCounts] = useState({ campaign: 0, chat: 0, calling: 0 });
  const [campaigns, setCampaigns] = useState<Campaign[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    campaignApi
      .list()
      .then(({ data }) => setCampaigns((data.campaigns || []) as Campaign[]))
      .catch(() => setCampaigns([]));
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const { data } = await appointmentApi.list({
        source,
        campaign_id: source === 'campaign' && campaignId ? campaignId : undefined,
        channel: source === 'chat' && chatChannel ? chatChannel : undefined,
        direction: source === 'calling' && callDirection ? callDirection : undefined,
        search: search || undefined,
      });
      setRows(data.appointments || []);
      setCounts(data.counts || { campaign: 0, chat: 0, calling: 0 });
    } catch {
      toast.error('Failed to load appointments');
      setRows([]);
    } finally {
      setLoading(false);
    }
  }, [source, campaignId, chatChannel, callDirection, search]);

  useEffect(() => {
    void load();
  }, [load]);

  const countFor = (id: SourceFilter) => {
    if (id === 'campaign') return counts.campaign;
    if (id === 'chat') return counts.chat;
    if (id === 'calling') return counts.calling;
    return counts.campaign + counts.chat + counts.calling;
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <CalendarCheck className="w-6 h-6 text-primary-600" /> Appointments
        </h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Campaign meetings, chat bookings from embed and WhatsApp, and inbound plus outbound calls.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-2">
        {FILTERS.map((f) => (
          <button
            key={f.id}
            type="button"
            onClick={() => setSource(f.id)}
            className={cn(
              'px-3 py-1.5 rounded-full text-sm font-medium border transition-colors',
              source === f.id
                ? 'bg-primary-600 text-white border-primary-600'
                : 'bg-white dark:bg-gray-900 text-gray-600 dark:text-gray-300 border-gray-200 dark:border-gray-700 hover:bg-gray-50',
            )}
          >
            {f.label}
            <span className="ml-1.5 tabular-nums opacity-80">{countFor(f.id)}</span>
          </button>
        ))}
      </div>

      <div className="flex flex-wrap items-end gap-3">
        {source === 'campaign' && (
          <label className="block min-w-[220px]">
            <span className="block text-xs font-medium text-gray-500 mb-1">Campaign</span>
            <select
              value={campaignId}
              onChange={(e) => setCampaignId(e.target.value)}
              className="w-full rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 px-3 py-2 text-sm"
            >
              <option value="">All campaigns</option>
              {campaigns.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
        )}
        {source === 'chat' && (
          <div className="flex items-center gap-2">
            {(
              [
                ['', 'Embed and WhatsApp'],
                ['embed', 'Embed'],
                ['whatsapp', 'WhatsApp'],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id || 'both'}
                type="button"
                onClick={() => setChatChannel(id)}
                className={cn(
                  'px-3 py-2 rounded-lg text-sm border',
                  chatChannel === id
                    ? 'bg-purple-600 text-white border-purple-600'
                    : 'bg-white dark:bg-gray-900 border-gray-200 dark:border-gray-700',
                )}
              >
                {label}
              </button>
            ))}
          </div>
        )}
        {source === 'calling' && (
          <div className="flex items-center gap-2">
            {(
              [
                ['', 'Inbound and outbound'],
                ['inbound', 'Inbound'],
                ['outbound', 'Outbound'],
              ] as const
            ).map(([id, label]) => (
              <button
                key={id || 'both'}
                type="button"
                onClick={() => setCallDirection(id)}
                className={cn(
                  'px-3 py-2 rounded-lg text-sm border',
                  callDirection === id
                    ? 'bg-emerald-600 text-white border-emerald-600'
                    : 'bg-white dark:bg-gray-900 border-gray-200 dark:border-gray-700',
                )}
              >
                {label}
              </button>
            ))}
          </div>
        )}
        <form
          className="flex items-center gap-2 flex-1 min-w-[220px]"
          onSubmit={(e) => {
            e.preventDefault();
            setSearch(searchInput.trim());
          }}
        >
          <div className="relative flex-1">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search name, phone, or email"
              className="w-full rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900 pl-9 pr-3 py-2 text-sm"
            />
          </div>
          <button type="submit" className="btn-secondary text-sm">
            Search
          </button>
        </form>
      </div>

      <div className="card p-0 overflow-hidden">
        {loading ? (
          <div className="flex items-center justify-center py-16 text-gray-500 gap-2">
            <Loader2 className="w-5 h-5 animate-spin" /> Loading appointments…
          </div>
        ) : rows.length === 0 ? (
          <div className="text-center py-16 px-6">
            <CalendarCheck className="w-10 h-10 text-gray-300 mx-auto mb-3" />
            <p className="text-gray-500">
              {source === 'campaign' && campaignId
                ? 'No appointments in this campaign yet.'
                : 'No appointments for this filter.'}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="bg-gray-50 dark:bg-gray-900/60 border-b border-gray-100 dark:border-gray-700 text-left text-xs text-gray-500 uppercase tracking-wide">
                <tr>
                  <th className="px-4 py-3 font-medium">When</th>
                  <th className="px-4 py-3 font-medium">Who</th>
                  <th className="px-4 py-3 font-medium">Phone</th>
                  <th className="px-4 py-3 font-medium">Source</th>
                  <th className="px-4 py-3 font-medium">Where</th>
                  <th className="px-4 py-3 font-medium">Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                {rows.map((row) => (
                  <tr key={row.id} className="hover:bg-gray-50/80 dark:hover:bg-gray-800/40">
                    <td className="px-4 py-3 whitespace-nowrap text-gray-700 dark:text-gray-200">
                      {formatDate(row.start_at)}
                    </td>
                    <td className="px-4 py-3">
                      <div className="font-medium text-gray-900 dark:text-white">{row.guest_name || 'Unknown'}</div>
                      {row.guest_email && <div className="text-xs text-gray-400">{row.guest_email}</div>}
                      {row.guest_company && <div className="text-xs text-gray-400">{row.guest_company}</div>}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap text-gray-600 dark:text-gray-300">
                      {row.guest_phone || '—'}
                    </td>
                    <td className="px-4 py-3">
                      <span className={cn('inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium', sourceClass(row.source))}>
                        {row.source === 'campaign' && <Megaphone className="w-3 h-3" />}
                        {row.source === 'chat' && <MessageCircle className="w-3 h-3" />}
                        {row.source === 'calling' && <Phone className="w-3 h-3" />}
                        {sourceLabel(row)}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-gray-600 dark:text-gray-300">
                      {row.source === 'campaign' && row.campaign_id ? (
                        <Link to={`/app/campaigns/${row.campaign_id}/view`} className="text-primary-600 hover:underline">
                          {row.campaign_name || 'Campaign'}
                        </Link>
                      ) : row.source === 'chat' && row.chat_project_id ? (
                        <Link
                          to={`/app/chat/projects/${row.chat_project_id}/appointments`}
                          className="text-primary-600 hover:underline"
                        >
                          {(row.channel || 'embed').toLowerCase() === 'whatsapp' ? 'WhatsApp' : 'Embed'}
                          {row.project_name ? ` · ${row.project_name}` : ''}
                        </Link>
                      ) : (
                        <span className="inline-flex items-center gap-1 capitalize">
                          {(row.direction || 'outbound') === 'inbound' ? (
                            <PhoneIncoming className="w-3.5 h-3.5" />
                          ) : (
                            <PhoneOutgoing className="w-3.5 h-3.5" />
                          )}
                          {row.direction || 'outbound'}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      <span className={cn('badge text-xs', getStatusColor(row.status))}>
                        {(row.status || '').replace(/_/g, ' ')}
                      </span>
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
