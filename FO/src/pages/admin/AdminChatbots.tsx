import { useEffect, useState } from 'react';
import { MessageCircle, ExternalLink, Check, X, Search, Phone, MessageSquare } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';

interface ChatbotRow {
  id: string;
  name: string;
  embed_enabled: boolean;
  embed_template: string;
  embed_agent_name: string;
  embed_color: string;
  embed_url: string;
  whatsapp_enabled: boolean;
  inbound_enabled: boolean;
  inbound_mode: string | null;
  whatsapp_phone_number_id: string | null;
}

function StatusDot({ on, label }: { on: boolean; label: string }) {
  return (
    <div className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${on ? 'bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-400' : 'bg-gray-100 dark:bg-gray-700 text-gray-400'}`}>
      {on ? <Check className="w-3 h-3" /> : <X className="w-3 h-3" />}
      {label}
    </div>
  );
}

export default function AdminChatbots() {
  const [chatbots, setChatbots] = useState<ChatbotRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState<'all' | 'chat' | 'whatsapp' | 'inbound'>('all');

  useEffect(() => {
    adminApi.getChatbots()
      .then(({ data }) => setChatbots(data))
      .catch(() => toast.error('Failed to load chatbots'))
      .finally(() => setLoading(false));
  }, []);

  const filtered = chatbots.filter((c) => {
    if (search && !c.name.toLowerCase().includes(search.toLowerCase()) && !c.embed_agent_name?.toLowerCase().includes(search.toLowerCase())) return false;
    if (statusFilter === 'chat' && !c.embed_enabled) return false;
    if (statusFilter === 'whatsapp' && !c.whatsapp_enabled) return false;
    if (statusFilter === 'inbound' && !c.inbound_enabled) return false;
    return true;
  });

  const stats = {
    chat: chatbots.filter((c) => c.embed_enabled).length,
    whatsapp: chatbots.filter((c) => c.whatsapp_enabled).length,
    inbound: chatbots.filter((c) => c.inbound_enabled).length,
  };

  if (loading) return <div className="flex justify-center py-12"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <MessageCircle className="w-6 h-6" /> Chatbots & Channels
          </h1>
          <p className="text-sm text-gray-500 mt-0.5">Chat widget, WhatsApp, and inbound call settings per tenant</p>
        </div>
      </div>

      {/* Summary stats */}
      <div className="grid grid-cols-3 gap-4">
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 text-center shadow-sm">
          <MessageCircle className="w-5 h-5 text-indigo-500 mx-auto mb-1" />
          <p className="text-2xl font-bold text-gray-900 dark:text-white">{stats.chat}</p>
          <p className="text-xs text-gray-400">Chat Enabled</p>
        </div>
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 text-center shadow-sm">
          <MessageSquare className="w-5 h-5 text-green-500 mx-auto mb-1" />
          <p className="text-2xl font-bold text-gray-900 dark:text-white">{stats.whatsapp}</p>
          <p className="text-xs text-gray-400">WhatsApp Enabled</p>
        </div>
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-4 text-center shadow-sm">
          <Phone className="w-5 h-5 text-blue-500 mx-auto mb-1" />
          <p className="text-2xl font-bold text-gray-900 dark:text-white">{stats.inbound}</p>
          <p className="text-xs text-gray-400">Inbound Calls</p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative flex-1 min-w-[200px] max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search tenant or agent..."
            className="w-full pl-10 pr-4 py-2 rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 text-sm focus:ring-2 focus:ring-amber-500/30 outline-none" />
        </div>
        <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-0.5">
          {([
            { key: 'all', label: 'All' },
            { key: 'chat', label: 'Chat' },
            { key: 'whatsapp', label: 'WhatsApp' },
            { key: 'inbound', label: 'Inbound' },
          ] as const).map((opt) => (
            <button key={opt.key} onClick={() => setStatusFilter(opt.key)}
              className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors ${statusFilter === opt.key ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}>
              {opt.label}
            </button>
          ))}
        </div>
        <span className="text-sm text-gray-400">{filtered.length} tenants</span>
      </div>

      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-200 dark:border-gray-700">
              <th className="text-left py-3 px-4 font-medium text-gray-500">Tenant</th>
              <th className="text-center py-3 px-4 font-medium text-gray-500">Chat Widget</th>
              <th className="text-center py-3 px-4 font-medium text-gray-500">WhatsApp</th>
              <th className="text-center py-3 px-4 font-medium text-gray-500">Inbound Calls</th>
              <th className="text-left py-3 px-4 font-medium text-gray-500">Details</th>
              <th className="py-3 px-4"></th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((c) => (
              <tr key={c.id} className="border-b border-gray-100 dark:border-gray-800 hover:bg-gray-50 dark:hover:bg-gray-800/50 transition">
                <td className="py-3 px-4">
                  <div className="flex items-center gap-3">
                    <div className="w-8 h-8 rounded-lg flex items-center justify-center" style={{ backgroundColor: c.embed_color ? `${c.embed_color}20` : '#6366f120' }}>
                      <MessageCircle className="w-4 h-4" style={{ color: c.embed_color || '#6366f1' }} />
                    </div>
                    <div>
                      <p className="font-semibold text-gray-900 dark:text-white">{c.name}</p>
                      <p className="text-xs text-gray-400">Agent: {c.embed_agent_name}</p>
                    </div>
                  </div>
                </td>
                <td className="py-3 px-4 text-center">
                  <div className="flex justify-center">
                    <StatusDot on={c.embed_enabled} label={c.embed_enabled ? 'On' : 'Off'} />
                  </div>
                </td>
                <td className="py-3 px-4 text-center">
                  <div className="flex flex-col items-center gap-1">
                    <StatusDot on={c.whatsapp_enabled} label={c.whatsapp_enabled ? 'Connected' : 'Off'} />
                    {c.whatsapp_enabled && c.whatsapp_phone_number_id && (
                      <span className="text-[10px] text-gray-400 font-mono">{c.whatsapp_phone_number_id.slice(0, 12)}…</span>
                    )}
                  </div>
                </td>
                <td className="py-3 px-4 text-center">
                  <div className="flex flex-col items-center gap-1">
                    <StatusDot on={c.inbound_enabled} label={c.inbound_enabled ? 'Active' : 'Off'} />
                    {c.inbound_enabled && c.inbound_mode && (
                      <span className="text-[10px] text-gray-400 capitalize">{c.inbound_mode.replace('_', ' ')}</span>
                    )}
                  </div>
                </td>
                <td className="py-3 px-4">
                  <p className="text-xs text-gray-400">Template: {c.embed_template}</p>
                </td>
                <td className="py-3 px-4">
                  <a href={`${window.location.origin}${c.embed_url}`} target="_blank" rel="noopener noreferrer"
                    className="flex items-center gap-1 text-xs text-indigo-500 hover:text-indigo-700">
                    <ExternalLink className="w-3 h-3" /> Open
                  </a>
                </td>
              </tr>
            ))}
            {filtered.length === 0 && <tr><td colSpan={6} className="text-center py-8 text-gray-400">No chatbots match your filters</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}
