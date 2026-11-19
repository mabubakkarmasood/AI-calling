import { useCallback, useEffect, useState } from 'react';
import { Link, useOutletContext, useParams } from 'react-router-dom';
import { Calendar, ExternalLink, Loader2, Plus, RefreshCw, Search, X } from 'lucide-react';
import toast from 'react-hot-toast';
import { chatAppointmentApi } from '../../services/api';
import type { ChatProjectOutletContext } from './ChatProjectLayout';
import BusinessTimezoneClock from '../../components/chat/BusinessTimezoneClock';
import { isValidIanaTimezone, timezoneSelectOptions } from '../../utils/appointmentTimezones';

type Provider = 'google' | 'calendly' | 'timetree' | 'zoho';

interface Settings {
  enabled: boolean;
  provider: Provider | null;
  timezone: string;
  duration_minutes: number;
  provider_connected: boolean;
  provider_config_public: Record<string, unknown>;
  email_configured: boolean;
  integrations_connected?: Record<string, boolean>;
}

interface BookingRow {
  id: string;
  status: string;
  channel: string;
  guest_name?: string;
  guest_company?: string;
  guest_phone?: string;
  guest_email?: string;
  start_at?: string;
  end_at?: string;
  confirmed_at?: string;
  created_at?: string;
  external_provider?: string;
}

const INTEGRATIONS: {
  id: Provider;
  title: string;
  integrationNote: string;
}[] = [
  { id: 'google', title: 'Google Calendar', integrationNote: 'OAuth via Integrations (tenant Google account).' },
  { id: 'calendly', title: 'Calendly', integrationNote: 'Personal access token + event type URI.' },
  { id: 'timetree', title: 'TimeTree', integrationNote: 'API access token + calendar id.' },
  { id: 'zoho', title: 'Zoho Calendar', integrationNote: 'Zoho OAuth via Integrations + calendar id.' },
];

const STATUS_OPTIONS = [
  { value: '', label: 'All statuses' },
  { value: 'pending_confirmation', label: 'Pending confirmation' },
  { value: 'confirmed', label: 'Confirmed' },
  { value: 'cancelled', label: 'Cancelled' },
  { value: 'failed', label: 'Failed' },
  { value: 'collecting', label: 'Collecting' },
];

const CHANNEL_OPTIONS = [
  { value: '', label: 'All channels' },
  { value: 'embed', label: 'Embed' },
  { value: 'whatsapp', label: 'WhatsApp' },
  { value: 'manual', label: 'Manual' },
];

function fmtStatus(s: string) {
  return s.replace(/_/g, ' ');
}

function fmtWhen(iso?: string) {
  if (!iso) return '—';
  return new Date(iso).toLocaleString();
}

export default function ChatProjectAppointments() {
  const { projectId } = useParams<{ projectId: string }>();
  const outlet = useOutletContext<ChatProjectOutletContext | undefined>();
  const pid = projectId || outlet?.project?.id;

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [settings, setSettings] = useState<Settings | null>(null);
  const [bookings, setBookings] = useState<BookingRow[]>([]);
  const [bookingsTotal, setBookingsTotal] = useState(0);

  const [enabled, setEnabled] = useState(false);
  const [activeProvider, setActiveProvider] = useState<Provider>('google');
  const [timezone, setTimezone] = useState('UTC');
  const [duration, setDuration] = useState(30);
  const [calendarId, setCalendarId] = useState('primary');
  const [calendlyPat, setCalendlyPat] = useState('');
  const [calendlyUri, setCalendlyUri] = useState('');
  const [timetreeToken, setTimetreeToken] = useState('');
  const [timetreeCalId, setTimetreeCalId] = useState('');
  const [zohoCalId, setZohoCalId] = useState('');

  const [search, setSearch] = useState('');
  const [searchDebounced, setSearchDebounced] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const [channelFilter, setChannelFilter] = useState('');

  const [manualOpen, setManualOpen] = useState(false);
  const [manualSaving, setManualSaving] = useState(false);
  const [manualName, setManualName] = useState('');
  const [manualCompany, setManualCompany] = useState('');
  const [manualPhone, setManualPhone] = useState('');
  const [manualEmail, setManualEmail] = useState('');
  const [manualDate, setManualDate] = useState('');
  const [manualTime, setManualTime] = useState('');
  const [manualConfirmNow, setManualConfirmNow] = useState(true);
  const [manualSendEmail, setManualSendEmail] = useState(false);

  useEffect(() => {
    const t = window.setTimeout(() => setSearchDebounced(search.trim()), 350);
    return () => window.clearTimeout(t);
  }, [search]);

  const applySettingsToForm = (s: Settings) => {
    setEnabled(s.enabled);
    setActiveProvider((s.provider as Provider) || 'google');
    setTimezone(s.timezone || 'UTC');
    setDuration(s.duration_minutes || 30);
    const pub = s.provider_config_public || {};
    setCalendarId(String(pub.calendar_id || 'primary'));
    setCalendlyUri(String(pub.calendly_event_type_uri || ''));
    setTimetreeCalId(String(pub.timetree_calendar_id || ''));
    setZohoCalId(String(pub.zoho_calendar_id || ''));
  };

  const loadSettings = useCallback(async () => {
    if (!pid) return;
    const { data } = await chatAppointmentApi.getSettings(pid);
    const s = data as Settings;
    setSettings(s);
    applySettingsToForm(s);
  }, [pid]);

  const loadBookings = useCallback(async () => {
    if (!pid) return;
    const { data } = await chatAppointmentApi.listBookings(pid, {
      page_size: 100,
      status: statusFilter || undefined,
      search: searchDebounced || undefined,
      channel: channelFilter || undefined,
    });
    setBookings((data.appointments || []) as BookingRow[]);
    setBookingsTotal(data.total ?? 0);
  }, [pid, statusFilter, channelFilter, searchDebounced]);

  const loadAll = useCallback(async () => {
    if (!pid) return;
    setLoading(true);
    try {
      await Promise.all([loadSettings(), loadBookings()]);
    } catch {
      toast.error('Failed to load appointments');
    } finally {
      setLoading(false);
    }
  }, [pid, loadSettings, loadBookings]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  useEffect(() => {
    if (!pid || loading) return;
    loadBookings().catch(() => toast.error('Failed to load bookings'));
  }, [pid, loading, loadBookings]);

  const buildProviderConfig = (): Record<string, string> => {
    const c: Record<string, string> = {};
    c.calendar_id = calendarId.trim() || 'primary';
    if (calendlyUri.trim()) c.calendly_event_type_uri = calendlyUri.trim();
    if (calendlyPat.trim()) c.calendly_pat = calendlyPat.trim();
    if (timetreeCalId.trim()) c.timetree_calendar_id = timetreeCalId.trim();
    if (timetreeToken.trim()) c.timetree_access_token = timetreeToken.trim();
    if (zohoCalId.trim()) c.zoho_calendar_id = zohoCalId.trim();
    return c;
  };

  const saveSettings = async () => {
    if (!pid) return;
    if (!isValidIanaTimezone(timezone.trim() || 'UTC')) {
      toast.error('Choose a valid Default timezone before saving');
      return;
    }
    setSaving(true);
    try {
      const { data } = await chatAppointmentApi.updateSettings(pid, {
        enabled,
        provider: activeProvider,
        timezone: timezone.trim() || 'UTC',
        duration_minutes: duration,
        provider_config: buildProviderConfig(),
      });
      setSettings(data as Settings);
      toast.success('Appointment setup saved');
      setCalendlyPat('');
      setTimetreeToken('');
      await loadSettings();
    } catch {
      toast.error('Failed to save settings');
    } finally {
      setSaving(false);
    }
  };

  const cancelBooking = async (id: string) => {
    if (!pid) return;
    try {
      await chatAppointmentApi.cancelBooking(pid, id);
      toast.success('Booking cancelled');
      await loadBookings();
    } catch {
      toast.error('Cancel failed');
    }
  };

  const resetManualForm = () => {
    setManualName('');
    setManualCompany('');
    setManualPhone('');
    setManualEmail('');
    setManualDate('');
    setManualTime('');
    setManualConfirmNow(true);
    setManualSendEmail(false);
  };

  const submitManual = async () => {
    if (!pid) return;
    if (!manualName.trim() || !manualEmail.trim() || !manualPhone.trim() || !manualDate || !manualTime) {
      toast.error('Fill in name, email, phone, date, and time');
      return;
    }
    setManualSaving(true);
    try {
      await chatAppointmentApi.createManual(pid, {
        guest_name: manualName.trim(),
        guest_email: manualEmail.trim(),
        guest_phone: manualPhone.trim(),
        guest_company: manualCompany.trim() || undefined,
        date: manualDate,
        time: manualTime,
        confirm_immediately: manualConfirmNow,
        send_confirmation_email: manualSendEmail && !manualConfirmNow,
      });
      toast.success(manualConfirmNow ? 'Appointment created on calendar' : 'Appointment created');
      setManualOpen(false);
      resetManualForm();
      await loadBookings();
    } catch (err: unknown) {
      const detail =
        err && typeof err === 'object' && 'response' in err
          ? (err as { response?: { data?: { detail?: string } } }).response?.data?.detail
          : null;
      toast.error(typeof detail === 'string' ? detail : 'Could not create appointment');
    } finally {
      setManualSaving(false);
    }
  };

  const connected = (key: Provider) => Boolean(settings?.integrations_connected?.[key]);

  if (loading || !settings) {
    return (
      <div className="flex flex-col items-center justify-center h-48 gap-3">
        <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
      </div>
    );
  }

  return (
    <div className="w-full space-y-6">
      {/* Setup */}
      <section className="rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/40 overflow-hidden">
        <div className="px-5 py-4 border-b border-gray-200 dark:border-gray-700 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-3 min-w-0">
            <div className="flex items-center gap-2">
              <Calendar className="w-5 h-5 text-primary-500" />
              <h2 className="text-base font-semibold text-gray-900 dark:text-white">Appointment setup</h2>
            </div>
            <BusinessTimezoneClock timezone={timezone} className="max-w-md" />
          </div>
          {!settings.email_configured && (
            <p className="text-xs text-amber-700 dark:text-amber-300">
              Bulk email required for confirmations.{' '}
              <Link to="/app/bulk-email" className="underline font-medium inline-flex items-center gap-0.5">
                Bulk Email <ExternalLink className="w-3 h-3" />
              </Link>
            </p>
          )}
        </div>

        <div className="p-5 space-y-5">
          <label className="flex items-center gap-2 text-sm font-medium">
            <input type="checkbox" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
            Turn on appointment booking for this project
          </label>

          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <div>
              <label className="block text-xs font-medium text-gray-500 mb-1">Default timezone</label>
              <select
                className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                value={timezone}
                onChange={(e) => setTimezone(e.target.value)}
              >
                {timezoneSelectOptions(timezone).map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
              {!isValidIanaTimezone(timezone) && (
                <p className="mt-1 text-xs text-amber-600 dark:text-amber-400">
                  Invalid timezone. Save after choosing a valid region.
                </p>
              )}
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-500 mb-1">Meeting duration (min)</label>
              <input
                type="number"
                min={15}
                max={240}
                className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                value={duration}
                onChange={(e) => setDuration(Number(e.target.value) || 30)}
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-gray-500 mb-1">Active calendar for new bookings</label>
              <select
                className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                value={activeProvider}
                onChange={(e) => setActiveProvider(e.target.value as Provider)}
              >
                {INTEGRATIONS.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.title}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-col justify-end">
              <button
                type="button"
                onClick={() => setManualOpen(true)}
                className="inline-flex items-center justify-center gap-2 w-full px-4 py-2.5 rounded-lg border-2 border-dashed border-primary-400 dark:border-primary-600 text-primary-700 dark:text-primary-300 text-sm font-medium hover:bg-primary-50 dark:hover:bg-primary-900/20 transition-colors"
              >
                <Plus className="w-4 h-4" />
                Create appointment manually
              </button>
            </div>
          </div>

          <p className="text-xs text-gray-500">Configure API / credentials for all integrations below. Only the active calendar receives new bookings.</p>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {INTEGRATIONS.map((integ) => (
              <div
                key={integ.id}
                className={`rounded-lg border p-4 space-y-3 ${
                  activeProvider === integ.id
                    ? 'border-primary-400 dark:border-primary-600 ring-1 ring-primary-200 dark:ring-primary-800'
                    : 'border-gray-200 dark:border-gray-700'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-gray-900 dark:text-white">{integ.title}</h3>
                  <span
                    className={`text-[10px] uppercase tracking-wide px-2 py-0.5 rounded-full ${
                      connected(integ.id)
                        ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
                        : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400'
                    }`}
                  >
                    {connected(integ.id) ? 'Ready' : 'Not configured'}
                  </span>
                </div>
                <p className="text-xs text-gray-500">{integ.integrationNote}</p>

                {integ.id === 'google' && (
                  <div>
                    <label className="block text-xs font-medium mb-1">Calendar id</label>
                    <input
                      className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                      value={calendarId}
                      onChange={(e) => setCalendarId(e.target.value)}
                      placeholder="primary"
                    />
                    <Link
                      to="/app/integrations"
                      className="text-xs text-primary-600 mt-2 inline-flex items-center gap-1"
                    >
                      Integrations <ExternalLink className="w-3 h-3" />
                    </Link>
                  </div>
                )}

                {integ.id === 'calendly' && (
                  <>
                    <div>
                      <label className="block text-xs font-medium mb-1">Event type URI</label>
                      <input
                        className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                        value={calendlyUri}
                        onChange={(e) => setCalendlyUri(e.target.value)}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium mb-1">Personal access token</label>
                      <input
                        type="password"
                        className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                        value={calendlyPat}
                        onChange={(e) => setCalendlyPat(e.target.value)}
                        placeholder={
                          settings.provider_config_public?.calendly_pat_set ? 'Saved (type to replace)' : ''
                        }
                      />
                    </div>
                  </>
                )}

                {integ.id === 'timetree' && (
                  <>
                    <div>
                      <label className="block text-xs font-medium mb-1">Calendar id</label>
                      <input
                        className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                        value={timetreeCalId}
                        onChange={(e) => setTimetreeCalId(e.target.value)}
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium mb-1">Access token</label>
                      <input
                        type="password"
                        className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                        value={timetreeToken}
                        onChange={(e) => setTimetreeToken(e.target.value)}
                        placeholder={
                          settings.provider_config_public?.timetree_token_set ? 'Saved (type to replace)' : ''
                        }
                      />
                    </div>
                  </>
                )}

                {integ.id === 'zoho' && (
                  <>
                    <div>
                      <label className="block text-xs font-medium mb-1">Calendar id</label>
                      <input
                        className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                        value={zohoCalId}
                        onChange={(e) => setZohoCalId(e.target.value)}
                      />
                    </div>
                    <Link to="/app/integrations" className="text-xs text-primary-600 inline-flex items-center gap-1">
                      Integrations <ExternalLink className="w-3 h-3" />
                    </Link>
                  </>
                )}

                <label className="flex items-center gap-2 text-xs text-gray-600 dark:text-gray-400 cursor-pointer">
                  <input
                    type="radio"
                    name="activeProvider"
                    checked={activeProvider === integ.id}
                    onChange={() => setActiveProvider(integ.id)}
                  />
                  Use for new bookings
                </label>
              </div>
            ))}
          </div>

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              onClick={saveSettings}
              disabled={saving}
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg bg-primary-600 text-white text-sm font-medium hover:bg-primary-700 disabled:opacity-50"
            >
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
              Save setup
            </button>
            <span className="text-sm text-gray-500">
              Active provider: {settings.provider_connected ? 'connected' : 'needs configuration'}
            </span>
          </div>
        </div>
      </section>

      {manualOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40" role="dialog" aria-modal>
          <div className="w-full max-w-lg rounded-xl bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 shadow-xl max-h-[90vh] overflow-y-auto">
            <div className="flex items-center justify-between px-5 py-4 border-b border-gray-200 dark:border-gray-700">
              <h3 className="text-base font-semibold text-gray-900 dark:text-white">Create appointment manually</h3>
              <button
                type="button"
                onClick={() => {
                  setManualOpen(false);
                }}
                className="p-1 rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-800"
                aria-label="Close"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="p-5 space-y-4">
              <p className="text-xs text-gray-500">
                Uses the active calendar ({INTEGRATIONS.find((i) => i.id === activeProvider)?.title}). Saved settings
                apply; save setup first if you changed provider or duration.
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium mb-1">Guest name</label>
                  <input
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                    value={manualName}
                    onChange={(e) => setManualName(e.target.value)}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1">Company (optional)</label>
                  <input
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                    value={manualCompany}
                    onChange={(e) => setManualCompany(e.target.value)}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1">Phone</label>
                  <input
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                    value={manualPhone}
                    onChange={(e) => setManualPhone(e.target.value)}
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="block text-xs font-medium mb-1">Email</label>
                  <input
                    type="email"
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                    value={manualEmail}
                    onChange={(e) => setManualEmail(e.target.value)}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1">Date</label>
                  <input
                    type="date"
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                    value={manualDate}
                    onChange={(e) => setManualDate(e.target.value)}
                  />
                </div>
                <div>
                  <label className="block text-xs font-medium mb-1">Time (24h)</label>
                  <input
                    type="time"
                    className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-transparent px-3 py-2 text-sm"
                    value={manualTime}
                    onChange={(e) => setManualTime(e.target.value)}
                  />
                </div>
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={manualConfirmNow}
                  onChange={(e) => {
                    setManualConfirmNow(e.target.checked);
                    if (e.target.checked) setManualSendEmail(false);
                  }}
                />
                Add to calendar immediately (recommended)
              </label>
              {!manualConfirmNow && (
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={manualSendEmail}
                    onChange={(e) => setManualSendEmail(e.target.checked)}
                    disabled={!settings.email_configured}
                  />
                  Send guest confirmation email
                </label>
              )}
            </div>
            <div className="px-5 py-4 border-t border-gray-200 dark:border-gray-700 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setManualOpen(false)}
                className="px-4 py-2 text-sm rounded-lg border border-gray-300 dark:border-gray-600"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={submitManual}
                disabled={manualSaving}
                className="inline-flex items-center gap-2 px-4 py-2 text-sm rounded-lg bg-primary-600 text-white hover:bg-primary-700 disabled:opacity-50"
              >
                {manualSaving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
                Create appointment
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Search / filter bar */}
      <div className="grid grid-cols-1 sm:grid-cols-12 gap-3">
        <div className="sm:col-span-5 relative">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
          <input
            type="search"
            placeholder="Search name, email, phone, company…"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-900/40 pl-9 pr-3 py-2 text-sm"
          />
        </div>
        <div className="sm:col-span-3">
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-900/40 px-3 py-2 text-sm"
          >
            {STATUS_OPTIONS.map((o) => (
              <option key={o.value || 'all'} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div className="sm:col-span-2">
          <select
            value={channelFilter}
            onChange={(e) => setChannelFilter(e.target.value)}
            className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-900/40 px-3 py-2 text-sm"
          >
            {CHANNEL_OPTIONS.map((o) => (
              <option key={o.value || 'all'} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
        <div className="sm:col-span-2 flex justify-end">
          <button
            type="button"
            onClick={() => loadBookings()}
            className="inline-flex items-center justify-center gap-2 w-full sm:w-auto px-4 py-2 rounded-lg border border-gray-300 dark:border-gray-600 text-sm hover:bg-gray-50 dark:hover:bg-gray-800"
          >
            <RefreshCw className="w-4 h-4" /> Refresh
          </button>
        </div>
      </div>

      {/* All appointment data */}
      <section className="rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/40 overflow-hidden">
        <div className="px-5 py-3 border-b border-gray-200 dark:border-gray-700 flex justify-between items-center">
          <h3 className="text-sm font-semibold text-gray-900 dark:text-white">All appointment data</h3>
          <span className="text-xs text-gray-500">{bookingsTotal} record{bookingsTotal === 1 ? '' : 's'}</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-left">
            <thead className="bg-gray-50 dark:bg-gray-800/80 text-xs uppercase text-gray-500">
              <tr>
                <th className="px-4 py-3 font-medium">Guest</th>
                <th className="px-4 py-3 font-medium">Contact</th>
                <th className="px-4 py-3 font-medium">When</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Channel</th>
                <th className="px-4 py-3 font-medium">Calendar</th>
                <th className="px-4 py-3 font-medium text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-200 dark:divide-gray-700">
              {bookings.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-gray-500">
                    No appointments match your filters.
                  </td>
                </tr>
              ) : (
                bookings.map((b) => (
                  <tr key={b.id} className="hover:bg-gray-50/80 dark:hover:bg-gray-800/40">
                    <td className="px-4 py-3">
                      <div className="font-medium text-gray-900 dark:text-white">{b.guest_name || '—'}</div>
                      {b.guest_company && <div className="text-xs text-gray-500">{b.guest_company}</div>}
                    </td>
                    <td className="px-4 py-3 text-xs text-gray-600 dark:text-gray-400">
                      <div>{b.guest_email || '—'}</div>
                      {b.guest_phone && <div>{b.guest_phone}</div>}
                    </td>
                    <td className="px-4 py-3 text-xs whitespace-nowrap">{fmtWhen(b.start_at)}</td>
                    <td className="px-4 py-3">
                      <span className="inline-flex px-2 py-0.5 rounded-full text-xs bg-gray-100 dark:bg-gray-800 capitalize">
                        {fmtStatus(b.status)}
                      </span>
                    </td>
                    <td className="px-4 py-3 capitalize">{b.channel || '—'}</td>
                    <td className="px-4 py-3 text-xs text-gray-500">{b.external_provider || '—'}</td>
                    <td className="px-4 py-3 text-right">
                      {b.status !== 'cancelled' && b.status !== 'confirmed' && (
                        <button
                          type="button"
                          onClick={() => cancelBooking(b.id)}
                          className="text-red-600 hover:underline text-xs"
                        >
                          Cancel
                        </button>
                      )}
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
