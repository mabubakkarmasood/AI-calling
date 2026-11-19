import { useEffect, useState } from 'react';
import {
  Phone,
  PhoneIncoming,
  PhoneOutgoing,
  Clock,
  MessageSquare,
  CalendarCheck,
  ChevronDown,
  ChevronUp,
  ExternalLink,
  Brain,
  AlertTriangle,
  TrendingUp,
  Target,
  Users,
  Zap,
  FileText,
  Shield,
  DollarSign,
  Timer,
  ArrowRight,
  Sparkles,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { callApi } from '../services/api';
import { cn, formatDate, formatDuration, getStatusColor, getInterestIcon } from '../lib/utils';
import type { Call, AINotes } from '../types';

const SENTIMENT_CONFIG: Record<string, { color: string; label: string }> = {
  positive: { color: 'bg-green-100 text-green-800 dark:bg-green-900/60 dark:text-green-200', label: 'Positive' },
  neutral: { color: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300', label: 'Neutral' },
  negative: { color: 'bg-red-100 text-red-800 dark:bg-red-900/60 dark:text-red-200', label: 'Negative' },
  mixed: { color: 'bg-yellow-100 text-yellow-800 dark:bg-yellow-900/60 dark:text-yellow-200', label: 'Mixed' },
};

function NotesList({ items, icon: Icon, title, color }: { items?: string[]; icon: typeof Brain; title: string; color: string }) {
  if (!items || items.length === 0) return null;
  return (
    <div>
      <h5 className={`text-xs font-semibold uppercase tracking-wider mb-2 flex items-center gap-1.5 ${color}`}>
        <Icon className="w-3.5 h-3.5" /> {title}
      </h5>
      <ul className="space-y-1">
        {items.map((item, i) => (
          <li key={i} className="text-sm text-gray-700 dark:text-gray-300 flex items-start gap-2">
            <span className="mt-1.5 w-1.5 h-1.5 rounded-full bg-gray-400 dark:bg-gray-500 flex-shrink-0" />
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}

function AINotesPanel({ notes }: { notes: AINotes }) {
  const sentiment = notes.sentiment ? SENTIMENT_CONFIG[notes.sentiment] || SENTIMENT_CONFIG.neutral : null;

  return (
    <div className="bg-gradient-to-br from-indigo-50/80 to-purple-50/60 dark:from-indigo-950/30 dark:to-purple-950/20 rounded-xl border border-indigo-200/60 dark:border-indigo-800/40 p-4">
      <div className="flex items-center justify-between mb-4">
        <h4 className="text-sm font-bold text-indigo-900 dark:text-indigo-200 flex items-center gap-2">
          <Sparkles className="w-4 h-4 text-indigo-500" /> AI Call Notes
        </h4>
        {sentiment && (
          <span className={cn('text-xs font-medium px-2.5 py-0.5 rounded-full', sentiment.color)}>
            Sentiment: {sentiment.label}
          </span>
        )}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <NotesList items={notes.key_discussion_points} icon={MessageSquare} title="Key Discussion Points" color="text-blue-700 dark:text-blue-300" />
        <NotesList items={notes.lead_pain_points} icon={AlertTriangle} title="Pain Points" color="text-red-700 dark:text-red-300" />
        <NotesList items={notes.buying_signals} icon={TrendingUp} title="Buying Signals" color="text-green-700 dark:text-green-300" />
        <NotesList items={notes.objections_raised} icon={Shield} title="Objections Raised" color="text-orange-700 dark:text-orange-300" />
        <NotesList items={notes.competitor_mentions} icon={Target} title="Competitor Mentions" color="text-purple-700 dark:text-purple-300" />
        <NotesList items={notes.action_items} icon={Zap} title="Action Items" color="text-amber-700 dark:text-amber-300" />
        <NotesList items={notes.decision_makers} icon={Users} title="Decision Makers" color="text-cyan-700 dark:text-cyan-300" />
        <NotesList items={notes.sentiment_shifts} icon={TrendingUp} title="Sentiment Shifts" color="text-pink-700 dark:text-pink-300" />
        <NotesList items={notes.recommended_next_steps} icon={ArrowRight} title="Recommended Next Steps" color="text-teal-700 dark:text-teal-300" />
      </div>

      {/* Single-value fields */}
      <div className="mt-4 grid grid-cols-1 md:grid-cols-3 gap-3">
        {notes.budget_indicators && (
          <div className="bg-white/60 dark:bg-gray-800/50 rounded-lg p-3 border border-gray-200/50 dark:border-gray-700/50">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400 flex items-center gap-1 mb-1">
              <DollarSign className="w-3 h-3" /> Budget Indicators
            </p>
            <p className="text-sm text-gray-800 dark:text-gray-200">{notes.budget_indicators}</p>
          </div>
        )}
        {notes.decision_timeline && (
          <div className="bg-white/60 dark:bg-gray-800/50 rounded-lg p-3 border border-gray-200/50 dark:border-gray-700/50">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400 flex items-center gap-1 mb-1">
              <Timer className="w-3 h-3" /> Decision Timeline
            </p>
            <p className="text-sm text-gray-800 dark:text-gray-200">{notes.decision_timeline}</p>
          </div>
        )}
        {notes.meeting_prep_notes && (
          <div className="bg-blue-50/80 dark:bg-blue-950/30 rounded-lg p-3 border border-blue-200/50 dark:border-blue-800/40 md:col-span-3">
            <p className="text-[10px] font-semibold uppercase tracking-wider text-blue-600 dark:text-blue-400 flex items-center gap-1 mb-1">
              <FileText className="w-3 h-3" /> Meeting Prep Notes
            </p>
            <p className="text-sm text-blue-900 dark:text-blue-200">{notes.meeting_prep_notes}</p>
          </div>
        )}
      </div>
    </div>
  );
}

export default function CallHistory() {
  const [calls, setCalls] = useState<Call[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [statusFilter, setStatusFilter] = useState('');
  const [directionFilter, setDirectionFilter] = useState('');
  const [loading, setLoading] = useState(true);
  const [expandedCall, setExpandedCall] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<Record<string, string>>({});

  useEffect(() => {
    loadCalls();
  }, [page, statusFilter, directionFilter]);

  const loadCalls = async () => {
    try {
      const { data } = await callApi.list({
        page,
        page_size: 30,
        status: statusFilter || undefined,
        direction: directionFilter || undefined,
      });
      setCalls(data.calls);
      setTotal(data.total);
    } catch (err) {
      toast.error('Failed to load calls');
    } finally {
      setLoading(false);
    }
  };

  const getTab = (callId: string) => activeTab[callId] || 'notes';
  const setTab = (callId: string, tab: string) => setActiveTab((prev) => ({ ...prev, [callId]: tab }));

  const statuses = ['', 'completed', 'in_progress', 'ringing', 'failed', 'no_answer'];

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
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Call History</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">{total} total calls</p>
        </div>
        <div className="flex items-center gap-3">
          <select
            value={directionFilter}
            onChange={(e) => { setDirectionFilter(e.target.value); setPage(1); }}
            className="input-field w-auto"
          >
            <option value="">All Directions</option>
            <option value="outbound">Outbound</option>
            <option value="inbound">Inbound</option>
          </select>
          <select
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            className="input-field w-auto"
          >
            <option value="">All Statuses</option>
            {statuses.filter(Boolean).map((s) => (
              <option key={s} value={s}>{s.replace(/_/g, ' ')}</option>
            ))}
          </select>
        </div>
      </div>

      {calls.length === 0 ? (
        <div className="card text-center py-12">
          <Phone className="w-12 h-12 text-gray-300 dark:text-gray-600 mx-auto mb-4" />
          <p className="text-gray-500 dark:text-gray-400">No calls yet. Start a campaign or call a lead manually.</p>
        </div>
      ) : (
        <div className="space-y-3">
          {calls.map((call) => (
            <div key={call.id} className="card">
              <div
                className="flex items-center justify-between cursor-pointer"
                onClick={() => setExpandedCall(expandedCall === call.id ? null : call.id)}
              >
                <div className="flex items-center gap-4">
                  <div className={cn(
                    'flex items-center justify-center w-10 h-10 rounded-full',
                    (call as any).direction === 'inbound'
                      ? 'bg-blue-100 dark:bg-blue-900/60'
                      : call.status === 'completed' ? 'bg-green-100 dark:bg-green-900/60' : 'bg-gray-100 dark:bg-gray-700'
                  )}>
                    {(call as any).direction === 'inbound' ? (
                      <PhoneIncoming className="w-5 h-5 text-blue-600" />
                    ) : (
                      <PhoneOutgoing className={cn(
                        'w-5 h-5',
                        call.status === 'completed' ? 'text-green-600' : 'text-gray-400'
                      )} />
                    )}
                  </div>
                  <div>
                    <div className="flex items-center gap-2 flex-wrap">
                      {(call as any).direction === 'inbound' ? (
                        <span className="badge bg-blue-100 text-blue-700 dark:bg-blue-900/50 dark:text-blue-300">
                          <PhoneIncoming className="w-3 h-3 mr-1" /> Inbound
                        </span>
                      ) : (
                        <span className="badge bg-purple-100 text-purple-700 dark:bg-purple-900/50 dark:text-purple-300">
                          <PhoneOutgoing className="w-3 h-3 mr-1" /> Outbound
                        </span>
                      )}
                      <span className={cn('badge', getStatusColor(call.status))}>
                        {call.status.replace(/_/g, ' ')}
                      </span>
                      {call.interest_level && (
                        <span className={cn('badge', getStatusColor(call.interest_level))}>
                          {getInterestIcon(call.interest_level)} {call.interest_level}
                        </span>
                      )}
                      {call.meeting_time && (
                        <span className="badge bg-emerald-100 text-emerald-800 dark:bg-emerald-900/60 dark:text-emerald-200">
                          <CalendarCheck className="w-3 h-3 mr-1" /> Meeting Booked
                        </span>
                      )}
                      {(call as { transfer_status?: string }).transfer_status === 'completed' && (
                        <span className="badge bg-amber-100 text-amber-800 dark:bg-amber-900/60 dark:text-amber-200">
                          Transferred
                        </span>
                      )}
                      {call.ai_notes && (
                        <span className="badge bg-indigo-100 text-indigo-700 dark:bg-indigo-900/50 dark:text-indigo-300">
                          <Brain className="w-3 h-3 mr-1" /> AI Notes
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">{formatDate(call.created_at)}</p>
                  </div>
                </div>
                <div className="flex items-center gap-4">
                  {call.status === 'completed' && (call.duration ?? 0) > 0 && (
                    <span className="text-sm text-gray-500 dark:text-gray-400 flex items-center gap-1">
                      <Clock className="w-3.5 h-3.5" /> {formatDuration(call.duration!)}
                    </span>
                  )}
                  {expandedCall === call.id ? (
                    <ChevronUp className="w-5 h-5 text-gray-400" />
                  ) : (
                    <ChevronDown className="w-5 h-5 text-gray-400" />
                  )}
                </div>
              </div>

              {/* Expanded Details with Tabs */}
              {expandedCall === call.id && (
                <div className="mt-4 pt-4 border-t border-gray-100 dark:border-gray-700">
                  {/* Tabs */}
                  <div className="flex gap-1 mb-4 bg-gray-100 dark:bg-gray-800 rounded-lg p-1">
                    {[
                      { id: 'notes', label: 'AI Notes', icon: Sparkles, show: !!call.ai_notes },
                      { id: 'summary', label: 'Summary', icon: MessageSquare, show: true },
                      { id: 'transcript', label: 'Transcript', icon: FileText, show: !!call.transcript },
                    ]
                      .filter((t) => t.show)
                      .map((tab) => (
                        <button
                          key={tab.id}
                          onClick={(e) => { e.stopPropagation(); setTab(call.id, tab.id); }}
                          className={cn(
                            'flex items-center gap-1.5 px-3 py-1.5 rounded-md text-xs font-medium transition-all',
                            getTab(call.id) === tab.id
                              ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm'
                              : 'text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300'
                          )}
                        >
                          <tab.icon className="w-3.5 h-3.5" /> {tab.label}
                        </button>
                      ))}
                  </div>

                  {/* Tab Content */}
                  {getTab(call.id) === 'notes' && call.ai_notes && (
                    <AINotesPanel notes={call.ai_notes} />
                  )}

                  {getTab(call.id) === 'summary' && (
                    <div className="space-y-4">
                      {call.summary && (
                        <div>
                          <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-1 flex items-center gap-1">
                            <MessageSquare className="w-4 h-4" /> Summary
                          </h4>
                          <p className="text-sm text-gray-600 dark:text-gray-400 bg-gray-50 dark:bg-gray-800 rounded-lg p-3">{call.summary}</p>
                        </div>
                      )}
                      {call.client_response && (
                        <div>
                          <h4 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Client Response</h4>
                          <p className="text-sm text-gray-600 dark:text-gray-400 bg-blue-50 dark:bg-blue-950/30 rounded-lg p-3">{call.client_response}</p>
                        </div>
                      )}
                      {call.meeting_time && (
                        <div className="bg-emerald-50 dark:bg-emerald-950/30 rounded-lg p-3">
                          <h4 className="text-sm font-medium text-emerald-800 dark:text-emerald-200 mb-1 flex items-center gap-1">
                            <CalendarCheck className="w-4 h-4" /> Meeting Scheduled
                          </h4>
                          <p className="text-sm text-emerald-700 dark:text-emerald-300">{formatDate(call.meeting_time)}</p>
                          {call.meeting_notes && (
                            <p className="text-sm text-emerald-600 dark:text-emerald-400 mt-1">{call.meeting_notes}</p>
                          )}
                        </div>
                      )}
                    </div>
                  )}

                  {getTab(call.id) === 'transcript' && call.transcript && (
                    <div>
                      <div className="text-sm text-gray-600 dark:text-gray-400 bg-gray-50 dark:bg-gray-800 rounded-lg p-3 max-h-64 overflow-y-auto whitespace-pre-wrap font-mono text-xs leading-relaxed">
                        {call.transcript}
                      </div>
                    </div>
                  )}

                  {/* Footer row */}
                  <div className="flex items-center justify-between mt-4 pt-3 border-t border-gray-100 dark:border-gray-700">
                    <div className="flex gap-4 text-xs text-gray-400 dark:text-gray-500">
                      {(call as any).caller_number && <span>Caller: {(call as any).caller_number}</span>}
                      {call.cost != null && <span>Cost: ${call.cost.toFixed(2)}</span>}
                      {call.vapi_call_id && <span>ID: {call.vapi_call_id}</span>}
                    </div>
                    {call.recording_url && (
                      <a
                        href={call.recording_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs text-primary-600 hover:text-primary-700 dark:text-primary-400"
                      >
                        <ExternalLink className="w-3.5 h-3.5" /> Recording
                      </a>
                    )}
                  </div>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* Pagination */}
      {total > 30 && (
        <div className="flex justify-center gap-2">
          <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={page === 1} className="btn-secondary">
            Previous
          </button>
          <span className="flex items-center text-sm text-gray-500 dark:text-gray-400">Page {page} of {Math.ceil(total / 30)}</span>
          <button
            onClick={() => setPage((p) => p + 1)}
            disabled={page >= Math.ceil(total / 30)}
            className="btn-secondary"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
