import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { BarChart3, Loader2 } from 'lucide-react';
import { chatProjectApi } from '../../services/api';
import type { ChatProjectStats } from '../../types';

export default function ChatProjectStatsPanel({ refreshToken = 0 }: { refreshToken?: number }) {
  const { projectId } = useParams<{ projectId: string }>();
  const [stats, setStats] = useState<ChatProjectStats | null>(null);

  useEffect(() => {
    if (!projectId) return;
    chatProjectApi.stats(projectId).then(({ data }) => setStats(data)).catch(() => {});
  }, [projectId, refreshToken]);

  if (!stats) {
    return (
      <div className="flex justify-center py-4">
        <Loader2 className="w-6 h-6 animate-spin text-gray-400" />
      </div>
    );
  }

  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
      {[
        { label: 'Messages today', value: stats.messages_today },
        { label: 'Cache hit rate', value: `${stats.cache_hit_rate}%` },
        { label: 'Pending handoffs', value: stats.pending_handoffs },
        { label: 'Unread', value: stats.staff_unread_total },
      ].map((s) => (
        <div key={s.label} className="card p-3 text-center">
          <BarChart3 className="w-4 h-4 mx-auto text-primary-500 mb-1" />
          <p className="text-lg font-bold text-gray-900 dark:text-white">{s.value}</p>
          <p className="text-[10px] text-gray-500 uppercase tracking-wide">{s.label}</p>
        </div>
      ))}
    </div>
  );
}
