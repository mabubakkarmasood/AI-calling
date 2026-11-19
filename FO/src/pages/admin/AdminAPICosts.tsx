import { useEffect, useState } from 'react';
import { DollarSign, Phone, Cpu, TrendingUp, Calendar, Mic2 } from 'lucide-react';
import { Link } from 'react-router-dom';
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, BarChart, Bar, Legend } from 'recharts';
import { adminApi } from '../../services/api';
import StatCard from '../../components/admin/StatCard';
import toast from 'react-hot-toast';
import { useAdminPlanNames } from '../../hooks/useAdminPlanNames';

type Period = 'day' | 'week' | 'month' | 'year';

interface CostSummary {
  period: string;
  since: string;
  costs: {
    twilio: { total: number; actual_reported: number; estimated_from_duration: number; per_minute_rate: number };
    openai: { total: number; llm_tokens: number; stt_transcription: number; per_1k_tokens_rate: number; stt_per_minute_rate: number };
    elevenlabs?: {
      total: number;
      tts_voice: number;
      per_minute_rate: number;
      per_1k_characters_rate: number;
      estimated_characters_per_minute: number;
      enabled_globally: boolean;
    };
    total: number;
  };
  usage: { total_calls: number; inbound_calls: number; outbound_calls: number; total_duration_minutes: number; total_tokens: number };
}

interface TenantCost {
  tenant_id: string; tenant_name: string; subscription_plan: string;
  call_count: number; duration_minutes: number; tokens_used: number;
  twilio_cost: number; openai_cost: number; elevenlabs_cost?: number; total_cost: number;
}

interface DailyRow {
  date: string; call_count: number; duration_minutes: number;
  twilio_cost: number; openai_stt_cost: number; elevenlabs_tts_cost?: number; total_cost: number;
}

const PERIODS: { key: Period; label: string }[] = [
  { key: 'day', label: 'Today' },
  { key: 'week', label: 'This Week' },
  { key: 'month', label: 'This Month' },
  { key: 'year', label: 'This Year' },
];

function fmt$(n: number) {
  return `$${n.toFixed(2)}`;
}

export default function AdminAPICosts() {
  const [period, setPeriod] = useState<Period>('month');
  const [summary, setSummary] = useState<CostSummary | null>(null);
  const [byTenant, setByTenant] = useState<TenantCost[]>([]);
  const [daily, setDaily] = useState<DailyRow[]>([]);
  const [loading, setLoading] = useState(true);
  const { getPlanName } = useAdminPlanNames();

  const load = (p: Period) => {
    setLoading(true);
    Promise.all([
      adminApi.getAPICostSummary(p),
      adminApi.getAPICostByTenant(p),
      adminApi.getAPICostDaily(p === 'day' ? 1 : p === 'week' ? 7 : p === 'month' ? 30 : 365),
    ]).then(([sumRes, tenantRes, dailyRes]) => {
      setSummary(sumRes.data);
      setByTenant(tenantRes.data);
      setDaily(dailyRes.data);
    }).catch(() => toast.error('Failed to load cost data'))
      .finally(() => setLoading(false));
  };

  useEffect(() => { load(period); }, [period]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <DollarSign className="w-6 h-6" /> API Costs
          </h1>
          <p className="text-sm text-gray-400 mt-0.5">Estimated platform costs across Twilio, OpenAI, and ElevenLabs when enabled</p>
        </div>
        <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-0.5">
          {PERIODS.map((p) => (
            <button key={p.key} onClick={() => setPeriod(p.key)}
              className={`px-4 py-1.5 rounded-lg text-sm font-medium transition-colors ${period === p.key ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}>
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>
      ) : summary && (
        <>
          {/* Top stats */}
          <div
            className={`grid grid-cols-2 gap-4 ${summary.costs.elevenlabs?.enabled_globally ? 'md:grid-cols-5' : 'md:grid-cols-4'}`}
          >
            <StatCard label="Total Cost" value={fmt$(summary.costs.total)} icon={DollarSign} color="from-amber-500 to-orange-500" />
            <StatCard label="Twilio Cost" value={fmt$(summary.costs.twilio.total)} icon={Phone} color="from-purple-500 to-violet-500" />
            <StatCard label="OpenAI Cost" value={fmt$(summary.costs.openai.total)} icon={Cpu} color="from-blue-500 to-cyan-500" />
            {summary.costs.elevenlabs?.enabled_globally ? (
              <StatCard
                label="ElevenLabs TTS"
                value={fmt$(summary.costs.elevenlabs?.total ?? 0)}
                icon={Mic2}
                color="from-sky-500 to-blue-500"
              />
            ) : (
              <StatCard label="Total Calls" value={summary.usage.total_calls.toLocaleString()} icon={TrendingUp} color="from-emerald-500 to-teal-500" />
            )}
            {summary.costs.elevenlabs?.enabled_globally ? (
              <StatCard label="Total Calls" value={summary.usage.total_calls.toLocaleString()} icon={TrendingUp} color="from-emerald-500 to-teal-500" />
            ) : null}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            {/* Cost breakdown */}
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-5 shadow-sm">
              <h3 className="font-semibold text-gray-900 dark:text-white mb-4">Cost Breakdown</h3>
              <div className="space-y-3">
                <div className="flex justify-between items-center p-3 rounded-xl bg-purple-50 dark:bg-purple-900/20">
                  <div>
                    <p className="font-medium text-gray-900 dark:text-white">Twilio Voice</p>
                    <p className="text-xs text-gray-400">{summary.usage.total_duration_minutes.toFixed(0)} min &middot; ${summary.costs.twilio.per_minute_rate}/min</p>
                  </div>
                  <span className="text-lg font-bold text-purple-600">{fmt$(summary.costs.twilio.total)}</span>
                </div>
                <div className="flex justify-between items-center p-3 rounded-xl bg-blue-50 dark:bg-blue-900/20">
                  <div>
                    <p className="font-medium text-gray-900 dark:text-white">OpenAI LLM</p>
                    <p className="text-xs text-gray-400">{(summary.usage.total_tokens / 1000).toFixed(1)}K tokens &middot; ${summary.costs.openai.per_1k_tokens_rate}/1k</p>
                  </div>
                  <span className="text-lg font-bold text-blue-600">{fmt$(summary.costs.openai.llm_tokens)}</span>
                </div>
                <div className="flex justify-between items-center p-3 rounded-xl bg-cyan-50 dark:bg-cyan-900/20">
                  <div>
                    <p className="font-medium text-gray-900 dark:text-white">OpenAI STT</p>
                    <p className="text-xs text-gray-400">{summary.usage.total_duration_minutes.toFixed(0)} min &middot; ${summary.costs.openai.stt_per_minute_rate}/min</p>
                  </div>
                  <span className="text-lg font-bold text-cyan-600">{fmt$(summary.costs.openai.stt_transcription)}</span>
                </div>
                {summary.costs.elevenlabs?.enabled_globally ? (
                  <div className="flex justify-between items-center p-3 rounded-xl bg-sky-50 dark:bg-sky-900/20">
                    <div>
                      <p className="font-medium text-gray-900 dark:text-white flex items-center gap-1">
                        ElevenLabs TTS{' '}
                        <Link to="/admin/config/elevenlabs" className="text-[10px] text-sky-600 hover:underline">
                          config
                        </Link>
                      </p>
                      <p className="text-xs text-gray-400">
                        {summary.usage.total_duration_minutes.toFixed(0)} min &middot; $
                        {summary.costs.elevenlabs.per_minute_rate}/min est.
                      </p>
                    </div>
                    <span className="text-lg font-bold text-sky-600">
                      {fmt$(summary.costs.elevenlabs.total)}
                    </span>
                  </div>
                ) : null}
              </div>
              <div className="mt-3 pt-3 border-t border-gray-200 dark:border-gray-700 flex justify-between">
                <span className="font-semibold text-gray-900 dark:text-white">Total</span>
                <span className="text-xl font-bold text-amber-600">{fmt$(summary.costs.total)}</span>
              </div>
            </div>

            {/* Usage stats */}
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-5 shadow-sm">
              <h3 className="font-semibold text-gray-900 dark:text-white mb-4">Usage Stats</h3>
              <dl className="space-y-3 text-sm">
                <div className="flex justify-between py-2 border-b border-gray-100 dark:border-gray-800">
                  <dt className="text-gray-500">Total Calls</dt><dd className="font-semibold">{summary.usage.total_calls.toLocaleString()}</dd>
                </div>
                <div className="flex justify-between py-2 border-b border-gray-100 dark:border-gray-800">
                  <dt className="text-gray-500">Outbound Calls</dt><dd className="font-semibold">{summary.usage.outbound_calls.toLocaleString()}</dd>
                </div>
                <div className="flex justify-between py-2 border-b border-gray-100 dark:border-gray-800">
                  <dt className="text-gray-500">Inbound Calls</dt><dd className="font-semibold">{summary.usage.inbound_calls.toLocaleString()}</dd>
                </div>
                <div className="flex justify-between py-2 border-b border-gray-100 dark:border-gray-800">
                  <dt className="text-gray-500">Total Duration</dt><dd className="font-semibold">{summary.usage.total_duration_minutes.toFixed(0)} min</dd>
                </div>
                <div className="flex justify-between py-2">
                  <dt className="text-gray-500">Total Tokens</dt><dd className="font-semibold">{(summary.usage.total_tokens / 1000).toFixed(1)}K</dd>
                </div>
              </dl>
              <div className="mt-4 p-3 bg-amber-50 dark:bg-amber-900/20 rounded-xl">
                <p className="text-xs text-amber-600 dark:text-amber-400 font-medium">⚠ Cost Estimation</p>
                <p className="text-xs text-gray-500 mt-1">Costs are estimated from usage data. Actual charges may differ. Check your Twilio and OpenAI billing dashboards for exact figures.</p>
              </div>
            </div>
          </div>

          {/* Daily cost chart */}
          {daily.length > 1 && (
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-5 shadow-sm">
              <h3 className="font-semibold text-gray-900 dark:text-white mb-4 flex items-center gap-2">
                <Calendar className="w-4 h-4" /> Daily Cost Trend
              </h3>
              <ResponsiveContainer width="100%" height={220}>
                <AreaChart data={daily}>
                  <defs>
                    <linearGradient id="twilioCost" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#8b5cf6" stopOpacity={0.3} />
                      <stop offset="95%" stopColor="#8b5cf6" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="openaiCost" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#3b82f6" stopOpacity={0.3} />
                      <stop offset="95%" stopColor="#3b82f6" stopOpacity={0} />
                    </linearGradient>
                    <linearGradient id="elevenlabsCost" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="5%" stopColor="#0ea5e9" stopOpacity={0.3} />
                      <stop offset="95%" stopColor="#0ea5e9" stopOpacity={0} />
                    </linearGradient>
                  </defs>
                  <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(d) => d.slice(5)} />
                  <YAxis tick={{ fontSize: 11 }} tickFormatter={(v) => `$${v}`} />
                  <Tooltip formatter={(v: any) => [`$${Number(v).toFixed(3)}`]} />
                  <Legend />
                  <Area type="monotone" dataKey="twilio_cost" name="Twilio" stroke="#8b5cf6" fill="url(#twilioCost)" strokeWidth={2} />
                  <Area type="monotone" dataKey="openai_stt_cost" name="OpenAI STT" stroke="#3b82f6" fill="url(#openaiCost)" strokeWidth={2} />
                  {summary.costs.elevenlabs?.enabled_globally ? (
                    <Area
                      type="monotone"
                      dataKey="elevenlabs_tts_cost"
                      name="ElevenLabs"
                      stroke="#0ea5e9"
                      fill="url(#elevenlabsCost)"
                      strokeWidth={2}
                    />
                  ) : null}
                </AreaChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Per-tenant breakdown */}
          {byTenant.length > 0 && (
            <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm">
              <div className="p-4 border-b border-gray-200 dark:border-gray-700">
                <h3 className="font-semibold text-gray-900 dark:text-white">Cost by Tenant</h3>
              </div>
              <table className="w-full text-sm">
                <thead><tr className="border-b border-gray-100 dark:border-gray-800">
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-gray-400">Tenant</th>
                  <th className="text-left py-2.5 px-4 text-xs font-medium text-gray-400">Package</th>
                  <th className="text-right py-2.5 px-4 text-xs font-medium text-gray-400">Calls</th>
                  <th className="text-right py-2.5 px-4 text-xs font-medium text-gray-400">Duration</th>
                  <th className="text-right py-2.5 px-4 text-xs font-medium text-gray-400">Twilio</th>
                  <th className="text-right py-2.5 px-4 text-xs font-medium text-gray-400">OpenAI</th>
                  {summary.costs.elevenlabs?.enabled_globally ? (
                    <th className="text-right py-2.5 px-4 text-xs font-medium text-gray-400">ElevenLabs</th>
                  ) : null}
                  <th className="text-right py-2.5 px-4 text-xs font-medium text-gray-400 font-bold">Total</th>
                </tr></thead>
                <tbody>
                  {byTenant.map((t) => (
                    <tr key={t.tenant_id} className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/50">
                      <td className="py-3 px-4 font-medium">{t.tenant_name}</td>
                      <td className="py-3 px-4"><span className="px-2 py-0.5 rounded-full text-xs bg-gray-100 dark:bg-gray-700">{getPlanName(t.subscription_plan)}</span></td>
                      <td className="py-3 px-4 text-right">{t.call_count}</td>
                      <td className="py-3 px-4 text-right text-gray-500">{t.duration_minutes.toFixed(0)}m</td>
                      <td className="py-3 px-4 text-right text-purple-600">{fmt$(t.twilio_cost)}</td>
                      <td className="py-3 px-4 text-right text-blue-600">{fmt$(t.openai_cost)}</td>
                      {summary.costs.elevenlabs?.enabled_globally ? (
                        <td className="py-3 px-4 text-right text-sky-600">{fmt$(t.elevenlabs_cost ?? 0)}</td>
                      ) : null}
                      <td className="py-3 px-4 text-right font-bold text-amber-600">{fmt$(t.total_cost)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
