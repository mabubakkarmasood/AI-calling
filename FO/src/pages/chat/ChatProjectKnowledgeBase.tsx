import { useEffect, useState, useRef } from 'react';
import { useOutletContext, useParams } from 'react-router-dom';
import {
  Upload,
  FileText,
  Trash2,
  CheckCircle,
  AlertCircle,
  Loader2,
  File,
  Search,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { documentApi } from '../../services/api';
import { handleApiError } from '../../utils/limitReached';
import { cn, formatDate, formatFileSize, getStatusColor } from '../../lib/utils';
import type { Document } from '../../types';
import type { ChatProjectOutletContext } from './ChatProjectLayout';

export default function ChatProjectKnowledgeBase() {
  const { projectId } = useParams<{ projectId: string }>();
  const { project } = useOutletContext<ChatProjectOutletContext>();
  const [docs, setDocs] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [queryText, setQueryText] = useState('');
  const [queryResults, setQueryResults] = useState<Array<{ content: string; source: string; score: number }>>([]);
  const [querying, setQuerying] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    loadDocuments();
  }, [projectId]);

  // Uploads are parsed and embedded by a background worker.
  const hasPendingDocs = docs.some(
    (doc) => doc.status === 'processing' || doc.status === 'uploaded',
  );

  useEffect(() => {
    if (!hasPendingDocs) return;
    const timer = setInterval(() => loadDocuments(true), 4000);
    return () => clearInterval(timer);
  }, [hasPendingDocs, projectId]);

  const loadDocuments = async (silent = false) => {
    if (!projectId) return;
    try {
      const { data } = await documentApi.list('chat_support', projectId);
      setDocs(data.documents || []);
    } catch {
      if (!silent) toast.error('Failed to load documents');
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !projectId) return;
    const allowedExts = ['pdf', 'docx', 'txt', 'csv', 'xlsx', 'xls'];
    const ext = file.name.split('.').pop()?.toLowerCase() || '';
    if (!allowedExts.includes(ext)) {
      toast.error('Allowed: PDF, DOCX, TXT, CSV, XLSX');
      return;
    }
    setUploading(true);
    try {
      await documentApi.upload(file, 'chat_support', projectId);
      toast.success('Uploaded - processing in the background');
      loadDocuments();
    } catch (err) {
      handleApiError(err, 'Upload failed');
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this document?')) return;
    try {
      await documentApi.delete(id);
      toast.success('Document deleted');
      loadDocuments();
    } catch (err) {
      handleApiError(err, 'Delete failed');
    }
  };

  const handleQuery = async () => {
    if (!queryText.trim() || !projectId) return;
    setQuerying(true);
    try {
      const { data } = await documentApi.query(queryText, 5, 'chat_support', projectId);
      setQueryResults(data);
    } catch {
      toast.error('Query failed');
    } finally {
      setQuerying(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Knowledge Base</h2>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Documents for <strong>{project.company_name}</strong> only — other projects cannot access this data.
        </p>
      </div>

      <div className="card">
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-4">
          <h3 className="font-medium text-gray-900 dark:text-white flex items-center gap-2">
            <FileText className="w-5 h-5 text-primary-600" />
            Project documents
          </h3>
          <div>
            <input ref={fileRef} type="file" accept=".pdf,.docx,.txt,.csv,.xlsx,.xls" className="hidden" onChange={handleUpload} />
            <button type="button" onClick={() => fileRef.current?.click()} disabled={uploading} className="btn-primary flex items-center gap-2">
              {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
              Upload
            </button>
          </div>
        </div>

        {loading ? (
          <div className="flex justify-center py-8">
            <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
          </div>
        ) : docs.length === 0 ? (
          <p className="text-sm text-gray-500 py-8 text-center">No documents yet. Upload FAQs, policies, or product info.</p>
        ) : (
          <div className="space-y-2">
            {docs.map((doc) => (
              <div key={doc.id} className="flex items-center justify-between gap-3 p-3 rounded-lg bg-gray-50 dark:bg-gray-800/50">
                <div className="flex items-center gap-3 min-w-0">
                  <File className="w-5 h-5 text-gray-400 shrink-0" />
                  <div className="min-w-0">
                    <p className="text-sm font-medium truncate">{doc.original_filename}</p>
                    <p className="text-xs text-gray-500">
                      {formatFileSize(doc.file_size)} · {formatDate(doc.created_at)} · {doc.chunk_count} chunks
                    </p>
                  </div>
                  <span className={cn('text-xs px-2 py-0.5 rounded-full', getStatusColor(doc.status))}>
                    {doc.status === 'ready' && <CheckCircle className="w-3 h-3 inline mr-1" />}
                    {doc.status === 'failed' && <AlertCircle className="w-3 h-3 inline mr-1" />}
                    {doc.status}
                  </span>
                </div>
                <button type="button" onClick={() => handleDelete(doc.id)} className="p-2 text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-lg">
                  <Trash2 className="w-4 h-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="card">
        <h3 className="font-medium text-gray-900 dark:text-white mb-3 flex items-center gap-2">
          <Search className="w-5 h-5" />
          Test knowledge base
        </h3>
        <div className="flex gap-2">
          <input
            type="text"
            value={queryText}
            onChange={(e) => setQueryText(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleQuery()}
            className="input-field flex-1"
            placeholder="Ask a test question..."
          />
          <button type="button" onClick={handleQuery} disabled={querying} className="btn-primary">
            {querying ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Search'}
          </button>
        </div>
        {queryResults.length > 0 && (
          <div className="mt-4 space-y-2">
            {queryResults.map((r, i) => (
              <div key={i} className="p-3 rounded-lg bg-gray-50 dark:bg-gray-800/50 text-sm">
                <p className="text-xs text-gray-500 mb-1">{r.source} (score: {r.score.toFixed(2)})</p>
                <p className="text-gray-800 dark:text-gray-200">{r.content}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
