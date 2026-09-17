import { useEffect, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Building2, Users, Phone, PhoneIncoming, FileText, Link2, Zap, Shield, MessageCircle, Package, CheckCircle, Copy } from 'lucide-react';
import { adminApi } from '../../services/api';
import StatusBadge from '../../components/admin/StatusBadge';
import StatCard from '../../components/admin/StatCard';
import toast from 'react-hot-toast';
import { useAdminPlanNames } from '../../hooks/useAdminPlanNames';
import type { BuilderLineSnap, CurrentUsageRow } from './adminPlanUsageHelpers';
import {
  catalogLabel,
  mergeBuilderLinesForDisplay,
  limitUsedMetrics,
  packageIdFromDetail,
  FeatureLimitBar,
  limitBarValues,
} from './adminPlanUsageHelpers';
import AdminChatTokenPanel from './AdminChatTokenPanel';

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
  plan: {
    id?: string | null;
    slug?: string;
    name: string;
    price_monthly?: number;
    max_calls_per_month: number;
    max_documents: number;
    features: string[];
    feature_limits?: Record<string, { value: number; unit: string }>;
    builder_line_items?: BuilderLineSnap[];
  };
  purchased?: {
    snapshot: Record<string, unknown> | null;
    builder_line_items: BuilderLineSnap[];
    feature_limits: Record<string, { value: number; unit: string }>;
    billing_period_months?: number;
  };
  current_usage?: CurrentUsageRow;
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

  const purchasedLines = Array.isArray(tenant.purchased?.builder_line_items) ? tenant.purchased!.builder_line_items : [];
  const featureLimitsSnap =
    tenant.purchased?.feature_limits && typeof tenant.purchased.feature_limits === 'object' ? tenant.purchased.feature_limits : {};
  const planLimits = tenant.plan.feature_limits && typeof tenant.plan.feature_limits === 'object' ? tenant.plan.feature_limits : {};
  const featureLimitsMerged = { ...planLimits, ...featureLimitsSnap };
  const purchasedLinesMerged = mergeBuilderLinesForDisplay(purchasedLines, tenant.plan.builder_line_items || []);
  const packageIdStr = packageIdFromDetail(tenant.purchased, tenant.plan.id);
  const planCap = { max_calls_per_month: tenant.plan.max_calls_per_month, max_documents: tenant.plan.max_documents };
  const currentUsageRow: CurrentUsageRow = tenant.current_usage ?? {
    month: new Date().toISOString().slice(0, 7),
    calls_used: tenant.usage.calls_this_month,
    calls_limit: tenant.plan.max_calls_per_month,
    calls_remaining: Math.max(tenant.plan.max_calls_per_month - tenant.usage.calls_this_month, 0),
    documents_used: tenant.usage.documents_this_month,
    documents_limit: tenant.plan.max_documents,
    documents_remaining: Math.max(tenant.plan.max_documents - tenant.usage.documents_this_month, 0),
    tokens_used: tenant.usage.tokens_this_month,
  };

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
        <div className="space-y-6">
          {purchasedLinesMerged.length > 0 && (
            <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white dark:bg-gray-800/50 shadow-md shadow-slate-200/30 dark:shadow-none overflow-hidden">
              <div className="border-b border-gray-100 dark:border-gray-700/80 px-6 py-4 bg-slate-50/50 dark:bg-gray-900/30">
                <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Purchased package (line items)</h3>
                <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">What they bought: cost, sell price, and per-line limit</p>
              </div>
              <div className="overflow-x-auto px-2 pb-2">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-[10px] font-semibold uppercase tracking-wide text-gray-400 dark:text-gray-500">
                      <th className="py-3 pl-4 pr-3">Property</th>
                      <th className="py-3 pr-3">Mode</th>
                      <th className="py-3 pr-3 text-right">Cost</th>
                      <th className="py-3 pr-3 text-right">Sell</th>
                      <th className="py-3 pr-4 text-right">Limit</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-100 dark:divide-gray-700/60">
                    {purchasedLinesMerged.map((li) => (
                      <tr key={li.feature_key} className="hover:bg-gray-50/80 dark:hover:bg-gray-800/40 transition-colors">
                        <td className="py-3 pl-4 pr-3 font-medium text-gray-900 dark:text-gray-100">{li.label || catalogLabel(li.feature_key)}</td>
                        <td className="py-3 pr-3 font-mono text-xs text-gray-600 dark:text-gray-400">{li.price_unit || '—'}</td>
                        <td className="py-3 pr-3 text-right font-mono tabular-nums text-gray-700 dark:text-gray-300">${Number(li.line_price ?? 0).toFixed(2)}</td>
                        <td className="py-3 pr-3 text-right font-mono tabular-nums text-emerald-700 dark:text-emerald-400">${Number(li.sell_price ?? li.line_price ?? 0).toFixed(2)}</td>
                        <td className="py-3 pr-4 text-right font-mono tabular-nums">{(li.data_limit != null && li.data_limit > 0) ? li.data_limit : '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          <div className="rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-gradient-to-b from-white via-white to-slate-50/70 dark:from-gray-800 dark:via-gray-800 dark:to-gray-900/40 shadow-md shadow-slate-200/40 dark:shadow-none overflow-hidden">
            <div className="border-b border-gray-100 dark:border-gray-700/80 bg-gradient-to-r from-violet-500/[0.06] via-transparent to-emerald-500/[0.04] px-6 py-5">
              <div className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
                <div className="flex items-start gap-4 min-w-0">
                  <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-gradient-to-br from-violet-500 to-indigo-600 text-white shadow-lg shadow-violet-500/25 ring-4 ring-white dark:ring-gray-800">
                    <Package className="w-7 h-7" strokeWidth={1.75} />
                  </div>
                  <div className="min-w-0">
                    <p className="text-xs font-semibold uppercase tracking-wider text-violet-600/90 dark:text-violet-300/90">Current package</p>
                    <h3 className="mt-0.5 text-2xl font-bold tracking-tight text-gray-900 dark:text-white capitalize">{tenant.plan.name}</h3>
                    <p className="mt-1 flex flex-wrap items-baseline gap-x-1">
                      <span className="text-3xl font-bold tabular-nums text-emerald-600 dark:text-emerald-400">${Number(tenant.plan.price_monthly ?? 0).toFixed(2)}</span>
                      <span className="text-sm font-medium text-gray-400 dark:text-gray-500">/ billing period</span>
                    </p>
                  </div>
                </div>
                {packageIdStr ? (
                  <div className="flex flex-col gap-1.5 sm:items-end sm:text-right w-full sm:max-w-[min(100%,20rem)]">
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-gray-400">Package ID</span>
                    <button
                      type="button"
                      title={packageIdStr}
                      onClick={() => {
                        navigator.clipboard.writeText(packageIdStr).then(() => toast.success('Package ID copied'));
                      }}
                      className="group flex w-full sm:w-auto items-center justify-between gap-2 rounded-xl border border-gray-200/90 bg-gray-50/90 px-3 py-2 text-left font-mono text-[11px] text-gray-800 shadow-sm transition hover:border-emerald-300 hover:bg-emerald-50/50 dark:border-gray-600 dark:bg-gray-900/50 dark:text-gray-100 dark:hover:border-emerald-600 dark:hover:bg-emerald-950/30"
                    >
                      <span className="truncate">
                        {packageIdStr.length > 28 ? `${packageIdStr.slice(0, 10)}…${packageIdStr.slice(-8)}` : packageIdStr}
                      </span>
                      <Copy className="h-3.5 w-3.5 shrink-0 text-gray-400 transition group-hover:text-emerald-600 dark:group-hover:text-emerald-400" />
                    </button>
                  </div>
                ) : null}
              </div>
            </div>

            <div className="p-6 pt-5 border-b border-gray-100 dark:border-gray-700/80">
              <h4 className="text-sm font-semibold text-gray-900 dark:text-white mb-3">Monthly totals (plan caps)</h4>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-sm">
                <div className="rounded-xl border border-gray-200/70 dark:border-gray-700/80 bg-gray-50/50 dark:bg-gray-900/30 px-4 py-3">
                  <p className="text-[10px] font-semibold uppercase text-gray-400">Calls</p>
                  <p className="mt-1 font-mono tabular-nums text-gray-900 dark:text-white">
                    {currentUsageRow.calls_used.toLocaleString()} / {tenant.plan.max_calls_per_month || '—'}
                  </p>
                  <p className="text-xs text-emerald-600 dark:text-emerald-400 mt-0.5">{currentUsageRow.calls_remaining.toLocaleString()} remaining</p>
                </div>
                <div className="rounded-xl border border-gray-200/70 dark:border-gray-700/80 bg-gray-50/50 dark:bg-gray-900/30 px-4 py-3">
                  <p className="text-[10px] font-semibold uppercase text-gray-400">Documents</p>
                  <p className="mt-1 font-mono tabular-nums text-gray-900 dark:text-white">
                    {currentUsageRow.documents_used.toLocaleString()} / {tenant.plan.max_documents || '—'}
                  </p>
                  <p className="text-xs text-emerald-600 dark:text-emerald-400 mt-0.5">{currentUsageRow.documents_remaining.toLocaleString()} remaining</p>
                </div>
                <div className="rounded-xl border border-gray-200/70 dark:border-gray-700/80 bg-gray-50/50 dark:bg-gray-900/30 px-4 py-3">
                  <p className="text-[10px] font-semibold uppercase text-gray-400">Tokens (month)</p>
                  <p className="mt-1 font-mono tabular-nums text-gray-900 dark:text-white">{currentUsageRow.tokens_used.toLocaleString()}</p>
                </div>
              </div>
            </div>

            <AdminChatTokenPanel tenantId={tenant.id} />

            {tenant.plan.features.length > 0 && (
              <div className="p-6 pt-5">
                <div className="mb-4 flex flex-wrap items-end justify-between gap-2">
                  <div>
                    <h4 className="text-sm font-semibold text-gray-900 dark:text-white">Features &amp; usage</h4>
                    <p className="text-xs text-gray-500 dark:text-gray-400">Billing month {currentUsageRow.month}</p>
                  </div>
                </div>

                <div className="overflow-hidden rounded-xl border border-gray-200/70 dark:border-gray-700/80 bg-gray-50/50 dark:bg-gray-900/20 divide-y divide-gray-200/70 dark:divide-gray-700/80">
                  {tenant.plan.features.map((f, i) => {
                    const metrics = limitUsedMetrics(
                      f,
                      featureLimitsMerged,
                      purchasedLinesMerged,
                      currentUsageRow,
                      planCap,
                    );
                    const { limit, used, remaining } = metrics;
                    const barVals = limitBarValues(metrics);
                    const showBar = barVals != null;
                    const limitEmpty = limit === '—';
                    const usedEmpty = used === '—';
                    const remEmpty = remaining === '—';
                    return (
                      <div
                        key={`${f}-${i}`}
                        className="flex flex-col gap-4 bg-white/80 dark:bg-gray-800/40 px-4 py-4 sm:flex-row sm:items-start sm:justify-between sm:gap-6"
                      >
                        <div className="flex gap-3 min-w-0">
                          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-500/12 text-emerald-600 dark:text-emerald-400 ring-1 ring-emerald-500/15">
                            <CheckCircle className="h-4 w-4" strokeWidth={2.25} />
                          </div>
                          <p className="font-medium leading-snug text-gray-900 dark:text-gray-100 pt-0.5">{catalogLabel(f)}</p>
                        </div>

                        <div className="flex w-full flex-col gap-2 sm:w-auto sm:min-w-[280px] sm:max-w-[420px] sm:items-end">
                          <div className="grid w-full grid-cols-1 gap-2 sm:grid-cols-3 sm:max-w-xl">
                            <div className="rounded-lg bg-slate-50/90 px-3 py-2 text-center dark:bg-gray-900/50 ring-1 ring-slate-200/60 dark:ring-gray-600/50">
                              <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400 dark:text-gray-500">Limit</p>
                              <p className="mt-0.5 font-mono text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                                {limitEmpty ? <span className="font-normal italic text-gray-400 dark:text-gray-500">Not set</span> : limit}
                              </p>
                            </div>
                            <div className="rounded-lg bg-slate-50/90 px-3 py-2 text-center dark:bg-gray-900/50 ring-1 ring-slate-200/60 dark:ring-gray-600/50">
                              <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400 dark:text-gray-500">Spent</p>
                              <p className="mt-0.5 font-mono text-sm font-semibold tabular-nums text-gray-900 dark:text-gray-50">
                                {usedEmpty ? <span className="font-normal text-gray-400 dark:text-gray-500">—</span> : used}
                              </p>
                            </div>
                            <div className="rounded-lg bg-slate-50/90 px-3 py-2 text-center dark:bg-gray-900/50 ring-1 ring-slate-200/60 dark:ring-gray-600/50">
                              <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-400 dark:text-gray-500">Remaining</p>
                              <p className="mt-0.5 font-mono text-sm font-semibold tabular-nums text-emerald-700 dark:text-emerald-400">
                                {remEmpty ? <span className="font-normal text-gray-400 dark:text-gray-500">—</span> : remaining}
                              </p>
                            </div>
                          </div>
                          {showBar && barVals ? <FeatureLimitBar used={barVals.used} limit={barVals.limit} /> : null}
                        </div>
                      </div>
                    );
                  })}
                </div>

                <p className="mt-4 text-center text-[11px] leading-relaxed text-gray-400 dark:text-gray-500">
                  “Spent” is this month’s tenant total where the unit matches the feature (calls, documents, tokens, imports).
                </p>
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
