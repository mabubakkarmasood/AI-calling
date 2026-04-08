import { useEffect, useState } from 'react';
import {
  Brain,
  Sparkles,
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
  MessageSquare,
  CalendarCheck,
  Phone,
  ChevronDown,
  ChevronUp,
  Clock,
  Building2,
  Mail,
  BarChart3,
  Lightbulb,
  ThumbsUp,
  ThumbsDown,
  Minus,
  Shuffle,
  Eye,
  Mic,
  PieChart,
  ListChecks,
  ShieldCheck,
  Radar,
  HeartPulse,
  BrainCircuit,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { callApi } from '../services/api';
import { cn, formatDate, formatDuration } from '../lib/utils';
import type { AINotes } from '../types';

interface NoteEntry {
  id: string;
  created_at: string;
  duration: number | null;
  status: string;
  interest_level: string | null;
  meeting_time: string | null;
  summary: string | null;
  ai_notes: AINotes;
  lead_name: string;
  lead_company: string | null;
  lead_email: string | null;
  lead_phone: string | null;
  lead_id: string | null;
}

interface NoteStats {
  total_notes: number;
  sentiments: Record<string, number>;
  total_pain_points: number;
  total_action_items: number;
  total_buying_signals: number;
  total_objections: number;
  total_meetings: number;
}

const SENTIMENT_ICONS: Record<string, { icon: typeof ThumbsUp; color: string; bg: string }> = {
  positive: { icon: ThumbsUp, color: 'text-green-600', bg: 'bg-green-50 dark:bg-green-900/30' },
  negative: { icon: ThumbsDown, color: 'text-red-600', bg: 'bg-red-50 dark:bg-red-900/30' },
  neutral: { icon: Minus, color: 'text-gray-500', bg: 'bg-gray-50 dark:bg-gray-800' },
  mixed: { icon: Shuffle, color: 'text-yellow-600', bg: 'bg-yellow-50 dark:bg-yellow-900/30' },
};

const FEATURES = [
  {
    icon: Mic,
    title: 'Auto Call Transcription',
    description: 'Every call is transcribed in real-time and analyzed by AI the moment it ends.',
    color: 'from-violet-500 to-purple-600',
    bg: 'bg-violet-50 dark:bg-violet-950/30',
  },
  {
    icon: HeartPulse,
    title: 'Live Sentiment Analysis',
    description: 'Detects sentiment shifts throughout the call — know when a lead warms up or pulls back.',
    color: 'from-pink-500 to-rose-600',
    bg: 'bg-pink-50 dark:bg-pink-950/30',
  },
  {
    icon: AlertTriangle,
    title: 'Pain Point Detection',
    description: 'Automatically surfaces the lead\'s problems and challenges so you can address them.',
    color: 'from-red-500 to-orange-600',
    bg: 'bg-red-50 dark:bg-red-950/30',
  },
  {
    icon: TrendingUp,
    title: 'Buying Signal Tracker',
    description: 'Identifies positive interest cues like budget mentions, timeline urgency, and decision readiness.',
    color: 'from-green-500 to-emerald-600',
    bg: 'bg-green-50 dark:bg-green-950/30',
  },
  {
    icon: Shield,
    title: 'Objection Mapping',
    description: 'Captures every objection raised so your team can prepare rebuttals for future calls.',
    color: 'from-orange-500 to-amber-600',
    bg: 'bg-orange-50 dark:bg-orange-950/30',
  },
  {
    icon: Users,
    title: 'Decision Maker Intel',
    description: 'Identifies key decision makers and stakeholders mentioned during the conversation.',
    color: 'from-cyan-500 to-blue-600',
    bg: 'bg-cyan-50 dark:bg-cyan-950/30',
  },
  {
    icon: Target,
    title: 'Competitor Intelligence',
    description: 'Flags any competitor or alternative solution the lead brings up during the call.',
    color: 'from-purple-500 to-indigo-600',
    bg: 'bg-purple-50 dark:bg-purple-950/30',
  },
  {
    icon: ListChecks,
    title: 'Smart Action Items',
    description: 'Generates actionable follow-ups like "Send pricing PDF" or "Schedule demo with CTO".',
    color: 'from-amber-500 to-yellow-600',
    bg: 'bg-amber-50 dark:bg-amber-950/30',
  },
  {
    icon: DollarSign,
    title: 'Budget & Timeline Tracking',
    description: 'Extracts budget hints and decision timelines so you know how fast the deal can move.',
    color: 'from-emerald-500 to-teal-600',
    bg: 'bg-emerald-50 dark:bg-emerald-950/30',
  },
  {
    icon: Lightbulb,
    title: 'Meeting Prep Notes',
    description: 'Auto-generates a briefing so you walk into the next meeting fully prepared.',
    color: 'from-blue-500 to-indigo-600',
    bg: 'bg-blue-50 dark:bg-blue-950/30',
  },
  {
    icon: Radar,
    title: 'Cross-Call Insights',
    description: 'Aggregates patterns across all calls — see trending pain points, common objections, and win signals.',
    color: 'from-indigo-500 to-violet-600',
    bg: 'bg-indigo-50 dark:bg-indigo-950/30',
  },
  {
    icon: BrainCircuit,
    title: 'Recommended Next Steps',
    description: 'AI suggests the best follow-up strategy based on the full context of the conversation.',
    color: 'from-teal-500 to-cyan-600',
    bg: 'bg-teal-50 dark:bg-teal-950/30',
  },
];

function StatCard({ label, value, icon: Icon, color }: { label: string; value: number | string; icon: typeof Brain; color: string }) {
  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-4">
      <div className="flex items-center gap-3">
        <div className={cn('w-10 h-10 rounded-lg flex items-center justify-center', color)}>
          <Icon className="w-5 h-5 text-white" />
        </div>
        <div>
          <p className="text-2xl font-bold text-gray-900 dark:text-white">{value}</p>
          <p className="text-xs text-gray-500 dark:text-gray-400">{label}</p>
        </div>
      </div>
    </div>
  );
}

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

function FeatureCard({ feature }: { feature: typeof FEATURES[0] }) {
  const Icon = feature.icon;
  return (
    <div className={cn('rounded-xl border border-gray-200 dark:border-gray-700 p-5 transition-all hover:shadow-md hover:-translate-y-0.5', feature.bg)}>
      <div className={cn('w-10 h-10 rounded-lg bg-gradient-to-br flex items-center justify-center mb-3', feature.color)}>
        <Icon className="w-5 h-5 text-white" />
      </div>
      <h4 className="font-semibold text-gray-900 dark:text-white text-sm mb-1">{feature.title}</h4>
      <p className="text-xs text-gray-600 dark:text-gray-400 leading-relaxed">{feature.description}</p>
    </div>
  );
}

function NoteCard({ entry, expanded, onToggle }: { entry: NoteEntry; expanded: boolean; onToggle: () => void }) {
  const notes = entry.ai_notes;
  const sentimentInfo = SENTIMENT_ICONS[notes.sentiment || 'neutral'] || SENTIMENT_ICONS.neutral;
  const SentimentIcon = sentimentInfo.icon;

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden">
      <div className="flex items-center justify-between p-4 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-750" onClick={onToggle}>
        <div className="flex items-center gap-4 min-w-0 flex-1">
          <div className={cn('w-10 h-10 rounded-full flex items-center justify-center flex-shrink-0', sentimentInfo.bg)}>
            <SentimentIcon className={cn('w-5 h-5', sentimentInfo.color)} />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 flex-wrap">
              <span className="font-semibold text-gray-900 dark:text-white text-sm">{entry.lead_name}</span>
              {entry.lead_company && (
                <span className="text-xs text-gray-500 dark:text-gray-400 flex items-center gap-1">
                  <Building2 className="w-3 h-3" /> {entry.lead_company}
                </span>
              )}
            </div>
            <div className="flex items-center gap-3 mt-1 flex-wrap">
              <span className="text-xs text-gray-400 dark:text-gray-500">{formatDate(entry.created_at)}</span>
              {entry.duration && (
                <span className="text-xs text-gray-400 dark:text-gray-500 flex items-center gap-0.5">
                  <Clock className="w-3 h-3" /> {formatDuration(entry.duration)}
                </span>
              )}
              {entry.interest_level && (
                <span className={cn(
                  'text-[10px] font-medium px-1.5 py-0.5 rounded-full',
                  entry.interest_level === 'hot' ? 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300' :
                  entry.interest_level === 'warm' ? 'bg-orange-100 text-orange-700 dark:bg-orange-900/40 dark:text-orange-300' :
                  entry.interest_level === 'cold' ? 'bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-300' :
                  'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400'
                )}>
                  {entry.interest_level}
                </span>
              )}
              {entry.meeting_time && (
                <span className="text-[10px] font-medium px-1.5 py-0.5 rounded-full bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300 flex items-center gap-0.5">
                  <CalendarCheck className="w-3 h-3" /> Meeting
                </span>
              )}
              <span className={cn(
                'text-[10px] font-medium px-1.5 py-0.5 rounded-full capitalize',
                notes.sentiment === 'positive' ? 'bg-green-100 text-green-700 dark:bg-green-900/40 dark:text-green-300' :
                notes.sentiment === 'negative' ? 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300' :
                notes.sentiment === 'mixed' ? 'bg-yellow-100 text-yellow-700 dark:bg-yellow-900/40 dark:text-yellow-300' :
                'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400'
              )}>
                {notes.sentiment || 'neutral'}
              </span>
            </div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {(notes.buying_signals?.length || 0) > 0 && (
            <span className="hidden sm:flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-green-50 text-green-700 dark:bg-green-900/30 dark:text-green-300">
              <TrendingUp className="w-3 h-3" /> {notes.buying_signals?.length} signal{(notes.buying_signals?.length || 0) > 1 ? 's' : ''}
            </span>
          )}
          {(notes.action_items?.length || 0) > 0 && (
            <span className="hidden sm:flex items-center gap-1 text-[10px] font-medium px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300">
              <Zap className="w-3 h-3" /> {notes.action_items?.length} action{(notes.action_items?.length || 0) > 1 ? 's' : ''}
            </span>
          )}
          {expanded ? <ChevronUp className="w-5 h-5 text-gray-400" /> : <ChevronDown className="w-5 h-5 text-gray-400" />}
        </div>
      </div>

      {!expanded && entry.summary && (
        <div className="px-4 pb-3 -mt-1">
          <p className="text-xs text-gray-500 dark:text-gray-400 line-clamp-2">{entry.summary}</p>
        </div>
      )}

      {expanded && (
        <div className="border-t border-gray-100 dark:border-gray-700 p-4 space-y-4">
          <div className="flex items-center gap-4 flex-wrap text-xs text-gray-500 dark:text-gray-400">
            {entry.lead_phone && (
              <span className="flex items-center gap-1"><Phone className="w-3 h-3" /> {entry.lead_phone}</span>
            )}
            {entry.lead_email && (
              <span className="flex items-center gap-1"><Mail className="w-3 h-3" /> {entry.lead_email}</span>
            )}
          </div>

          {entry.summary && (
            <div className="bg-gray-50 dark:bg-gray-900/50 rounded-lg p-3">
              <p className="text-sm text-gray-700 dark:text-gray-300">{entry.summary}</p>
            </div>
          )}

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

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {notes.budget_indicators && (
              <div className="bg-gray-50 dark:bg-gray-900/40 rounded-lg p-3 border border-gray-200/60 dark:border-gray-700/50">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400 flex items-center gap-1 mb-1">
                  <DollarSign className="w-3 h-3" /> Budget
                </p>
                <p className="text-sm text-gray-800 dark:text-gray-200">{notes.budget_indicators}</p>
              </div>
            )}
            {notes.decision_timeline && (
              <div className="bg-gray-50 dark:bg-gray-900/40 rounded-lg p-3 border border-gray-200/60 dark:border-gray-700/50">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400 flex items-center gap-1 mb-1">
                  <Timer className="w-3 h-3" /> Timeline
                </p>
                <p className="text-sm text-gray-800 dark:text-gray-200">{notes.decision_timeline}</p>
              </div>
            )}
            {entry.meeting_time && (
              <div className="bg-emerald-50 dark:bg-emerald-950/30 rounded-lg p-3 border border-emerald-200/60 dark:border-emerald-800/40">
                <p className="text-[10px] font-semibold uppercase tracking-wider text-emerald-600 dark:text-emerald-400 flex items-center gap-1 mb-1">
                  <CalendarCheck className="w-3 h-3" /> Meeting
                </p>
                <p className="text-sm text-emerald-800 dark:text-emerald-200">{formatDate(entry.meeting_time)}</p>
              </div>
            )}
          </div>

          {notes.meeting_prep_notes && (
            <div className="bg-blue-50/80 dark:bg-blue-950/30 rounded-lg p-4 border border-blue-200/50 dark:border-blue-800/40">
              <p className="text-[10px] font-semibold uppercase tracking-wider text-blue-600 dark:text-blue-400 flex items-center gap-1 mb-2">
                <Lightbulb className="w-3.5 h-3.5" /> Meeting Prep Notes
              </p>
              <p className="text-sm text-blue-900 dark:text-blue-200 leading-relaxed">{notes.meeting_prep_notes}</p>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function AINotetaker() {
  const [entries, setEntries] = useState<NoteEntry[]>([]);
  const [stats, setStats] = useState<NoteStats | null>(null);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [sentimentFilter, setSentimentFilter] = useState('');

  useEffect(() => {
    loadNotes();
  }, [page, sentimentFilter]);

  const loadNotes = async () => {
    setLoading(true);
    try {
      const { data } = await callApi.getAINotes({
        page,
        page_size: 20,
        sentiment: sentimentFilter || undefined,
      });
      setEntries(data.notes || []);
      setTotal(data.total || 0);
      setStats(data.stats || null);
    } catch {
      toast.error('Failed to load AI notes');
    } finally {
      setLoading(false);
    }
  };

  const hasNotes = (stats?.total_notes || 0) > 0;

  if (loading && page === 1) {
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
      {/* Header */}
      <div className="relative overflow-hidden bg-gradient-to-br from-indigo-600 via-purple-600 to-violet-700 rounded-2xl p-6 text-white">
        <div className="absolute top-0 right-0 w-64 h-64 bg-white/5 rounded-full -translate-y-1/2 translate-x-1/3" />
        <div className="absolute bottom-0 left-0 w-40 h-40 bg-white/5 rounded-full translate-y-1/2 -translate-x-1/4" />
        <div className="relative z-10">
          <div className="flex items-center gap-3 mb-2">
            <div className="w-11 h-11 rounded-xl bg-white/20 backdrop-blur-sm flex items-center justify-center">
              <Sparkles className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold">AI Notetaker</h1>
              <p className="text-sm text-white/70">
                {hasNotes
                  ? `${stats!.total_notes} calls analyzed with intelligent insights`
                  : 'Automatic call intelligence — powered by AI'}
              </p>
            </div>
          </div>
          <p className="text-sm text-white/60 mt-3 max-w-2xl leading-relaxed">
            Every call is automatically transcribed, analyzed, and enriched with actionable insights.
            No manual notes needed — the AI captures pain points, buying signals, objections, next steps, and more.
          </p>
        </div>
      </div>

      {/* Features Showcase — always visible */}
      <div>
        <div className="flex items-center gap-2 mb-4">
          <BrainCircuit className="w-5 h-5 text-indigo-500" />
          <h2 className="text-lg font-bold text-gray-900 dark:text-white">What AI Notetaker Captures</h2>
          <span className="text-xs font-medium px-2 py-0.5 rounded-full bg-indigo-100 text-indigo-700 dark:bg-indigo-900/50 dark:text-indigo-300">
            12 Intelligence Modules
          </span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
          {FEATURES.map((f) => (
            <FeatureCard key={f.title} feature={f} />
          ))}
        </div>
      </div>

      {/* How It Works */}
      <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-6">
        <h3 className="text-sm font-bold text-gray-800 dark:text-gray-200 mb-4 flex items-center gap-2">
          <Eye className="w-4 h-4 text-gray-400" /> How It Works
        </h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-6">
          {[
            {
              step: '01',
              title: 'Call Happens',
              desc: 'Your AI agent makes or receives a sales call. Every word is transcribed in real-time.',
              color: 'text-indigo-600 dark:text-indigo-400',
              border: 'border-indigo-200 dark:border-indigo-800',
            },
            {
              step: '02',
              title: 'AI Analyzes',
              desc: 'Within seconds of the call ending, AI extracts 12+ intelligence categories from the transcript.',
              color: 'text-purple-600 dark:text-purple-400',
              border: 'border-purple-200 dark:border-purple-800',
            },
            {
              step: '03',
              title: 'Insights Ready',
              desc: 'Pain points, buying signals, objections, prep notes — all structured and ready for your next move.',
              color: 'text-violet-600 dark:text-violet-400',
              border: 'border-violet-200 dark:border-violet-800',
            },
          ].map((s) => (
            <div key={s.step} className={cn('rounded-xl border-2 border-dashed p-4', s.border)}>
              <span className={cn('text-3xl font-black', s.color)}>{s.step}</span>
              <h4 className="font-semibold text-gray-900 dark:text-white text-sm mt-2">{s.title}</h4>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 leading-relaxed">{s.desc}</p>
            </div>
          ))}
        </div>
      </div>

      {/* Stats Row — shown when there are notes */}
      {hasNotes && stats && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          <StatCard label="Calls Analyzed" value={stats.total_notes} icon={Brain} color="bg-indigo-500" />
          <StatCard label="Pain Points" value={stats.total_pain_points} icon={AlertTriangle} color="bg-red-500" />
          <StatCard label="Buying Signals" value={stats.total_buying_signals} icon={TrendingUp} color="bg-green-500" />
          <StatCard label="Action Items" value={stats.total_action_items} icon={Zap} color="bg-amber-500" />
          <StatCard label="Objections" value={stats.total_objections} icon={Shield} color="bg-orange-500" />
          <StatCard label="Meetings Booked" value={stats.total_meetings} icon={CalendarCheck} color="bg-emerald-500" />
        </div>
      )}

      {/* Sentiment Overview — shown when there are notes */}
      {hasNotes && stats && (
        <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 p-4">
          <h3 className="text-sm font-semibold text-gray-700 dark:text-gray-300 mb-3 flex items-center gap-2">
            <BarChart3 className="w-4 h-4 text-gray-400" /> Sentiment Breakdown
          </h3>
          <div className="flex items-center gap-2 flex-wrap">
            {Object.entries(stats.sentiments).map(([sentiment, count]) => {
              const info = SENTIMENT_ICONS[sentiment] || SENTIMENT_ICONS.neutral;
              const Icon = info.icon;
              const pct = Math.round((count / stats.total_notes) * 100);
              return (
                <button
                  key={sentiment}
                  onClick={() => setSentimentFilter(sentimentFilter === sentiment ? '' : sentiment)}
                  className={cn(
                    'flex items-center gap-2 px-3 py-2 rounded-lg border transition-all text-sm',
                    sentimentFilter === sentiment
                      ? 'border-primary-500 bg-primary-50 dark:bg-primary-900/30 dark:border-primary-400'
                      : 'border-gray-200 dark:border-gray-600 hover:border-gray-300 dark:hover:border-gray-500'
                  )}
                >
                  <Icon className={cn('w-4 h-4', info.color)} />
                  <span className="font-medium text-gray-800 dark:text-gray-200 capitalize">{sentiment}</span>
                  <span className="text-xs text-gray-500 dark:text-gray-400">{count} ({pct}%)</span>
                </button>
              );
            })}
            {sentimentFilter && (
              <button
                onClick={() => setSentimentFilter('')}
                className="text-xs text-primary-600 dark:text-primary-400 hover:underline ml-1"
              >
                Clear filter
              </button>
            )}
          </div>
        </div>
      )}

      {/* Notes List */}
      {hasNotes && entries.length > 0 && (
        <>
          <div className="flex items-center gap-2">
            <FileText className="w-4 h-4 text-gray-400" />
            <h2 className="text-sm font-bold text-gray-800 dark:text-gray-200">Call Notes</h2>
            <span className="text-xs text-gray-400">({total})</span>
          </div>
          <div className="space-y-3">
            {entries.map((entry) => (
              <NoteCard
                key={entry.id}
                entry={entry}
                expanded={expandedId === entry.id}
                onToggle={() => setExpandedId(expandedId === entry.id ? null : entry.id)}
              />
            ))}
          </div>
        </>
      )}

      {/* Empty state when no notes yet */}
      {!hasNotes && (
        <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700 text-center py-14">
          <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-indigo-100 to-purple-100 dark:from-indigo-900/40 dark:to-purple-900/40 flex items-center justify-center mx-auto mb-4">
            <Brain className="w-8 h-8 text-indigo-500 dark:text-indigo-400" />
          </div>
          <h3 className="text-lg font-semibold text-gray-700 dark:text-gray-300 mb-1">Waiting for Your First Call</h3>
          <p className="text-sm text-gray-400 dark:text-gray-500 max-w-md mx-auto leading-relaxed">
            Once you start calling leads, the AI will automatically analyze every conversation and generate rich insights here.
            No setup required — it just works.
          </p>
        </div>
      )}

      {/* Pagination */}
      {total > 20 && (
        <div className="flex justify-center gap-2">
          <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={page === 1} className="btn-secondary">
            Previous
          </button>
          <span className="flex items-center text-sm text-gray-500 dark:text-gray-400">
            Page {page} of {Math.ceil(total / 20)}
          </span>
          <button
            onClick={() => setPage((p) => p + 1)}
            disabled={page >= Math.ceil(total / 20)}
            className="btn-secondary"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
