import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Building2, Users, Phone, PhoneIncoming, FileText, Link2, Zap, Shield, MessageCircle } from 'lucide-react';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import StatCard from '../../components/admin/StatCard';
import toast from 'react-hot-toast';
import { useAdminPlanNames } from '../../hooks/useAdminPlanNames';

interface TenantDetail {
  id: string;
  name: string;
  domain: string | null;
  subscription_plan: string;
  is_active: boolean;
  stripe_customer_id: string | null;
  stripe_subscription_id: string | null;
  outbound_phone_number: string | null;
  phone_number_status: string | null;
  agent_name: string | null;
  agent_system_prompt: string | null;
  agent_voice_preset: string | null;
  company_description: string | null;
  email_provider: string | null;
  sending_email: string | null;
  embed_enabled: boolean;
  embed_template: string | null;
  embed_agent_name: string | null;
  inbound_enabled: boolean;
  inbound_mode: string | null;
  inbound_greeting: string | null;
  whatsapp_enabled: boolean;
  created_at: string | null;
  updated_at: string | null;
  users: { id: string; email: string; full_name: string; role: string; is_active: boolean }[];
  integrations: { name: string; connected: boolean }[];
  usage: { calls_this_month: number; documents_this_month: number; tokens_this_month: number };
  plan: { name: string; max_calls_per_month: number; max_documents: number; features: string[] };
  totals: { calls_all_time: number; documents_all_time: number; leads: number; campaigns: number };
}

export default function AdminTenantDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [tenant, setTenant] = useState<TenantDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState('overview');
  const { getPlanName } = useAdminPlanNames();

  useEffect(() => {
    if (!id) return;
    adminApi.getTenantDetail(id)
      .then(({ data }) => setTenant(data))
      .catch(() => toast.error('Failed to load tenant'))
      .finally(() => setLoading(false));
  }, [id]);

  if (loading) return <div className="flex items-center justify-center h-64"><div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" /></div>;
  if (!tenant) return <div className="text-center py-12 text-gray-500">Tenant not found</div>;

  const tabs = ['overview', 'usage', 'integrations', 'ai_config', 'users'];

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <button onClick={() => navigate('/admin/tenants')} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800">
          <ArrowLeft className="w-5 h-5" />
        </button>
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{tenant.name}</h1>
          <div className="flex items-center gap-2 mt-1">
            <StatusBadge status={tenant.is_active ? 'active' : 'inactive'} />
            <StatusBadge status={getPlanName(tenant.subscription_plan)} />
            {tenant.domain && <span className="text-sm text-gray-400">{tenant.domain}</span>}
          </div>
        </div>
      </div>

      <div className="flex gap-1 bg-gray-100 dark:bg-gray-800 rounded-xl p-1">
        {tabs.map((tab) => (
          <button key={tab} onClick={() => setActiveTab(tab)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${activeTab === tab ? 'bg-white dark:bg-gray-700 text-gray-900 dark:text-white shadow-sm' : 'text-gray-500 hover:text-gray-700'}`}>
            {tab.replace('_', ' ').replace(/\b\w/g, c => c.toUpperCase())}
          </button>
        ))}
      </div>

      {activeTab === 'overview' && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <StatCard label="Calls This Month" value={tenant.usage.calls_this_month} icon={Phone} color="from-amber-500 to-orange-500" />
            <StatCard label="Documents" value={tenant.usage.documents_this_month} icon={FileText} color="from-blue-500 to-cyan-500" />
            <StatCard label="All-Time Calls" value={tenant.totals.calls_all_time} icon={Phone} color="from-purple-500 to-violet-500" />
            <StatCard label="Leads" value={tenant.totals.leads} icon={Users} color="from-emerald-500 to-teal-500" />
          </div>
          <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
            <h3 className="font-semibold text-gray-900 dark:text-white mb-4">Details</h3>
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div><span className="text-gray-500">Phone:</span> <span className="ml-2 text-gray-900 dark:text-white">{tenant.outbound_phone_number || 'Not set'}</span></div>
              <div><span className="text-gray-500">Phone Status:</span> <span className="ml-2"><StatusBadge status={tenant.phone_number_status || 'pending'} /></span></div>
              <div><span className="text-gray-500">Email Provider:</span> <span className="ml-2 text-gray-900 dark:text-white">{tenant.email_provider || 'None'}</span></div>
              <div><span className="text-gray-500">Sending Email:</span> <span className="ml-2 text-gray-900 dark:text-white">{tenant.sending_email || 'Not set'}</span></div>
              <div><span className="text-gray-500">Stripe Customer:</span> <span className="ml-2 text-gray-900 dark:text-white font-mono text-xs">{tenant.stripe_customer_id || 'None'}</span></div>
              <div><span className="text-gray-500">Created:</span> <span className="ml-2 text-gray-900 dark:text-white">{tenant.created_at ? new Date(tenant.created_at).toLocaleDateString() : '-'}</span></div>
              <div className="col-span-2"><span className="text-gray-500">Description:</span> <span className="ml-2 text-gray-900 dark:text-white">{tenant.company_description || '-'}</span></div>
            </div>
          </div>
        </div>
      )}

      {activeTab === 'usage' && (
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
          <h3 className="font-semibold text-gray-900 dark:text-white mb-4">Package & Usage</h3>
          <div className="space-y-4">
            <div><span className="text-sm text-gray-500">Package:</span> <span className="ml-2 font-medium">{tenant.plan.name}</span></div>
            {[
              { label: 'Calls', used: tenant.usage.calls_this_month, max: tenant.plan.max_calls_per_month },
              { label: 'Documents', used: tenant.usage.documents_this_month, max: tenant.plan.max_documents },
            ].map(({ label, used, max }) => {
              const pct = max > 0 ? Math.min(100, Math.round((used / max) * 100)) : 0;
              return (
                <div key={label}>
                  <div className="flex justify-between text-sm mb-1">
                    <span className="text-gray-600 dark:text-gray-400">{label}</span>
                    <span className="text-gray-900 dark:text-white">{used} / {max || 'Unlimited'}</span>
                  </div>
                  <div className="w-full h-2 bg-gray-100 dark:bg-gray-700 rounded-full overflow-hidden">
                    <div className={`h-full rounded-full ${pct > 90 ? 'bg-red-500' : pct > 70 ? 'bg-amber-500' : 'bg-emerald-500'}`} style={{ width: `${pct}%` }} />
                  </div>
                </div>
              );
            })}
            <div className="text-sm"><span className="text-gray-500">Tokens Used:</span> <span className="ml-2">{tenant.usage.tokens_this_month.toLocaleString()}</span></div>
            {tenant.plan.features.length > 0 && (
              <div>
                <span className="text-sm text-gray-500">Features:</span>
                <div className="flex flex-wrap gap-1 mt-1">{tenant.plan.features.map((f) => <span key={f} className="px-2 py-0.5 bg-gray-100 dark:bg-gray-700 rounded-full text-xs">{f}</span>)}</div>
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === 'integrations' && (
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm">
          <h3 className="font-semibold text-gray-900 dark:text-white mb-4">Integration Status</h3>
          <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
            {tenant.integrations.map((integ) => (
              <div key={integ.name} className="flex items-center gap-3 p-3 rounded-xl border border-gray-100 dark:border-gray-700">
                <Link2 className={`w-5 h-5 ${integ.connected ? 'text-emerald-500' : 'text-gray-300'}`} />
                <div>
                  <span className="text-sm font-medium text-gray-900 dark:text-white">{integ.name}</span>
                  <StatusBadge status={integ.connected ? 'connected' : 'not_configured'} className="ml-2" />
                </div>
              </div>
            ))}
          </div>
          <div className="mt-4 space-y-3">
            <div className="flex items-center gap-3 p-3 rounded-xl border border-gray-100 dark:border-gray-700">
              <Shield className={`w-5 h-5 ${tenant.embed_enabled ? 'text-emerald-500' : 'text-gray-300'}`} />
              <span className="text-sm font-medium">Embed Chat:</span>
              <StatusBadge status={tenant.embed_enabled ? 'active' : 'inactive'} />
              {tenant.embed_agent_name && <span className="text-xs text-gray-400">Agent: {tenant.embed_agent_name}</span>}
            </div>
            <div className="flex items-center gap-3 p-3 rounded-xl border border-gray-100 dark:border-gray-700">
              <PhoneIncoming className={`w-5 h-5 ${tenant.inbound_enabled ? 'text-blue-500' : 'text-gray-300'}`} />
              <span className="text-sm font-medium">Inbound Calls:</span>
              <StatusBadge status={tenant.inbound_enabled ? 'active' : 'inactive'} />
              {tenant.inbound_mode && <span className="text-xs text-gray-400">Mode: {tenant.inbound_mode === 'straight_ai' ? 'Straight to AI' : 'IVR Menu'}</span>}
            </div>
            <div className="flex items-center gap-3 p-3 rounded-xl border border-gray-100 dark:border-gray-700">
              <MessageCircle className={`w-5 h-5 ${tenant.whatsapp_enabled ? 'text-green-500' : 'text-gray-300'}`} />
              <span className="text-sm font-medium">WhatsApp:</span>
              <StatusBadge status={tenant.whatsapp_enabled ? 'active' : 'inactive'} />
            </div>
          </div>
        </div>
      )}

      {activeTab === 'ai_config' && (
        <div className="space-y-6">
          <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm space-y-4">
            <h3 className="font-semibold text-gray-900 dark:text-white">Outbound AI Configuration</h3>
            <div className="text-sm"><span className="text-gray-500">Agent Name:</span> <span className="ml-2">{tenant.agent_name || 'Default'}</span></div>
            <div className="text-sm"><span className="text-gray-500">Voice Preset:</span> <span className="ml-2">{tenant.agent_voice_preset || 'Default'}</span></div>
            <div>
              <span className="text-sm text-gray-500">System Prompt:</span>
              <pre className="mt-2 p-4 bg-gray-50 dark:bg-gray-900 rounded-xl text-xs overflow-auto max-h-64 whitespace-pre-wrap">
                {tenant.agent_system_prompt || 'Using default system prompt'}
              </pre>
            </div>
          </div>
          <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 p-6 shadow-sm space-y-4">
            <h3 className="font-semibold text-gray-900 dark:text-white flex items-center gap-2">
              <PhoneIncoming className="w-5 h-5 text-blue-500" /> Inbound Call Configuration
            </h3>
            <div className="grid grid-cols-2 gap-4 text-sm">
              <div><span className="text-gray-500">Enabled:</span> <span className="ml-2"><StatusBadge status={tenant.inbound_enabled ? 'active' : 'inactive'} /></span></div>
              <div><span className="text-gray-500">Mode:</span> <span className="ml-2">{tenant.inbound_mode === 'ivr' ? 'IVR Menu' : 'Straight to AI'}</span></div>
            </div>
            {tenant.inbound_greeting && (
              <div>
                <span className="text-sm text-gray-500">Custom Greeting:</span>
                <p className="mt-1 p-3 bg-blue-50 dark:bg-blue-950/30 rounded-lg text-sm text-blue-900 dark:text-blue-200">{tenant.inbound_greeting}</p>
              </div>
            )}
          </div>
        </div>
      )}

      {activeTab === 'users' && (
        <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 shadow-sm">
          <div className="p-4 border-b border-gray-100 dark:border-gray-800">
            <h3 className="font-semibold text-gray-900 dark:text-white">Users ({tenant.users.length})</h3>
          </div>
          <table className="w-full text-sm">
            <thead><tr className="border-b border-gray-100 dark:border-gray-800">
              <th className="text-left py-3 px-4 text-gray-500 font-medium">Email</th>
              <th className="text-left py-3 px-4 text-gray-500 font-medium">Name</th>
              <th className="text-left py-3 px-4 text-gray-500 font-medium">Role</th>
              <th className="text-left py-3 px-4 text-gray-500 font-medium">Status</th>
            </tr></thead>
            <tbody>
              {tenant.users.map((u) => (
                <tr key={u.id} className="border-b border-gray-50 dark:border-gray-800/50">
                  <td className="py-3 px-4">{u.email}</td>
                  <td className="py-3 px-4">{u.full_name}</td>
                  <td className="py-3 px-4"><StatusBadge status={u.role} /></td>
                  <td className="py-3 px-4"><StatusBadge status={u.is_active ? 'active' : 'inactive'} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
