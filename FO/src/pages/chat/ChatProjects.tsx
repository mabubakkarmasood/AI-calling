import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Plus, MessageCircle, Loader2, Search, Bot, FileText, AlertTriangle, LayoutGrid, Pause, Play, Table2 } from 'lucide-react';
import toast from 'react-hot-toast';
import { chatProjectApi } from '../../services/api';
import { handleApiError } from '../../utils/limitReached';
import { cn, formatDate } from '../../lib/utils';
import type { ChatProject } from '../../types';
import ChatTokenHub from './ChatTokenHub';
import ChatTokenModal from './ChatTokenModal';
import ChatProjectTokenLedgerModal from './ChatProjectTokenLedgerModal';

type TokenModalMode = 'allocate' | 'deallocate' | 'usage' | null;

export default function ChatProjects() {
  const navigate = useNavigate();
  const [projects, setProjects] = useState<ChatProject[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [creating, setCreating] = useState(false);
  const [tokenRefresh, setTokenRefresh] = useState(0);
  const [tokenModal, setTokenModal] = useState<TokenModalMode>(null);
  const [ledgerProject, setLedgerProject] = useState<ChatProject | null>(null);
  const [togglingChatId, setTogglingChatId] = useState<string | null>(null);
  const [form, setForm] = useState({
    company_name: '',
    company_description: '',
    agent_name: 'Support',
    company_domain: '',
    agent_system_prompt: '',
  });

  useEffect(() => {
    loadProjects();
  }, [search]);

  const loadProjects = async () => {
    try {
      const { data } = await chatProjectApi.list({ search: search || undefined, page_size: 100 });
      setProjects(data.projects || []);
    } catch {
      toast.error('Failed to load chat projects');
    } finally {
      setLoading(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.company_name.trim()) {
      toast.error('Company name is required');
      return;
    }
    if (!form.company_domain.trim()) {
      toast.error('Company domain is required');
      return;
    }
    if (!form.agent_system_prompt.trim() || form.agent_system_prompt.trim().length < 10) {
      toast.error('Agent prompt is required (at least 10 characters)');
      return;
    }
    setCreating(true);
    try {
      const { data } = await chatProjectApi.create({
        company_name: form.company_name.trim(),
        company_description: form.company_description.trim() || undefined,
        agent_name: form.agent_name.trim() || 'Support',
        company_domain: form.company_domain.trim(),
        agent_system_prompt: form.agent_system_prompt.trim(),
      });
      toast.success('Chat project created');
      setShowCreate(false);
      setForm({ company_name: '', company_description: '', agent_name: 'Support', company_domain: '', agent_system_prompt: '' });
      navigate(`/chat/projects/${data.id}`);
    } catch (err) {
      handleApiError(err, 'Failed to create project');
    } finally {
      setCreating(false);
    }
  };

  const isManuallyStopped = (p: ChatProject) => p.embed_enabled === false;
  const isChatInactive = (p: ChatProject) => Boolean(p.is_token_stopped) || isManuallyStopped(p);

  const handleToggleChat = async (project: ChatProject, enable: boolean) => {
    if (enable && project.is_token_stopped) {
      toast.error('Allocate tokens to this project before starting chat.');
      return;
    }
    setTogglingChatId(project.id);
    try {
      await chatProjectApi.update(project.id, {
        embed_enabled: enable,
        ...(enable ? {} : { whatsapp_enabled: false }),
      });
      setProjects((prev) =>
        prev.map((p) =>
          p.id === project.id
            ? { ...p, embed_enabled: enable, whatsapp_enabled: enable ? p.whatsapp_enabled : false }
            : p,
        ),
      );
      toast.success(enable ? `"${project.company_name}" chat is live` : `"${project.company_name}" chat stopped`);
    } catch (err) {
      handleApiError(err, enable ? 'Failed to start chat' : 'Failed to stop chat');
    } finally {
      setTogglingChatId(null);
    }
  };

  const stoppedCount = projects.filter(isChatInactive).length;

  return (
    <div className="w-full min-w-0 space-y-6 sm:space-y-8">
      {/* Sub-nav tabs */}
      <div className="flex flex-wrap gap-2 p-1 rounded-xl bg-gray-100/80 dark:bg-gray-800/60 w-fit">
        <Link
          to="/chat"
          className="px-4 py-2 rounded-lg text-sm font-medium bg-white dark:bg-gray-700 text-primary-700 dark:text-primary-300 shadow-sm"
        >
          Chat Agents
        </Link>
        <Link
          to="/chat/catalogs"
          className="px-4 py-2 rounded-lg text-sm font-medium text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-white transition-colors"
        >
          Product Catalogs
        </Link>
      </div>

      {/* Page header */}
      <div className="flex flex-col sm:flex-row sm:items-start sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold text-gray-900 dark:text-white tracking-tight">Chat Projects</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1.5 max-w-xl">
            Create a separate support agent and knowledge base for each client or brand.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setShowCreate(true)}
          className="btn-primary flex items-center gap-2 self-start shadow-md shadow-primary-500/15 px-5 py-2.5"
        >
          <Plus className="w-4 h-4" />
          Create project
        </button>
      </div>

      <ChatTokenHub
        refreshKey={tokenRefresh}
        onOpenAllocate={() => setTokenModal('allocate')}
        onOpenDeallocate={() => setTokenModal('deallocate')}
        onOpenUsage={() => setTokenModal('usage')}
        onRefresh={loadProjects}
      />

      {/* Projects section */}
      <section className="space-y-4">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="flex items-center gap-2">
            <LayoutGrid className="w-5 h-5 text-gray-400" />
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Your projects</h2>
            {!loading && (
              <span className="text-xs font-medium text-gray-500 dark:text-gray-400 bg-gray-100 dark:bg-gray-800 px-2 py-0.5 rounded-full tabular-nums">
                {projects.length}
                {stoppedCount > 0 && (
                  <span className="text-red-600 dark:text-red-400 ml-1">· {stoppedCount} stopped</span>
                )}
              </span>
            )}
          </div>
          <div className="relative w-full sm:w-72">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400 pointer-events-none" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search projects..."
              className="input-field pl-10 w-full"
            />
          </div>
        </div>

        {loading ? (
          <div className="flex flex-col items-center justify-center h-56 gap-3 rounded-2xl border border-gray-200/80 dark:border-gray-700/80 bg-white/50 dark:bg-gray-900/30">
            <Loader2 className="w-10 h-10 text-primary-500 animate-spin" />
            <p className="text-sm text-gray-400">Loading projects...</p>
          </div>
        ) : projects.length === 0 ? (
          <div className="rounded-2xl border-2 border-dashed border-gray-200 dark:border-gray-700 flex flex-col items-center justify-center py-16 px-6 text-center bg-gray-50/50 dark:bg-gray-900/20">
            <div className="w-16 h-16 rounded-2xl bg-gradient-to-br from-primary-100 to-indigo-100 dark:from-primary-900/50 dark:to-indigo-900/40 flex items-center justify-center mb-5 shadow-inner">
              <MessageCircle className="w-8 h-8 text-primary-600 dark:text-primary-400" />
            </div>
            <h2 className="text-xl font-semibold text-gray-900 dark:text-white">No chat projects yet</h2>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-2 max-w-md leading-relaxed">
              Add your first client project — each gets its own agent, knowledge base, and embed widget.
            </p>
            <button type="button" onClick={() => setShowCreate(true)} className="btn-primary mt-6 flex items-center gap-2 px-6">
              <Plus className="w-4 h-4" />
              Create first project
            </button>
          </div>
        ) : (
          <div className="grid gap-4 grid-cols-[repeat(auto-fill,minmax(min(100%,260px),1fr))]">
            {projects.map((project) => {
              const manuallyStopped = isManuallyStopped(project);
              const tokenStopped = Boolean(project.is_token_stopped);
              const chatRunning = project.embed_enabled !== false && !tokenStopped;

              return (
              <div
                key={project.id}
                className={cn(
                  'group rounded-2xl border bg-white dark:bg-gray-900/60 p-5 min-h-[168px] flex flex-col transition-all duration-200',
                  'hover:shadow-lg hover:shadow-primary-500/5',
                  tokenStopped
                    ? 'border-red-300/80 dark:border-red-800/60 bg-red-50/40 dark:bg-red-950/15'
                    : manuallyStopped
                      ? 'border-amber-300/80 dark:border-amber-800/60 bg-amber-50/30 dark:bg-amber-950/15'
                      : 'border-gray-200/90 dark:border-gray-700/80 hover:border-primary-300 dark:hover:border-primary-700',
                )}
              >
                <button
                  type="button"
                  onClick={() => navigate(`/chat/projects/${project.id}`)}
                  className="text-left flex-1 flex flex-col min-w-0 w-full hover:-translate-y-0.5 transition-transform"
                >
                <div className="flex items-start gap-3 mb-3">
                  <div
                    className={cn(
                      'w-11 h-11 rounded-xl flex items-center justify-center shrink-0 transition-transform group-hover:scale-105',
                      tokenStopped
                        ? 'bg-red-100 dark:bg-red-900/50'
                        : manuallyStopped
                          ? 'bg-amber-100 dark:bg-amber-900/40'
                          : 'bg-gradient-to-br from-indigo-100 to-primary-100 dark:from-indigo-900/50 dark:to-primary-900/40',
                    )}
                  >
                    {tokenStopped ? (
                      <AlertTriangle className="w-5 h-5 text-red-600 dark:text-red-400" />
                    ) : manuallyStopped ? (
                      <Pause className="w-5 h-5 text-amber-600 dark:text-amber-400" />
                    ) : (
                      <Bot className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
                    )}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <h3 className="font-semibold text-gray-900 dark:text-white truncate">{project.company_name}</h3>
                      {tokenStopped && (
                        <span className="text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded-md bg-red-100 text-red-700 dark:bg-red-900/60 dark:text-red-300 shrink-0">
                          No tokens
                        </span>
                      )}
                      {!tokenStopped && manuallyStopped && (
                        <span className="text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded-md bg-amber-100 text-amber-800 dark:bg-amber-900/60 dark:text-amber-200 shrink-0">
                          Stopped
                        </span>
                      )}
                      {chatRunning && (
                        <span className="text-[10px] font-bold uppercase tracking-wide px-1.5 py-0.5 rounded-md bg-emerald-100 text-emerald-700 dark:bg-emerald-900/50 dark:text-emerald-300 shrink-0">
                          Live
                        </span>
                      )}
                      {((project.staff_unread_count ?? 0) > 0 || (project.pending_handoffs ?? 0) > 0) && (
                        <span className="inline-flex min-w-[1.25rem] h-5 px-1.5 items-center justify-center rounded-full bg-red-500 text-[10px] font-bold text-white shrink-0">
                          {(project.staff_unread_count ?? 0) + (project.pending_handoffs ?? 0)}
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-gray-500 dark:text-gray-400 truncate mt-0.5">{project.agent_name}</p>
                    {project.company_domain && (
                      <p className="text-[10px] text-gray-400 truncate">{project.company_domain}</p>
                    )}
                  </div>
                </div>
                {project.company_description && (
                  <p className="text-xs text-gray-500 dark:text-gray-400 line-clamp-2 mb-3 flex-1 leading-relaxed">
                    {project.company_description}
                  </p>
                )}
                {(project.tokens_allocated ?? 0) > 0 && (
                  <div className="mb-3">
                    <div className="flex justify-between text-[10px] font-medium text-gray-500 dark:text-gray-400 mb-1.5">
                      <span>Tokens</span>
                      <span className="tabular-nums">
                        {(project.tokens_remaining ?? 0).toLocaleString()} / {(project.tokens_allocated ?? 0).toLocaleString()}
                      </span>
                    </div>
                    <div className="h-2 rounded-full bg-gray-100 dark:bg-gray-800 overflow-hidden">
                      <div
                        className={cn(
                          'h-full rounded-full transition-all duration-500',
                          tokenStopped ? 'bg-red-500' : 'bg-gradient-to-r from-primary-500 to-indigo-500',
                        )}
                        style={{
                          width: `${Math.min(100, ((project.tokens_remaining ?? 0) / (project.tokens_allocated || 1)) * 100)}%`,
                        }}
                      />
                    </div>
                  </div>
                )}
                </button>
                <div className="flex items-center justify-between gap-2 text-[11px] text-gray-400 mt-auto pt-3 border-t border-gray-100 dark:border-gray-800">
                  <div className="flex items-center gap-3 min-w-0">
                    <span className="flex items-center gap-1 shrink-0">
                      <FileText className="w-3 h-3" />
                      {project.document_count} docs
                    </span>
                    <span className="text-gray-300 dark:text-gray-600">·</span>
                    <span className="truncate">{formatDate(project.created_at)}</span>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        setLedgerProject(project);
                      }}
                      className="inline-flex items-center gap-1 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/60 px-2.5 py-1.5 text-[11px] font-semibold text-gray-700 dark:text-gray-200 hover:bg-gray-100 dark:hover:bg-gray-800 transition-colors"
                      title="View usage and allocation history"
                    >
                      <Table2 className="w-3 h-3" />
                      Usage
                    </button>
                  {chatRunning ? (
                    <button
                      type="button"
                      disabled={togglingChatId === project.id}
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleToggleChat(project, false);
                      }}
                      className="inline-flex items-center gap-1 shrink-0 rounded-lg border border-red-200 dark:border-red-900/50 bg-red-50 dark:bg-red-950/30 px-2.5 py-1.5 text-[11px] font-semibold text-red-700 dark:text-red-300 hover:bg-red-100 dark:hover:bg-red-950/50 disabled:opacity-50 transition-colors"
                      title="Stop embed + WhatsApp chat for this project"
                    >
                      {togglingChatId === project.id ? (
                        <Loader2 className="w-3 h-3 animate-spin" />
                      ) : (
                        <Pause className="w-3 h-3" />
                      )}
                      Stop
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={togglingChatId === project.id || tokenStopped}
                      onClick={(e) => {
                        e.stopPropagation();
                        void handleToggleChat(project, true);
                      }}
                      className="inline-flex items-center gap-1 shrink-0 rounded-lg border border-emerald-200 dark:border-emerald-900/50 bg-emerald-50 dark:bg-emerald-950/30 px-2.5 py-1.5 text-[11px] font-semibold text-emerald-700 dark:text-emerald-300 hover:bg-emerald-100 dark:hover:bg-emerald-950/50 disabled:opacity-50 transition-colors"
                      title={tokenStopped ? 'Allocate tokens first' : 'Start embed chat for this project'}
                    >
                      {togglingChatId === project.id ? (
                        <Loader2 className="w-3 h-3 animate-spin" />
                      ) : (
                        <Play className="w-3 h-3" />
                      )}
                      Start
                    </button>
                  )}
                  </div>
                </div>
              </div>
            );
            })}
          </div>
        )}
      </section>

      {ledgerProject && (
        <ChatProjectTokenLedgerModal project={ledgerProject} onClose={() => setLedgerProject(null)} />
      )}

      {tokenModal && (
        <ChatTokenModal
          mode={tokenModal}
          projects={projects}
          onClose={() => setTokenModal(null)}
          onSuccess={() => {
            setTokenRefresh((k) => k + 1);
            loadProjects();
          }}
        />
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
          <div className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl w-full max-w-lg border border-gray-200 dark:border-gray-700 max-h-[90vh] overflow-y-auto">
            <form onSubmit={handleCreate} className="p-6 space-y-4">
              <div>
                <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Create chat project</h2>
                <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
                  Set up a new client with its own agent and isolated knowledge base.
                </p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Company name *</label>
                <input
                  type="text"
                  value={form.company_name}
                  onChange={(e) => setForm({ ...form, company_name: e.target.value })}
                  className="input-field"
                  placeholder="Acme Corp"
                  required
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Company description</label>
                <textarea
                  value={form.company_description}
                  onChange={(e) => setForm({ ...form, company_description: e.target.value })}
                  className="input-field"
                  rows={3}
                  placeholder="Brief description of the business..."
                />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Agent name</label>
                <input
                  type="text"
                  value={form.agent_name}
                  onChange={(e) => setForm({ ...form, agent_name: e.target.value })}
                  className="input-field"
                  placeholder="Support"
                />
                <p className="text-xs text-gray-500 mt-1">Shown in the chat widget header</p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Company domain *</label>
                <input
                  type="url"
                  value={form.company_domain}
                  onChange={(e) => setForm({ ...form, company_domain: e.target.value })}
                  className="input-field"
                  placeholder="https://clientstore.com"
                  required
                />
                <p className="text-xs text-gray-500 mt-1">Locked after create — one domain per chat project</p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Agent system prompt *</label>
                <textarea
                  value={form.agent_system_prompt}
                  onChange={(e) => setForm({ ...form, agent_system_prompt: e.target.value })}
                  className="input-field font-mono text-sm"
                  rows={5}
                  placeholder="You are a helpful support agent for Acme Corp..."
                  required
                />
                <p className="text-xs text-gray-500 mt-1">Custom AI instructions for this project only</p>
              </div>
              <div className="flex justify-end gap-3 pt-2">
                <button type="button" onClick={() => setShowCreate(false)} className="btn-secondary" disabled={creating}>
                  Cancel
                </button>
                <button type="submit" className="btn-primary flex items-center gap-2" disabled={creating}>
                  {creating ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
                  {creating ? 'Creating...' : 'Create project'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
