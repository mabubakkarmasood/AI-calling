import { useEffect, useState, useRef } from 'react';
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

type KBType = 'calling' | 'chat_support';

export default function Documents() {
  const [callingDocs, setCallingDocs] = useState<Document[]>([]);
  const [chatSupportDocs, setChatSupportDocs] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState<KBType | null>(null);
  const [queryText, setQueryText] = useState('');
  const [queryKbType, setQueryKbType] = useState<KBType>('calling');
  const [queryResults, setQueryResults] = useState<Array<{ content: string; source: string; score: number }>>([]);
  const [querying, setQuerying] = useState(false);
  const callingFileRef = useRef<HTMLInputElement>(null);
  const chatSupportFileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    loadDocuments();
  }, []);

  const loadDocuments = async () => {
    try {
      const [callingRes, chatRes] = await Promise.all([
        documentApi.list('calling'),
        documentApi.list('chat_support'),
      ]);
      setCallingDocs(callingRes.data.documents || []);
      setChatSupportDocs(chatRes.data.documents || []);
    } catch (err) {
      toast.error('Failed to load documents');
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>, kbType: KBType) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const allowedExts = ['pdf', 'docx', 'txt', 'csv', 'xlsx', 'xls'];
    const ext = file.name.split('.').pop()?.toLowerCase() || '';

    if (!allowedExts.includes(ext)) {
      toast.error('Unsupported file type. Allowed: PDF, DOCX, TXT, CSV, XLSX');
      return;
    }

    setUploading(kbType);
    try {
      await documentApi.upload(file, kbType);
      toast.success(`Document uploaded to ${kbType === 'calling' ? 'Calling' : 'Chat Support'} knowledge base`);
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
      setUploading(null);
      if (callingFileRef.current) callingFileRef.current.value = '';
      if (chatSupportFileRef.current) chatSupportFileRef.current.value = '';
    }
  };

  const handleDelete = async (id: string) => {
    if (!confirm('Delete this document and its knowledge base entries?')) return;
    try {
      await documentApi.delete(id);
      toast.success('Document deleted');
      loadDocuments();
    } catch (err) {
      toast.error('Failed to delete document');
    }
  };

  const handleQuery = async () => {
    if (!queryText.trim()) return;
    setQuerying(true);
    try {
      const { data } = await documentApi.query(queryText, 5, queryKbType);
      setQueryResults(data);
      if (data.length === 0) toast('No results found', { icon: 'i' });
    } catch (err) {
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

  const DocList = ({ docs, kbType }: { docs: Document[]; kbType: KBType }) => (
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
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Knowledge Base</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Upload FAQs, scripts, and policies for AI phone calls and the chat support widget. Each has its own knowledge base.
        </p>
        <p className="text-sm text-amber-700 dark:text-amber-400 mt-2 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg px-3 py-2">
          Product catalogs (CSV/XLSX) belong on the <strong>Products</strong> page — use Bulk Import there, not here. Knowledge Base is for unstructured documents only.
        </p>
      </div>

      {/* 1. Calling Knowledge Base */}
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
              onChange={(e) => handleUpload(e, 'calling')}
              accept=".pdf,.docx,.txt,.csv,.xlsx,.xls"
              className="hidden"
            />
            <button
              onClick={() => callingFileRef.current?.click()}
              disabled={uploading !== null}
              className="btn-primary flex items-center gap-2 text-sm"
            >
              {uploading === 'calling' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
              {uploading === 'calling' ? 'Uploading...' : 'Upload'}
            </button>
          </div>
        </div>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
          Used when the AI agent makes phone calls. Upload FAQs, pricing notes, scripts, and company policies (PDF, DOCX, TXT).
        </p>
        <div className="border border-dashed border-gray-300 dark:border-gray-600 rounded-lg p-6 text-center hover:border-primary-400 dark:hover:border-primary-500 transition-colors cursor-pointer"
          onClick={() => callingFileRef.current?.click()}
        >
          <FileText className="w-10 h-10 text-gray-400 mx-auto mb-2" />
          <p className="text-sm text-gray-600 dark:text-gray-400">Drop files here or click to upload</p>
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">PDF, DOCX, TXT, CSV, XLSX</p>
        </div>
        {callingDocs.length > 0 && (
          <div className="mt-4">
            <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Documents ({callingDocs.length})</h3>
            <DocList docs={callingDocs} kbType="calling" />
          </div>
        )}
      </div>

      {/* 2. Chat Support Knowledge Base */}
      <div className="card">
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center gap-2">
            <MessageCircle className="w-5 h-5 text-primary-600" />
            <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Chat Support Knowledge Base</h2>
          </div>
          <div>
            <input
              type="file"
              ref={chatSupportFileRef}
              onChange={(e) => handleUpload(e, 'chat_support')}
              accept=".pdf,.docx,.txt,.csv,.xlsx,.xls"
              className="hidden"
            />
            <button
              onClick={() => chatSupportFileRef.current?.click()}
              disabled={uploading !== null}
              className="btn-primary flex items-center gap-2 text-sm"
            >
              {uploading === 'chat_support' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
              {uploading === 'chat_support' ? 'Uploading...' : 'Upload'}
            </button>
          </div>
        </div>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
          Used by the Customer Support embed chatbot on your website. Upload help docs, FAQs, and product info.
        </p>
        <div className="border border-dashed border-gray-300 dark:border-gray-600 rounded-lg p-6 text-center hover:border-primary-400 dark:hover:border-primary-500 transition-colors cursor-pointer"
          onClick={() => chatSupportFileRef.current?.click()}
        >
          <FileText className="w-10 h-10 text-gray-400 mx-auto mb-2" />
          <p className="text-sm text-gray-600 dark:text-gray-400">Drop files here or click to upload</p>
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">PDF, DOCX, TXT, CSV, XLSX</p>
        </div>
        {chatSupportDocs.length > 0 && (
          <div className="mt-4">
            <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Documents ({chatSupportDocs.length})</h3>
            <DocList docs={chatSupportDocs} kbType="chat_support" />
          </div>
        )}
      </div>

      {/* Test Knowledge Base */}
      <div className="card">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-white mb-3 flex items-center gap-2">
          <Search className="w-5 h-5 text-gray-500" />
          Test Knowledge Base
        </h3>
        <p className="text-sm text-gray-500 dark:text-gray-400 mb-4">
          Query to see what the AI knows. Choose which knowledge base to test.
        </p>
        <div className="flex flex-wrap gap-2 mb-3">
          <button
            onClick={() => setQueryKbType('calling')}
            className={cn(
              'px-3 py-1.5 rounded-lg text-sm font-medium flex items-center gap-1.5',
              queryKbType === 'calling'
                ? 'bg-primary-600 text-white'
                : 'bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600'
            )}
          >
            <Phone className="w-4 h-4" /> Calling
          </button>
          <button
            onClick={() => setQueryKbType('chat_support')}
            className={cn(
              'px-3 py-1.5 rounded-lg text-sm font-medium flex items-center gap-1.5',
              queryKbType === 'chat_support'
                ? 'bg-primary-600 text-white'
                : 'bg-gray-100 dark:bg-gray-700 text-gray-700 dark:text-gray-300 hover:bg-gray-200 dark:hover:bg-gray-600'
            )}
          >
            <MessageCircle className="w-4 h-4" /> Chat Support
          </button>
        </div>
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
