import { useEffect, useState } from 'react';
import { Download, Loader2, X } from 'lucide-react';
import { chatAnalysisApi } from '../../services/api';

export interface KeywordSearcherRow {
  identifier: string;
  identifier_type: string;
  phone?: string | null;
  session_id?: string | null;
  channel: string;
  search_count: number;
  last_question?: string | null;
  sample_questions?: string[];
}

type Props = {
  projectId: string;
  keyword: string;
  rangeParams: Record<string, string | undefined>;
  onClose: () => void;
};

function displayIdentifier(row: KeywordSearcherRow): string {
  if (row.identifier_type === 'phone' && row.phone) return row.phone;
  if (row.identifier_type === 'session' && row.session_id) {
    return `Visitor ${row.session_id.slice(0, 8)}…`;
  }
  return row.identifier;
}

export default function KeywordSearchersModal({ projectId, keyword, rangeParams, onClose }: Props) {
  const [loading, setLoading] = useState(true);
  const [rows, setRows] = useState<KeywordSearcherRow[]>([]);
  const [totalSearches, setTotalSearches] = useState(0);

  useEffect(() => {
    setLoading(true);
    chatAnalysisApi
      .keywordSearchers(projectId, keyword, rangeParams)
      .then(({ data }) => {
        const payload = data as {
          searchers: KeywordSearcherRow[];
          total_searches: number;
        };
        setRows(payload.searchers || []);
        setTotalSearches(payload.total_searches || 0);
      })
      .catch(() => setRows([]))
      .finally(() => setLoading(false));
  }, [projectId, keyword, rangeParams]);

  const exportCsv = () => {
    const header = ['phone_or_session', 'channel', 'keyword', 'search_count', 'last_question'];
    const lines = rows.map((r) => [
      displayIdentifier(r),
      r.channel,
      keyword,
      String(r.search_count),
      (r.last_question || '').replace(/"/g, '""'),
    ]);
    const csv = [header, ...lines].map((line) => line.map((c) => `"${c}"`).join(',')).join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `keyword-searchers-${keyword.slice(0, 40).replace(/\W+/g, '-')}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50" onClick={onClose}>
      <div
        className="bg-white dark:bg-gray-900 rounded-xl shadow-xl w-full max-w-4xl max-h-[85vh] flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 p-4 border-b border-gray-200 dark:border-gray-700">
          <div>
            <h3 className="text-lg font-semibold text-gray-900 dark:text-white">People who searched</h3>
            <p className="text-sm text-gray-500 mt-0.5">
              Keyword: <span className="font-medium text-gray-800 dark:text-gray-200">{keyword}</span>
              {' · '}
              {totalSearches} searches · {rows.length} people
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {rows.length > 0 && (
              <button type="button" onClick={exportCsv} className="btn-secondary text-sm flex items-center gap-1.5">
                <Download className="w-4 h-4" />
                Export CSV
              </button>
            )}
            <button type="button" onClick={onClose} className="p-2 rounded-lg hover:bg-gray-100 dark:hover:bg-gray-800">
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-auto p-4">
          {loading ? (
            <div className="flex justify-center py-16">
              <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
            </div>
          ) : rows.length === 0 ? (
            <p className="text-sm text-gray-500 text-center py-12">No searchers found for this keyword in the selected range.</p>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-gray-500 border-b border-gray-200 dark:border-gray-700">
                  <th className="pb-2 pr-3 font-medium">Phone / visitor</th>
                  <th className="pb-2 pr-3 font-medium">Channel</th>
                  <th className="pb-2 pr-3 font-medium">Keyword</th>
                  <th className="pb-2 pr-3 font-medium">Times</th>
                  <th className="pb-2 font-medium">Last question</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={`${row.identifier_type}-${row.identifier}`} className="border-b border-gray-100 dark:border-gray-800">
                    <td className="py-2.5 pr-3 font-mono text-xs whitespace-nowrap">{displayIdentifier(row)}</td>
                    <td className="py-2.5 pr-3 capitalize">{row.channel === 'whatsapp' ? 'WhatsApp' : 'Website'}</td>
                    <td className="py-2.5 pr-3 text-gray-600 dark:text-gray-400 max-w-[140px] truncate">{keyword}</td>
                    <td className="py-2.5 pr-3 font-medium">{row.search_count}</td>
                    <td className="py-2.5 text-gray-700 dark:text-gray-300 max-w-md truncate" title={row.last_question || ''}>
                      {row.last_question || '—'}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}
