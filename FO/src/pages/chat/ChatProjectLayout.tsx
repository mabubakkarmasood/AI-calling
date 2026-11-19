import { useEffect, useState } from 'react';
import { NavLink, Navigate, Outlet, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Loader2, MessageCircle, FileText, Phone, History, Calendar } from 'lucide-react';
import toast from 'react-hot-toast';
import { chatProjectApi } from '../../services/api';
import { cn } from '../../lib/utils';
import type { ChatProject } from '../../types';
import { usePlanFeatures } from '../../hooks/usePlanFeatures';

const tabs = [
  { name: 'Support', path: 'support', icon: MessageCircle, feature: ['chat_projects', 'embed_chat_widget'] },
  { name: 'Chat Records', path: 'records', icon: History, feature: ['chat_projects', 'embed_chat_widget'] },
  { name: 'Knowledge Base', path: 'knowledge-base', icon: FileText, feature: ['knowledge_base_chat', 'chat_projects', 'embed_chat_widget'] },
  { name: 'WhatsApp', path: 'whatsapp', icon: Phone, feature: ['chat_projects', 'embed_chat_widget', 'whatsapp'] },
  { name: 'Appointments', path: 'appointments', icon: Calendar, feature: ['chat_projects', 'embed_chat_widget'] },
] as const;

const TAB_ROUTE_ORDER = ['support', 'records', 'knowledge-base', 'whatsapp', 'appointments'] as const;

export function ChatProjectIndexRedirect() {
  const { projectId } = useParams<{ projectId: string }>();
  const { loading, hasFeature } = usePlanFeatures();
  if (loading || !projectId) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <Loader2 className="w-10 h-10 text-primary-500 animate-spin" />
      </div>
    );
  }
  for (const path of TAB_ROUTE_ORDER) {
    const tab = tabs.find((t) => t.path === path);
    if (tab && hasFeature(tab.feature)) {
      return <Navigate to={`/chat/projects/${projectId}/${path}`} replace />;
    }
  }
  return <Navigate to="/chat" replace />;
}

export default function ChatProjectLayout() {
  const { projectId } = useParams<{ projectId: string }>();
  const navigate = useNavigate();
  const { loading: featuresLoading, hasFeature } = usePlanFeatures();
  const [project, setProject] = useState<ChatProject | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!projectId) return;
    loadProject();
  }, [projectId]);

  const loadProject = async () => {
    try {
      const { data } = await chatProjectApi.get(projectId!);
      setProject(data);
    } catch {
      toast.error('Project not found');
      navigate('/chat');
    } finally {
      setLoading(false);
    }
  };

  const visibleTabs = tabs.filter((t) => hasFeature(t.feature));

  if (loading || featuresLoading) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <Loader2 className="w-10 h-10 text-primary-500 animate-spin" />
        <p className="text-sm text-gray-400">Loading project...</p>
      </div>
    );
  }

  if (!project || !projectId) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <Loader2 className="w-10 h-10 text-primary-500 animate-spin" />
        <p className="text-sm text-gray-400">Loading project...</p>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4">
        <button
          type="button"
          onClick={() => navigate('/chat')}
          className="inline-flex items-center gap-2 text-sm text-gray-500 hover:text-gray-800 dark:hover:text-gray-200 w-fit"
        >
          <ArrowLeft className="w-4 h-4" />
          All chat projects
        </button>
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{project.company_name}</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Agent: {project.agent_name}
            {project.company_description ? ` · ${project.company_description}` : ''}
          </p>
        </div>
      </div>

      <nav className="flex flex-wrap gap-2 border-b border-gray-200 dark:border-gray-700 pb-1">
        {visibleTabs.map((tab) => (
          <NavLink
            key={tab.path}
            to={`/chat/projects/${projectId}/${tab.path}`}
            className={({ isActive }) =>
              cn(
                'inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium rounded-t-lg border-b-2 -mb-px transition-colors',
                isActive
                  ? 'border-primary-500 text-primary-700 dark:text-primary-300 bg-primary-50/50 dark:bg-primary-900/20'
                  : 'border-transparent text-gray-500 hover:text-gray-800 dark:hover:text-gray-200 hover:bg-gray-50 dark:hover:bg-gray-800/50'
              )
            }
          >
            <tab.icon className="w-4 h-4" />
            {tab.name}
          </NavLink>
        ))}
      </nav>

      <Outlet context={{ project, reloadProject: loadProject }} />
    </div>
  );
}

export type ChatProjectOutletContext = {
  project: ChatProject;
  reloadProject: () => Promise<void>;
};
