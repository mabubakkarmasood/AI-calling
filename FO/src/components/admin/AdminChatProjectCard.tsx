import { Link } from 'react-router-dom';
import { AlertTriangle, Bot, FileText, Pause } from 'lucide-react';
import { cn, formatDate } from '../../lib/utils';

export type AdminProjectCard = {
  project_id: string;
  company_name: string;
  company_description?: string | null;
  agent_name: string;
  company_domain?: string | null;
  tokens_allocated: number;
  tokens_remaining: number;
  is_token_stopped: boolean;
  manually_stopped: boolean;
  chat_running: boolean;
  document_count: number;
  staff_unread_count: number;
  pending_handoffs: number;
  created_at: string | null;
  tokens_range: number;
  subscription_tokens_range: number;
  addon_tokens_range: number;
  cost_usd_range: number;
};

type Props = {
  project: AdminProjectCard;
  tenantId: string;
  from: string;
  to: string;
};

function fmt$(n: number) {
  return `$${n.toFixed(4)}`;
}

export default function AdminChatProjectCard({ project: p, tenantId, from, to }: Props) {
  const qs = `?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`;
  const href = `/admin/panel/chat/clients/${tenantId}/projects/${p.project_id}${qs}`;

  return (
    <Link
      to={href}
      className={cn(
        'group rounded-2xl border bg-white dark:bg-gray-900/60 p-5 min-h-[168px] flex flex-col transition-all duration-200',
        'hover:shadow-lg hover:shadow-primary-500/5 hover:-translate-y-0.5',
        p.is_token_stopped
          ? 'border-red-300/80 dark:border-red-800/60 bg-red-50/40 dark:bg-red-950/15'
          : p.manually_stopped
            ? 'border-amber-300/80 dark:border-amber-800/60 bg-amber-50/30 dark:bg-amber-950/15'
            : 'border-gray-200/90 dark:border-gray-700/80 hover:border-primary-300 dark:hover:border-primary-700',
      )}
    >
      <div className="flex items-start gap-3 mb-3">
        <div
          className={cn(
            'w-11 h-11 rounded-xl flex items-center justify-center shrink-0',
            p.is_token_stopped
              ? 'bg-red-100 dark:bg-red-900/50'
              : p.manually_stopped
                ? 'bg-amber-100 dark:bg-amber-900/40'
                : 'bg-gradient-to-br from-indigo-100 to-primary-100 dark:from-indigo-900/50 dark:to-primary-900/40',
          )}
        >
          {p.is_token_stopped ? (
            <AlertTriangle className="w-5 h-5 text-red-600 dark:text-red-400" />
          ) : p.manually_stopped ? (
            <Pause className="w-5 h-5 text-amber-600 dark:text-amber-400" />
          ) : (
            <Bot className="w-5 h-5 text-indigo-600 dark:text-indigo-400" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 flex-wrap">
            <h3 className="font-semibold text-gray-900 dark:text-white truncate">{p.company_name}</h3>
            {p.is_token_stopped && (
              <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded-md bg-red-100 text-red-700 dark:bg-red-900/60 dark:text-red-300">
                No tokens
              </span>
            )}
            {!p.is_token_stopped && p.manually_stopped && (
              <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded-md bg-amber-100 text-amber-800 dark:bg-amber-900/60 dark:text-amber-200">
                Stopped
              </span>
            )}
            {p.chat_running && (
              <span className="text-[10px] font-bold uppercase px-1.5 py-0.5 rounded-md bg-emerald-100 text-emerald-700 dark:bg-emerald-900/50 dark:text-emerald-300">
                Live
              </span>
            )}
          </div>
          <p className="text-xs text-gray-500 dark:text-gray-400 truncate mt-0.5">{p.agent_name}</p>
          {p.company_domain && (
            <p className="text-[10px] text-gray-400 truncate">{p.company_domain}</p>
          )}
        </div>
      </div>

      {p.company_description && (
        <p className="text-xs text-gray-500 dark:text-gray-400 line-clamp-2 mb-3 flex-1 leading-relaxed">
          {p.company_description}
        </p>
      )}

      <div className="rounded-lg bg-gray-50 dark:bg-gray-800/60 px-3 py-2 mb-3 text-xs space-y-1">
        <div className="flex justify-between">
          <span className="text-gray-500">Range usage</span>
          <span className="font-semibold tabular-nums">{p.tokens_range.toLocaleString()} tokens</span>
        </div>
        <div className="flex justify-between text-[10px] text-gray-400">
          <span>Sub {p.subscription_tokens_range.toLocaleString()} · Addon {p.addon_tokens_range.toLocaleString()}</span>
          <span className="tabular-nums">{fmt$(p.cost_usd_range)}</span>
        </div>
      </div>

      {p.tokens_allocated > 0 && (
        <div className="mb-3">
          <div className="flex justify-between text-[10px] font-medium text-gray-500 dark:text-gray-400 mb-1.5">
            <span>Pool</span>
            <span className="tabular-nums">
              {p.tokens_remaining.toLocaleString()} / {p.tokens_allocated.toLocaleString()}
            </span>
          </div>
          <div className="h-2 rounded-full bg-gray-100 dark:bg-gray-800 overflow-hidden">
            <div
              className={cn(
                'h-full rounded-full',
                p.is_token_stopped ? 'bg-red-500' : 'bg-gradient-to-r from-primary-500 to-indigo-500',
              )}
              style={{
                width: `${Math.min(100, (p.tokens_remaining / (p.tokens_allocated || 1)) * 100)}%`,
              }}
            />
          </div>
        </div>
      )}

      <div className="flex items-center justify-between gap-2 text-[11px] text-gray-400 mt-auto pt-3 border-t border-gray-100 dark:border-gray-800">
        <span className="flex items-center gap-1">
          <FileText className="w-3 h-3" />
          {p.document_count} docs
        </span>
        {p.created_at && <span>{formatDate(p.created_at)}</span>}
      </div>
    </Link>
  );
}
