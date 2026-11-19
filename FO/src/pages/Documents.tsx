import { useEffect, useState, useRef } from 'react';
import { Link } from 'react-router-dom';
import {
  Upload,
  FileText,
  Trash2,
  CheckCircle,
  AlertCircle,
  Loader2,
  File,
  Search,
  Phone,
  MessageCircle,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { documentApi } from '../services/api';
import { handleApiError } from '../utils/limitReached';
import { cn, formatDate, formatFileSize, getStatusColor } from '../lib/utils';
import type { Document } from '../types';

export default function Documents() {
  const [callingDocs, setCallingDocs] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [queryText, setQueryText] = useState('');
  const [queryResults, setQueryResults] = useState<Array<{ content: string; source: string; score: number }>>([]);
  const [querying, setQuerying] = useState(false);
  const callingFileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    loadDocuments();
  }, []);

  // Uploads are parsed and embedded by a background worker.
  const hasPendingDocs = callingDocs.some(
    (doc) => doc.status === 'processing' || doc.status === 'uploaded',
  );

  useEffect(() => {
    if (!hasPendingDocs) return;
    const timer = setInterval(() => loadDocuments(true), 4000);
    return () => clearInterval(timer);
  }, [hasPendingDocs]);

  const loadDocuments = async (silent = false) => {
    try {
      const { data } = await documentApi.list('calling');
      setCallingDocs(data.documents || []);
    } catch {
      if (!silent) toast.error('Failed to load documents');
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const allowedExts = ['pdf', 'docx', 'txt', 'csv', 'xlsx', 'xls'];
    const ext = file.name.split('.').pop()?.toLowerCase() || '';

    if (!allowedExts.includes(ext)) {
      toast.error('Unsupported file type. Allowed: PDF, DOCX, TXT, CSV, XLSX');
      return;
    }

    setUploading(true);
    try {
      await documentApi.upload(file, 'calling');
      toast.success('Uploaded - processing in the background');
      loadDocuments();
    } catch (err: unknown) {
      const ax = err as { code?: string };
      if (ax.code === 'ECONNABORTED') {
        toast.error(
          'Upload timed out while processing. Large files may take up to 2 minutes — try again or use a smaller file.',
        );
      } else {
        handleApiError(err, 'Upload failed');
      }
    } finally {
      setUploading(false);
      if (callingFileRef.current) callingFileRef.current.value = '';
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this document and its knowledge base entries?')) return;
    try {
      await documentApi.delete(id);
      toast.success('Document deleted');
      loadDocuments();
    } catch {
      toast.error('Failed to delete document');
    }
  };

  const handleQuery = async () => {
    if (!queryText.trim()) return;
    setQuerying(true);
    try {
      const { data } = await documentApi.query(queryText, 5, 'calling');
      setQueryResults(data);
      if (data.length === 0) toast('No results found', { icon: 'i' });
    } catch {
      toast.error('Query failed');
    } finally {
      setQuerying(false);
    }
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'ready': return <CheckCircle className="w-4 h-4 text-green-500" />;
      case 'processing': return <Loader2 className="w-4 h-4 text-yellow-500 animate-spin" />;
      case 'failed': return <AlertCircle className="w-4 h-4 text-red-500" />;
      default: return <File className="w-4 h-4 text-blue-500" />;
    }
  };

  const DocList = ({ docs }: { docs: Document[] }) => (
    <div className="divide-y divide-gray-50 dark:divide-gray-700">
      {docs.map((doc) => (
        <div key={doc.id} className="flex items-center justify-between px-6 py-4 hover:bg-gray-50 dark:hover:bg-gray-800/50">
          <div className="flex items-center gap-3">
            {getStatusIcon(doc.status)}
            <div>
              <p className="text-sm font-medium text-gray-900 dark:text-white">{doc.original_filename}</p>
              <div className="flex items-center gap-3 text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                <span className="uppercase">{doc.file_type}</span>
                <span>{formatFileSize(doc.file_size)}</span>
                <span>{doc.chunk_count} chunks</span>
                <span className={cn('badge text-[10px]', getStatusColor(doc.status))}>{doc.status}</span>
              </div>
              {doc.error_message && (
                <p className="text-xs text-red-500 mt-1">{doc.error_message}</p>
              )}
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span className="text-xs text-gray-400 dark:text-gray-500">{formatDate(doc.created_at)}</span>
            <button
              onClick={() => handleDelete(doc.id)}
              className="p-1.5 text-red-500 hover:bg-red-50 dark:hover:bg-red-900/20 rounded-lg transition-colors"
              title="Delete document"
            >
              <Trash2 className="w-4 h-4" />
            </button>
          </div>
        </div>
      ))}
    </div>
  );

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <Loader2 className="w-10 h-10 text-primary-500 animate-spin" />
        <p className="text-sm text-gray-400">Loading...</p>
      </div>
    );
  }

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Calling Documents</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          This page is only for <strong className="font-medium text-gray-700 dark:text-gray-300">outbound calling</strong> knowledge.
          Chat agents and product catalogs use their own document libraries. Chat KB lives inside each{' '}
          <Link to="/app/chat" className="text-primary-600 hover:underline">Chat Agent project</Link>.
        </p>
        <p className="text-sm text-amber-700 dark:text-amber-400 mt-2 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg px-3 py-2">
          Product catalogs (CSV/XLSX) belong under{' '}
          <Link to="/app/chat/catalogs" className="text-primary-600 hover:underline font-medium">Product Catalogs</Link>
          {' '}— use Bulk Import there, not here.
        </p>
      </div>

      <div className="card">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <Phone className="w-5 h-5 text-primary-600" />
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Calling Knowledge Base</h2>
          </div>
          <div>
            <input
              type="file"
              ref={callingFileRef}
              onChange={handleUpload}
              accept=".pdf,.docx,.txt,.csv,.xlsx,.xls"
              className="hidden"
            />
            <button
              onClick={() => callingFileRef.current?.click()}
              disabled={uploading}
              className="btn-primary flex items-center gap-2 text-sm"
            >
              {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
              {uploading ? 'Uploading...' : 'Upload'}
            </button>
          </div>
        </div>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
          Used when the AI agent makes phone calls. Upload FAQs, pricing notes, scripts, and company policies (PDF, DOCX, TXT).
        </p>
        <div
          className="border border-dashed border-gray-300 dark:border-gray-600 rounded-lg p-6 text-center hover:border-primary-400 dark:hover:border-primary-500 transition-colors cursor-pointer"
          onClick={() => callingFileRef.current?.click()}
        >
          <FileText className="w-10 h-10 text-gray-400 mx-auto mb-2" />
          <p className="text-sm text-gray-600 dark:text-gray-400">Drop files here or click to upload</p>
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">PDF, DOCX, TXT, CSV, XLSX</p>
        </div>
        {callingDocs.length > 0 && (
          <div className="mt-4">
            <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Documents ({callingDocs.length})</h3>
            <DocList docs={callingDocs} />
          </div>
        )}
      </div>

      <div className="card border border-gray-200 dark:border-gray-700 bg-gray-50/50 dark:bg-gray-800/30">
        <div className="flex items-start gap-3">
          <MessageCircle className="w-5 h-5 text-primary-600 mt-0.5 flex-shrink-0" />
          <div>
            <h3 className="text-sm font-semibold text-gray-900 dark:text-white">Chat Support knowledge bases</h3>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
              Each chat agent has its own isolated knowledge base. Open a project from{' '}
              <Link to="/app/chat" className="text-primary-600 hover:underline">Chat Agents</Link>
              {' '}and use the Knowledge Base tab inside that project.
            </p>
          </div>
        </div>
      </div>

      <div className="card">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-2">
          <Search className="w-5 h-5 text-gray-500" />
          Test Calling Knowledge Base
        </h3>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
          Query to see what the AI knows during phone calls.
        </p>
        <div className="flex gap-2">
          <input
            type="text"
            value={queryText}
            onChange={(e) => setQueryText(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && handleQuery()}
            placeholder="Ask a question..."
            className="input-field flex-1"
          />
          <button onClick={handleQuery} disabled={querying} className="btn-primary">
            {querying ? <Loader2 className="w-4 h-4 animate-spin" /> : 'Search'}
          </button>
        </div>
        {queryResults.length > 0 && (
          <div className="mt-4 space-y-3">
            {queryResults.map((result, i) => (
              <div key={i} className="bg-gray-50 dark:bg-gray-800 rounded-lg p-3">
                <div className="flex items-center justify-between mb-1">
                  <span className="text-xs font-medium text-gray-500 dark:text-gray-400">{result.source}</span>
                  <span className="text-xs text-gray-400">Score: {(result.score * 100).toFixed(0)}%</span>
                </div>
                <p className="text-sm text-gray-700 dark:text-gray-300">{result.content}</p>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
