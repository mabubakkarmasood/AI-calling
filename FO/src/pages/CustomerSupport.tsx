import { useEffect, useState } from 'react';
import { Link, useOutletContext } from 'react-router-dom';
import { MessageCircle, FileText, Code, Copy, Loader2, Send, Wand2, Bot, Headphones } from 'lucide-react';
import toast from 'react-hot-toast';
import { chatProjectApi, productProjectApi, tenantApi } from '../services/api';
import { handleApiError } from '../utils/limitReached';
import { buildEmbedCodes, EMBED_CODE_TABS, type EmbedCodeSnippets, type EmbedCodeTab } from '../utils/embedCode';
import { EmbedAvatar } from '../components/embed/EmbedAvatar';
import { DEFAULT_EMBED_AVATAR, EMBED_AVATAR_OPTIONS, normalizeEmbedAvatarId, type EmbedAvatarId } from '../components/embed/embedAvatars';
import type { Tenant, ProductProject } from '../types';
import { usePlanFeatures } from '../hooks/usePlanFeatures';
import type { ChatProjectOutletContext } from './chat/ChatProjectLayout';

export default function CustomerSupport() {
  const outlet = useOutletContext<ChatProjectOutletContext | undefined>();
  const project = outlet?.project;
  const { hasFeature } = usePlanFeatures();
  const canSupportAgent = hasFeature('agent_customer_support');
  const [tenant, setTenant] = useState<Tenant | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [embedEnabled, setEmbedEnabled] = useState(false);
  const [embedColor, setEmbedColor] = useState('#6366f1');
  const [embedTemplate, setEmbedTemplate] = useState('template_1');
  const [embedAvatar, setEmbedAvatar] = useState<EmbedAvatarId>(DEFAULT_EMBED_AVATAR);
  const [embedAgentName, setEmbedAgentName] = useState('Support');
  const [generatedCode, setGeneratedCode] = useState<EmbedCodeSnippets | null>(null);
  const [embedCodeTab, setEmbedCodeTab] = useState<EmbedCodeTab>('webComponent');
  const [supportModeEnabled, setSupportModeEnabled] = useState(true);
  const [supportPrompt, setSupportPrompt] = useState('');
  const [savingAiMode, setSavingAiMode] = useState(false);
  const [catalogs, setCatalogs] = useState<ProductProject[]>([]);
  const [linkedCatalogId, setLinkedCatalogId] = useState('');
  const [useProducts, setUseProducts] = useState(false);
  const [savingCatalog, setSavingCatalog] = useState(false);

  useEffect(() => {
    loadSettings();
    if (project && hasFeature('products_catalog')) {
      productProjectApi.list({ page_size: 100 }).then(({ data }) => setCatalogs(data.projects || [])).catch(() => {});
    }
  }, [project?.id]);

  const applyProject = (p: NonNullable<typeof project>) => {
    setEmbedEnabled(p.embed_enabled ?? false);
    setEmbedColor(p.embed_color || '#6366f1');
    setEmbedTemplate(p.embed_template || 'template_1');
    setEmbedAvatar(normalizeEmbedAvatarId(p.embed_avatar));
    setEmbedAgentName(p.agent_name || 'Support');
    setSupportModeEnabled((p.agent_voice_preset || '') === 'customer_support');
    setSupportPrompt(p.agent_system_prompt || '');
    setLinkedCatalogId(p.product_project_id || '');
    setUseProducts(p.use_products_enabled ?? false);
  };

  const loadSettings = async () => {
    try {
      const { data: tenantData } = await tenantApi.getCurrent();
      setTenant(tenantData);
      if (project) {
        const { data: fresh } = await chatProjectApi.get(project.id);
        applyProject(fresh);
      } else {
        setEmbedEnabled(tenantData.embed_enabled ?? false);
        setEmbedColor(tenantData.embed_color || '#6366f1');
        setEmbedTemplate(tenantData.embed_template || 'template_1');
        setEmbedAvatar(normalizeEmbedAvatarId(tenantData.embed_avatar));
        setEmbedAgentName(tenantData.embed_agent_name || 'Support');
        setSupportModeEnabled((tenantData.agent_voice_preset || '') === 'customer_support');
        setSupportPrompt(tenantData.agent_system_prompt || '');
      }
    } catch {
      toast.error('Failed to load settings');
    } finally {
      setLoading(false);
    }
  };

  const handleGenerateCode = () => {
    if (!tenant || !project) {
      toast.error('Open a chat project to generate embed code');
      return;
    }
    const colorHex = embedColor.replace('#', '');
    setGeneratedCode(
      buildEmbedCodes({
        origin: window.location.origin,
        tenantId: tenant.id,
        projectId: project.id,
        colorHex,
        template: embedTemplate,
        agentName: embedAgentName,
        avatar: embedAvatar,
      }),
    );
    toast.success('Embed code generated for this chat project.');
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      if (project) {
        await chatProjectApi.update(project.id, {
          embed_color: embedColor,
          embed_template: embedTemplate,
          embed_avatar: embedAvatar,
          agent_name: embedAgentName,
        });
      } else if (tenant) {
        await tenantApi.update({
          embed_color: embedColor,
          embed_template: embedTemplate,
          embed_avatar: embedAvatar,
          embed_agent_name: embedAgentName,
        });
      }
      toast.success('Embed settings saved');
      loadSettings();
      outlet?.reloadProject?.();
    } catch (err: unknown) {
      handleApiError(err, 'Failed to save');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveAiMode = async () => {
    setSavingAiMode(true);
    try {
      if (supportModeEnabled && !canSupportAgent) {
        toast.error('Customer Support Agent is not included in your package');
        return;
      }
      const update: Record<string, unknown> = {
        agent_system_prompt: supportPrompt.trim() || null,
      };
      if (canSupportAgent && supportModeEnabled) {
        update.agent_voice_preset = 'customer_support';
      }
      if (project) {
        await chatProjectApi.update(project.id, update);
      } else if (tenant) {
        await tenantApi.update(update);
      }
      toast.success('Customer Support AI settings saved');
      loadSettings();
      outlet?.reloadProject?.();
    } catch (err: unknown) {
      handleApiError(err, 'Failed to save AI mode settings');
    } finally {
      setSavingAiMode(false);
    }
  };

  const handleToggleEmbed = async () => {
    setSaving(true);
    try {
      if (project) {
        await chatProjectApi.update(project.id, { embed_enabled: !embedEnabled });
      } else if (tenant) {
        await tenantApi.update({ embed_enabled: !embedEnabled });
      }
      setEmbedEnabled(!embedEnabled);
      toast.success(embedEnabled ? 'Chat support disabled' : 'Chat support enabled');
      loadSettings();
      outlet?.reloadProject?.();
    } catch (err: unknown) {
      handleApiError(err, 'Failed to update');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveCatalogLink = async () => {
    if (!project) return;
    if (useProducts && !linkedCatalogId) {
      toast.error('Select a product catalog first');
      return;
    }
    setSavingCatalog(true);
    try {
      await chatProjectApi.update(project.id, {
        product_project_id: linkedCatalogId || null,
        use_products_enabled: useProducts,
      });
      toast.success('Catalog link saved');
      loadSettings();
      outlet?.reloadProject?.();
    } catch (err) {
      handleApiError(err, 'Failed to save catalog link');
    } finally {
      setSavingCatalog(false);
    }
  };

  const kbLink = project
    ? `/chat/projects/${project.id}/knowledge-base`
    : '/documents';

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <Loader2 className="w-10 h-10 text-primary-500 animate-spin" />
        <p className="text-sm text-gray-400">Loading...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">
            {project ? `${project.company_name} — Support` : 'Customer Support'}
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            {project
              ? 'Configure this project\'s chat widget and AI agent. Data is isolated from other projects.'
              : 'Manage your document-powered support chatbot and embed it on your website. Works alongside calling.'}
          </p>
        </div>
        <button
          onClick={handleSave}
          disabled={saving}
          className="btn-primary flex items-center gap-2 self-start sm:self-center"
        >
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
          {saving ? 'Saving...' : 'Save Embed Settings'}
        </button>
      </div>

      {/* Customer Support AI Mode */}
      <div className="card border-2 border-indigo-200 dark:border-indigo-800 bg-indigo-50/30 dark:bg-indigo-900/20">
        <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4 mb-4">
          <div className="flex items-start gap-3">
            <div className="flex items-center justify-center w-12 h-12 rounded-xl bg-indigo-100 dark:bg-indigo-900/40 shrink-0">
              <Headphones className="w-6 h-6 text-indigo-600 dark:text-indigo-400" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-gray-900 dark:text-white">Customer Support AI Mode</h3>
              <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
                Tune the support AI preset and custom instructions used by your embed chat widget.
              </p>
            </div>
          </div>
          <button
            onClick={handleSaveAiMode}
            disabled={savingAiMode}
            className="btn-primary flex items-center gap-2 self-start shrink-0"
          >
            {savingAiMode ? <Loader2 className="w-4 h-4 animate-spin" /> : <Bot className="w-4 h-4" />}
            {savingAiMode ? 'Saving...' : 'Save AI Mode'}
          </button>
        </div>

        <div className="space-y-4">
          <div className="flex items-center justify-between gap-4 p-3 rounded-lg bg-white/60 dark:bg-gray-900/40">
            <div>
              <p className="text-sm font-medium text-gray-900 dark:text-white">Use Customer Support preset</p>
              <p className="text-xs text-gray-500 dark:text-gray-400">
                Applies the patient, knowledge-base-focused support voice style.
              </p>
            </div>
            <button
              type="button"
              role="switch"
              aria-checked={supportModeEnabled}
              onClick={() => setSupportModeEnabled((v) => !v)}
              className={`relative inline-flex h-7 w-12 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2 ${
                supportModeEnabled ? 'bg-indigo-600' : 'bg-gray-200 dark:bg-gray-600'
              }`}
            >
              <span
                className={`pointer-events-none inline-block h-6 w-6 transform rounded-full bg-white shadow ring-0 transition ${
                  supportModeEnabled ? 'translate-x-5' : 'translate-x-1'
                }`}
              />
            </button>
          </div>

          <div>
            <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">
              Support AI instructions (optional)
            </label>
            <p className="text-xs text-gray-500 dark:text-gray-400 mb-2">
              Custom system prompt for the embed chatbot. Leave blank to use the default support behavior.
            </p>
            <textarea
              value={supportPrompt}
              onChange={(e) => setSupportPrompt(e.target.value)}
              className="input-field font-mono text-sm"
              rows={5}
              placeholder="You are a helpful support agent for [Company]. Answer only from the knowledge base. Escalate billing issues to..."
            />
          </div>
        </div>
      </div>

      {/* Enable/disable chat support toggle */}
      <div className="card border-2 border-primary-200 dark:border-primary-800 bg-primary-50/30 dark:bg-primary-900/20">
        <div className="flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="flex items-center justify-center w-12 h-12 rounded-xl bg-primary-100 dark:bg-primary-900/40">
              <MessageCircle className="w-6 h-6 text-primary-600 dark:text-primary-400" />
            </div>
            <div>
              <h3 className="text-base font-semibold text-gray-900 dark:text-white">Chat Support</h3>
              <p className="text-sm text-gray-500 dark:text-gray-400">
                {embedEnabled ? 'Embed is live. Visitors can chat on your website.' : 'Turn on to enable the embed widget alongside your calling agent.'}
              </p>
            </div>
          </div>
          <button
            type="button"
            role="switch"
            aria-checked={embedEnabled}
            onClick={handleToggleEmbed}
            disabled={saving}
            className={`relative inline-flex h-7 w-12 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors focus:outline-none focus:ring-2 focus:ring-primary-500 focus:ring-offset-2 disabled:opacity-50 ${
              embedEnabled ? 'bg-primary-600' : 'bg-gray-200 dark:bg-gray-600'
            }`}
          >
            <span
              className={`pointer-events-none inline-block h-6 w-6 transform rounded-full bg-white shadow ring-0 transition ${
                embedEnabled ? 'translate-x-5' : 'translate-x-1'
              }`}
            />
          </button>
        </div>
      </div>

      {project && hasFeature('products_catalog') && (
        <div className="card border-2 border-emerald-200 dark:border-emerald-800 bg-emerald-50/20 dark:bg-emerald-900/10">
          <h3 className="text-base font-semibold text-gray-900 dark:text-white mb-2">Product catalog access</h3>
          <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
            Link a product store so this chat agent can answer product and order questions.{' '}
            <Link to="/chat/catalogs" className="text-primary-600 hover:underline">Manage catalogs</Link>
          </p>
          <div className="grid gap-4 sm:grid-cols-2 mb-4">
            <div>
              <label className="block text-sm font-medium mb-1">Linked catalog</label>
              <select
                className="input-field"
                value={linkedCatalogId}
                onChange={(e) => setLinkedCatalogId(e.target.value)}
              >
                <option value="">None</option>
                {catalogs.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
            <div className="flex items-center justify-between p-3 rounded-lg bg-white/60 dark:bg-gray-900/40">
              <span className="text-sm font-medium">Allow chat to use products</span>
              <button
                type="button"
                role="switch"
                aria-checked={useProducts}
                onClick={() => setUseProducts((v) => !v)}
                className={`relative inline-flex h-7 w-12 rounded-full transition-colors ${useProducts ? 'bg-emerald-600' : 'bg-gray-300 dark:bg-gray-600'}`}
              >
                <span className={`inline-block h-6 w-6 transform rounded-full bg-white shadow transition ${useProducts ? 'translate-x-5' : 'translate-x-1'}`} />
              </button>
            </div>
          </div>
          <button type="button" onClick={handleSaveCatalogLink} disabled={savingCatalog} className="btn-primary">
            {savingCatalog ? 'Saving...' : 'Save catalog link'}
          </button>
        </div>
      )}

      {/* Quick link to Knowledge Base */}
      <Link
        to={kbLink}
        className="card hover:border-primary-300 dark:hover:border-primary-600 transition-colors group flex items-center gap-3 w-fit"
      >
        <div className="flex items-center justify-center w-10 h-10 bg-primary-100 dark:bg-primary-900/40 rounded-lg group-hover:bg-primary-200/60 dark:group-hover:bg-primary-800/40 transition-colors">
          <FileText className="w-5 h-5 text-primary-600 dark:text-primary-400" />
        </div>
        <div>
          <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Knowledge Base</h3>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {project ? 'Upload documents for this project only' : 'Upload documents for the chatbot (Chat Support section)'}
          </p>
        </div>
      </Link>

      {/* Embed configuration */}
      {tenant && (
        <div className="card border-2 border-primary-200 dark:border-primary-800 bg-primary-50/30 dark:bg-primary-900/20">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-1 flex items-center gap-2">
            <MessageCircle className="w-5 h-5 text-primary-600" />
            Embed Chatbot on Your Website
          </h3>
          <p className="text-sm text-gray-500 dark:text-gray-400 mb-6">
            Customize and embed your document-powered support chatbot. Upload documents in{' '}
            <Link to={kbLink} className="text-primary-600 hover:underline">Knowledge Base</Link> first.
          </p>

          <div className="space-y-6">
            {/* Color */}
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Widget Color</label>
              <div className="flex items-center gap-3">
                <input
                  type="color"
                  value={embedColor}
                  onChange={(e) => { setEmbedColor(e.target.value); setGeneratedCode(null); }}
                  className="w-12 h-12 rounded-lg cursor-pointer border-2 border-gray-300 dark:border-gray-600"
                />
                <input
                  type="text"
                  value={embedColor}
                  onChange={(e) => { setEmbedColor(e.target.value); setGeneratedCode(null); }}
                  className="input-field w-28 font-mono text-sm"
                />
              </div>
            </div>

            {/* Agent Name */}
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Agent Name (shown in chat header)</label>
              <input
                type="text"
                value={embedAgentName}
                onChange={(e) => { setEmbedAgentName(e.target.value); setGeneratedCode(null); }}
                className="input-field"
                placeholder="e.g. Support, Help Bot, Sarah"
              />
            </div>

            {/* Avatar picker */}
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Widget Avatar</label>
              <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                Choose an animated robot for the floating bubble. Visitors click it to open chat.
              </p>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
                {EMBED_AVATAR_OPTIONS.map((a) => (
                  <button
                    key={a.id}
                    type="button"
                    onClick={() => { setEmbedAvatar(a.id); setGeneratedCode(null); }}
                    className={`p-3 rounded-xl border-2 text-left transition-all ${
                      embedAvatar === a.id
                        ? 'border-primary-500 bg-primary-50 dark:bg-primary-900/30 ring-2 ring-primary-200 dark:ring-primary-700'
                        : 'border-gray-200 dark:border-gray-600 hover:border-gray-300 dark:hover:border-gray-500'
                    }`}
                  >
                    <div className="flex items-center justify-center h-32 rounded-lg bg-transparent mb-2">
                      <EmbedAvatar id={a.id} size={80} />
                    </div>
                    <p className="text-sm font-medium text-gray-900 dark:text-white">{a.name}</p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">{a.description}</p>
                  </button>
                ))}
              </div>
            </div>

            {/* 6 Templates with distinct designs */}
            <div>
              <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Widget Template</label>
              <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">Each template has a unique look. Change the color above to see it update.</p>
              <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
                {[
                  { id: 'template_1', name: 'Minimal', desc: 'Clean, simple chat', container: 'rounded-xl shadow-lg', bubbleBot: 'rounded-lg', bubbleUser: 'rounded-lg', input: 'rounded-lg', send: 'rounded-lg', pad: 'p-1.5', gap: 'space-y-1' },
                  { id: 'template_2', name: 'Bubble', desc: 'Pill-shaped bubbles', container: 'rounded-3xl shadow-xl overflow-hidden', bubbleBot: 'rounded-2xl rounded-bl-sm', bubbleUser: 'rounded-2xl rounded-br-sm', input: 'rounded-full', send: 'rounded-full', pad: 'p-1.5', gap: 'space-y-1' },
                  { id: 'template_3', name: 'Compact', desc: 'Space-saving', container: 'rounded-lg shadow', bubbleBot: 'rounded-md', bubbleUser: 'rounded-md', input: 'rounded-md', send: 'rounded-md', pad: 'p-1', gap: 'space-y-0.5' },
                  { id: 'template_4', name: 'Floating', desc: 'Card with shadow', container: 'rounded-2xl shadow-2xl', bubbleBot: 'rounded-xl', bubbleUser: 'rounded-xl', input: 'rounded-xl', send: 'rounded-xl', pad: 'p-1.5', gap: 'space-y-1' },
                  { id: 'template_5', name: 'Side Panel', desc: 'Wide layout', container: 'rounded-none shadow-lg min-w-full', bubbleBot: 'rounded-lg', bubbleUser: 'rounded-lg', input: 'rounded-lg', send: 'rounded-lg', pad: 'p-1.5', gap: 'space-y-1' },
                  { id: 'template_6', name: 'Full Width', desc: 'Maximum space', container: 'rounded-none shadow-lg w-full', bubbleBot: 'rounded-lg', bubbleUser: 'rounded-lg', input: 'rounded-lg', send: 'rounded-lg', pad: 'p-1.5', gap: 'space-y-1' },
                ].map((t) => (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => { setEmbedTemplate(t.id); setGeneratedCode(null); }}
                    className={`p-3 rounded-xl border-2 text-left transition-all overflow-hidden ${
                      embedTemplate === t.id
                        ? 'border-primary-500 bg-primary-50 dark:bg-primary-900/30 ring-2 ring-primary-200 dark:ring-primary-700'
                        : 'border-gray-200 dark:border-gray-600 hover:border-gray-300 dark:hover:border-gray-500'
                    }`}
                  >
                    {/* Template-specific preview */}
                    <div
                      className={`flex flex-col h-36 overflow-hidden bg-white dark:bg-gray-900 border border-gray-200 dark:border-gray-700 ${t.container}`}
                    >
                      <div className="px-2 py-1.5 text-white flex-shrink-0" style={{ backgroundColor: embedColor }}>
                        <p className="text-[10px] font-semibold leading-tight flex items-center gap-1">
                          <MessageCircle className="w-2.5 h-2.5" />
                          {embedAgentName || 'Support'} Chat
                        </p>
                        <p className="text-[8px] opacity-90">Ask about our products</p>
                      </div>
                      <div className={`flex-1 overflow-hidden min-h-0 ${t.pad} ${t.gap}`}>
                        <div className="flex justify-start">
                          <div className={`max-w-[75%] px-2 py-1 text-[8px] bg-gray-100 dark:bg-gray-700 text-gray-800 dark:text-gray-200 ${t.bubbleBot}`}>
                            Hello! How are you doing?
                          </div>
                        </div>
                        <div className="flex justify-end">
                          <div className={`max-w-[75%] px-2 py-1 text-[8px] text-white ${t.bubbleUser}`} style={{ backgroundColor: embedColor }}>
                            I have a question
                          </div>
                        </div>
                      </div>
                      <div className="p-1.5 border-t border-gray-200 dark:border-gray-700 flex gap-1 flex-shrink-0">
                        <div className={`flex-1 h-5 bg-gray-100 dark:bg-gray-800 ${t.input}`} />
                        <div className={`w-6 h-5 flex items-center justify-center text-white ${t.send}`} style={{ backgroundColor: embedColor }}>
                          <Send className="w-2.5 h-2.5" />
                        </div>
                      </div>
                    </div>
                    <p className="text-sm font-medium text-gray-900 dark:text-white mt-2">{t.name}</p>
                    <p className="text-xs text-gray-500 dark:text-gray-400">{t.desc}</p>
                  </button>
                ))}
              </div>
            </div>

            {/* Generate Code */}
            <div>
              <h4 className="text-sm font-semibold text-gray-900 dark:text-white mb-2 flex items-center gap-2">
                <Code className="w-4 h-4" />
                Embed Code
              </h4>
              <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                {project
                  ? 'Generate code for WordPress, Shopify (Liquid), iframe, or floating widget. Each snippet includes your project ID for full isolation.'
                  : 'Open a chat project to generate embed code tied to that agent.'}
              </p>
              {project?.company_domain && (
                <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                  Domain: <code className="bg-gray-200 dark:bg-gray-700 px-1 rounded">{project.company_domain}</code>
                </p>
              )}
              <button
                type="button"
                onClick={handleGenerateCode}
                disabled={!project}
                className="btn-primary flex items-center gap-2 disabled:opacity-50"
              >
                <Wand2 className="w-4 h-4" />
                Generate Code
              </button>
            </div>

            {generatedCode && (
              <div className="space-y-3">
                <div className="flex flex-wrap gap-2">
                  {EMBED_CODE_TABS.map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setEmbedCodeTab(tab.id)}
                      className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors ${
                        embedCodeTab === tab.id
                          ? 'border-primary-500 bg-primary-50 text-primary-700 dark:bg-primary-900/30 dark:text-primary-300'
                          : 'border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-400 hover:border-gray-300'
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  {EMBED_CODE_TABS.find((t) => t.id === embedCodeTab)?.hint}
                </p>
                <p className="text-xs text-gray-500 dark:text-gray-400">
                  Account: <code className="bg-gray-200 dark:bg-gray-700 px-1 rounded">{tenant.id}</code>
                  {' · '}Project: <code className="bg-gray-200 dark:bg-gray-700 px-1 rounded">{project?.id}</code>
                  {' · '}Agent: {embedAgentName} · Color: {embedColor} · Template: {embedTemplate} · Avatar: {embedAvatar}
                </p>
                <div className="relative">
                  <pre className="p-3 pr-12 text-xs bg-gray-900 text-gray-100 rounded-lg overflow-x-auto font-mono whitespace-pre-wrap">
                    {generatedCode[embedCodeTab]}
                  </pre>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard.writeText(generatedCode[embedCodeTab]);
                      toast.success(`${EMBED_CODE_TABS.find((t) => t.id === embedCodeTab)?.label} code copied`);
                    }}
                    className="absolute top-2 right-2 p-1.5 rounded bg-gray-700 hover:bg-gray-600 text-white"
                    title="Copy"
                  >
                    <Copy className="w-3.5 h-3.5" />
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
