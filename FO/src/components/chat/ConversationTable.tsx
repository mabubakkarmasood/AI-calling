import { Loader2, MessageSquare, Phone, ShieldBan, ShieldCheck, User } from 'lucide-react';
import { cn, formatDate } from '../../lib/utils';
import type { ChatConversation } from '../../types';

type Props = {
  rows: ChatConversation[];
  emptyLabel: string;
  onOpen: (id: string) => void;
  onToggleBlock?: (conv: ChatConversation) => void;
  blockingId?: string | null;
  readOnly?: boolean;
  /** When set, table body scrolls inside this max height (e.g. "70vh" or "480px"). */
  scrollMaxHeight?: string;
};

export default function ConversationTable({
  rows,
  emptyLabel,
  onOpen,
  onToggleBlock,
  blockingId,
  readOnly,
  scrollMaxHeight,
}: Props) {
  if (rows.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-gray-200 dark:border-gray-700 py-10 px-4 text-center text-sm text-gray-500">
        {emptyLabel}
      </div>
    );
  }

  return (
    <div
      className={cn(
        'overflow-hidden rounded-xl border border-gray-200 dark:border-gray-700',
        scrollMaxHeight && 'flex flex-col',
      )}
    >
      <div
        className={cn(scrollMaxHeight && 'overflow-y-auto overscroll-contain')}
        style={scrollMaxHeight ? { maxHeight: scrollMaxHeight } : undefined}
      >
        <table className="min-w-full text-sm">
          <thead
            className={cn(
              'bg-gray-50 dark:bg-gray-800/80 text-left text-xs uppercase text-gray-500',
              scrollMaxHeight && 'sticky top-0 z-10',
            )}
          >
          <tr>
            <th className="px-4 py-3">Customer</th>
            <th className="px-4 py-3">Last message</th>
            <th className="px-4 py-3">Status</th>
            <th className="px-4 py-3"></th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
          {rows.map((c) => (
            <tr key={c.id} className="hover:bg-gray-50/80 dark:hover:bg-gray-800/40">
              <td className="px-4 py-3">
                <div className="flex items-center gap-2">
                  {c.channel === 'whatsapp' ? (
                    <Phone className="w-4 h-4 text-emerald-500 shrink-0" />
                  ) : (
                    <User className="w-4 h-4 text-primary-500 shrink-0" />
                  )}
                  <span className="font-medium text-gray-900 dark:text-white truncate">
                    {c.customer_phone || c.customer_label || 'Visitor'}
                  </span>
                  {c.is_customer_blocked && (
                    <span className="inline-flex px-1.5 py-0.5 rounded text-[10px] font-semibold uppercase bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300 shrink-0">
                      Blocked
                    </span>
                  )}
                  {(c.staff_unread_count > 0 || c.pending_handoff) && (
                    <span className="inline-flex min-w-[1.25rem] h-5 px-1 items-center justify-center rounded-full bg-red-500 text-[10px] font-bold text-white shrink-0">
                      {c.staff_unread_count || 1}
                    </span>
                  )}
                </div>
              </td>
              <td className="px-4 py-3 max-w-[12rem] xl:max-w-xs truncate text-gray-600 dark:text-gray-400">
                {c.last_message_preview || '—'}
              </td>
              <td className="px-4 py-3">
                <span
                  className={cn(
                    'inline-flex px-2 py-0.5 rounded-full text-xs font-medium whitespace-nowrap',
                    c.status === 'handoff_pending' && 'bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-300',
                    c.status === 'human_active' && 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-300',
                    c.status === 'active' && 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400',
                  )}
                >
                  {c.status.replace('_', ' ')}
                </span>
              </td>
              <td className="px-4 py-3 text-right whitespace-nowrap">
                <div className="flex items-center justify-end gap-2">
                  {c.channel === 'whatsapp' && onToggleBlock && (
                    <button
                      type="button"
                      onClick={() => onToggleBlock(c)}
                      disabled={blockingId === c.id}
                      title={c.is_customer_blocked ? 'Unblock number' : 'Block number'}
                      className="inline-flex items-center gap-1 text-xs font-medium text-gray-500 hover:text-red-600 disabled:opacity-50"
                    >
                      {blockingId === c.id ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : c.is_customer_blocked ? (
                        <ShieldCheck className="w-3.5 h-3.5" />
                      ) : (
                        <ShieldBan className="w-3.5 h-3.5" />
                      )}
                      {c.is_customer_blocked ? 'Unblock' : 'Block'}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onOpen(c.id)}
                    className="inline-flex items-center gap-1 text-primary-600 hover:text-primary-700 text-sm font-medium"
                  >
                    <MessageSquare className="w-4 h-4" />
                    {readOnly ? 'View' : 'Open'}
                  </button>
                </div>
                {c.last_message_at && (
                  <p className="text-[10px] text-gray-400 mt-0.5">{formatDate(c.last_message_at)}</p>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </div>
  );
}
