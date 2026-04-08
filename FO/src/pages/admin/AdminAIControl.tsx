import { useEffect, useState } from 'react';
import { Bot, Zap, MessageSquare, Edit2, Save, X } from 'lucide-react';
import { adminApi } from '../../services/api';
import StatCard from '../../components/admin/StatCard';
import toast from 'react-hot-toast';

interface AIUsage {
  total_tokens_this_month: number;
  month: string;
  top_consumers: { tenant_id: string; tenant_name: string; tokens_used: number }[];
}

interface PromptRow {
  tenant_id: string;
  tenant_name: string;
  agent_name: string | null;
  agent_system_prompt: string | null;
  agent_voice_preset: string | null;
}

interface CallSummary {
  id: string;
  tenant_name: string;
  summary: string;
  interest_level: string | null;
  duration: number | null;
  created_at: string | null;
}

export default function AdminAIControl() {
  const [usage, setUsage] = useState<AIUsage | null>(null);
  const [prompts, setPrompts] = useState<PromptRow[]>([]);
  const [summaries, setSummaries] = useState<CallSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editPrompt, setEditPrompt] = useState('');
  const [activeTab, setActiveTab] = useState<'usage' | 'prompts' | 'summaries'>('usage');

  useEffect(() => {
    Promise.all([
      adminApi.getAIUsage().then(({ data }) => setUsage(data)),
      adminApi.getAIPrompts().then(({ data }) => setPrompts(data)),
      adminApi.getAICallSummaries().then(({ data }) => setSummaries(data)),
    ]).catch(() => toast.error('Failed to load AI data')).finally(() => setLoading(false));
  }, []);

  const handleSavePrompt = (tenantId: string) => {
    adminApi.updateAIPrompt(tenantId, { agent_system_prompt: editPrompt })
      .then(() => {
        toast.success('Prompt updated');
        setEditingId(null);
        setPrompts(prev => prev.map(p => p.tenant_id === tenantId ? { ...p, agent_system_prompt: editPrompt } : p));
      })
      .catch(() => toast.error('Failed to update'));
  };

  if (loading) return <div className="flex items-center justify-center h-64"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
        <Bot className="w-6 h-6" /> AI Control
      </h1>

      <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-1">
        {(['usage', 'prompts', 'summaries'] as const).map((tab) => (
          <button key={tab} onClick={() => setActiveTab(tab)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${activeTab === tab ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500'}`}>
            {tab.charAt(0).toUpperCase() + tab.slice(1)}
          </button>
        ))}
      </div>

      {activeTab === 'usage' && usage && (
        <div className="space-y-6">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <StatCard label="Total Tokens This Month" value={usage.total_tokens_this_month.toLocaleString()} icon={Zap} color="from-yellow-500 to-amber-500" subtitle={usage.month} />
          </div>
          <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
            <h3 className="text-sm font-semibold mb-4">Top Token Consumers</h3>
            <div className="space-y-3">
              {usage.top_consumers.map((c, i) => (
                <div key={c.tenant_id} className="flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <span className="text-sm text-gray-400 w-6">{i + 1}.</span>
                    <span className="text-sm font-medium">{c.tenant_name}</span>
                  </div>
                  <span className="font-mono text-sm">{c.tokens_used.toLocaleString()}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {activeTab === 'prompts' && (
        <div className="space-y-4">
          {prompts.map((p) => (
            <div key={p.tenant_id} className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 shadow-sm">
              <div className="flex items-center justify-between mb-2">
                <div>
                  <span className="font-medium text-gray-900 dark:text-white">{p.tenant_name}</span>
                  <span className="text-xs text-gray-400 ml-2">Agent: {p.agent_name || 'Default'} | Voice: {p.agent_voice_preset || 'Default'}</span>
                </div>
                {editingId === p.tenant_id ? (
                  <div className="flex gap-1">
                    <button onClick={() => handleSavePrompt(p.tenant_id)} className="p-1.5 rounded-lg bg-emerald-500 text-white"><Save className="w-3 h-3" /></button>
                    <button onClick={() => setEditingId(null)} className="p-1.5 rounded-lg bg-gray-200 dark:bg-gray-700"><X className="w-3 h-3" /></button>
                  </div>
                ) : (
                  <button onClick={() => { setEditingId(p.tenant_id); setEditPrompt(p.agent_system_prompt || ''); }} className="p-1.5 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800">
                    <Edit2 className="w-4 h-4 text-gray-400" />
                  </button>
                )}
              </div>
              {editingId === p.tenant_id ? (
                <textarea value={editPrompt} onChange={(e) => setEditPrompt(e.target.value)} rows={6}
                  className="w-full p-3 bg-gray-50 dark:bg-gray-900 rounded-lg text-sm border border-gray-200 dark:border-gray-700" />
              ) : (
                <pre className="text-xs text-gray-600 dark:text-gray-400 whitespace-pre-wrap max-h-32 overflow-y-auto">
                  {p.agent_system_prompt || '(Using default prompt)'}
                </pre>
              )}
            </div>
          ))}
        </div>
      )}

      {activeTab === 'summaries' && (
        <div className="space-y-3">
          {summaries.map((s) => (
            <div key={s.id} className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 shadow-sm">
              <div className="flex items-center justify-between mb-2">
                <span className="text-sm font-medium">{s.tenant_name}</span>
                <div className="flex items-center gap-2">
                  {s.interest_level && <span className={`text-xs px-2 py-0.5 rounded-full ${s.interest_level === 'hot' ? 'bg-red-100 text-red-700' : s.interest_level === 'warm' ? 'bg-amber-100 text-amber-700' : 'bg-blue-100 text-blue-700'}`}>{s.interest_level}</span>}
                  {s.duration && <span className="text-xs text-gray-400">{Math.floor(s.duration / 60)}:{String(s.duration % 60).padStart(2, '0')}</span>}
                  <span className="text-xs text-gray-400">{s.created_at ? new Date(s.created_at).toLocaleDateString() : ''}</span>
                </div>
              </div>
              <p className="text-sm text-gray-600 dark:text-gray-400">{s.summary}</p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
