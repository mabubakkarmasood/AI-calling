import { useEffect, useState, useRef } from 'react';
import { useOutletContext, useParams } from 'react-router-dom';
import { Upload, FileText, Trash2, Loader2, File, Search, CheckCircle, AlertCircle } from 'lucide-react';
import toast from 'react-hot-toast';
import { documentApi } from '../../services/api';
import { handleApiError } from '../../utils/limitReached';
import { cn, formatDate, formatFileSize, getStatusColor } from '../../lib/utils';
import type { Document } from '../../types';
import type { ProductCatalogOutletContext } from './ProductCatalogLayout';

export default function CatalogKnowledgeBase() {
  const { catalogId } = useParams<{ catalogId: string }>();
  const { catalog } = useOutletContext<ProductCatalogOutletContext>();
  const [docs, setDocs] = useState<Document[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    loadDocs();
  }, [catalogId]);

  const loadDocs = async () => {
    if (!catalogId) return;
    try {
      const { data } = await documentApi.list('ecommerce', undefined, catalogId);
      setDocs(data.documents || []);
    } catch {
      toast.error('Failed to load documents');
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file || !catalogId) return;
    setUploading(true);
    try {
      await documentApi.upload(file, 'ecommerce', undefined, catalogId);
      toast.success('Document uploaded');
      loadDocs();
    } catch (err) {
      handleApiError(err, 'Upload failed');
    } finally {
      setUploading(false);
      if (fileRef.current) fileRef.current.value = '';
    }
  };

  return (
    <div className="space-y-4">
      <p className="text-sm text-gray-500">Store policies and FAQs for <strong>{catalog.name}</strong>.</p>
      <div className="card">
        <div className="flex justify-between mb-4">
          <h3 className="font-medium flex items-center gap-2"><FileText className="w-5 h-5" /> E-commerce documents</h3>
          <input ref={fileRef} type="file" className="hidden" accept=".pdf,.docx,.txt,.csv,.xlsx,.xls" onChange={handleUpload} />
          <button type="button" className="btn-primary flex items-center gap-2" onClick={() => fileRef.current?.click()} disabled={uploading}>
            {uploading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Upload className="w-4 h-4" />}
            Upload
          </button>
        </div>
        {loading ? (
          <Loader2 className="w-8 h-8 animate-spin mx-auto" />
        ) : docs.length === 0 ? (
          <p className="text-sm text-gray-500 text-center py-8">No documents yet.</p>
        ) : (
          docs.map((doc) => (
            <div key={doc.id} className="flex justify-between p-3 bg-gray-50 dark:bg-gray-800/50 rounded-lg mb-2">
              <div className="flex items-center gap-3">
                <File className="w-5 h-5 text-gray-400" />
                <div>
                  <p className="text-sm font-medium">{doc.original_filename}</p>
                  <p className="text-xs text-gray-500">{formatFileSize(doc.file_size)} · {doc.chunk_count} chunks</p>
                </div>
                <span className={cn('text-xs px-2 py-0.5 rounded-full', getStatusColor(doc.status))}>{doc.status}</span>
              </div>
              <button type="button" onClick={async () => { await documentApi.delete(doc.id); loadDocs(); }} className="text-red-500 p-2"><Trash2 className="w-4 h-4" /></button>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
