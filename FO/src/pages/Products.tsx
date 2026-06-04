import { useState, useEffect, useRef } from 'react';
import {
  Plus, Pencil, Trash2, Loader2, Package, X, Image as ImageIcon,
  Upload, FileSpreadsheet, Download, AlertTriangle, CheckSquare,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { handleApiError } from '../utils/limitReached';
import { productsApi } from '../services/api';

interface Product {
  id: string;
  name: string;
  description: string | null;
  image_url: string | null;
  price: number | null;
  currency: string;
  category: string | null;
  is_active: boolean;
  sort_order: number;
  created_at: string | null;
}

interface ImportPreview {
  filename: string;
  total_rows: number;
  column_mapping: Record<string, string>;
  mapping_summary: string;
  sample_products: Array<Record<string, unknown>>;
  warnings: string[];
}

interface ProductForm {
  name: string;
  description: string;
  image_url: string;
  price: string;
  currency: string;
  category: string;
  is_active: boolean;
}

const emptyForm: ProductForm = {
  name: '',
  description: '',
  image_url: '',
  price: '',
  currency: 'USD',
  category: '',
  is_active: true,
};

function plainText(s: string | null | undefined): string {
  if (!s) return '';
  return s.replace(/<[^>]*>/g, ' ').replace(/\s+/g, ' ').trim();
}

function ProductImage({ url, alt }: { url: string | null; alt: string }) {
  const [failed, setFailed] = useState(false);
  if (!url || failed) {
    return (
      <div className="w-full h-40 bg-gray-100 dark:bg-gray-700 flex items-center justify-center">
        <ImageIcon className="w-10 h-10 text-gray-400" />
      </div>
    );
  }
  return (
    <img
      src={url}
      alt={alt}
      loading="lazy"
      className="w-full h-40 object-cover"
      onError={() => setFailed(true)}
    />
  );
}

export default function Products() {
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<ProductForm>(emptyForm);
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [bulkDeleting, setBulkDeleting] = useState(false);
  const [showImportModal, setShowImportModal] = useState(false);
  const [importStep, setImportStep] = useState<'upload' | 'preview'>('upload');
  const [uploading, setUploading] = useState(false);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    loadProducts();
  }, []);

  const loadProducts = async () => {
    try {
      const { data } = await productsApi.list();
      setProducts(data);
      setSelectedIds(new Set());
    } catch {
      toast.error('Failed to load products');
    } finally {
      setLoading(false);
    }
  };

  const openCreate = () => {
    setEditingId(null);
    setForm(emptyForm);
    setShowForm(true);
  };

  const openEdit = (p: Product) => {
    setEditingId(p.id);
    setForm({
      name: p.name,
      description: plainText(p.description),
      image_url: p.image_url || '',
      price: p.price != null ? String(p.price) : '',
      currency: p.currency || 'USD',
      category: p.category || '',
      is_active: p.is_active,
    });
    setShowForm(true);
  };

  const saveProduct = async () => {
    if (!form.name.trim()) {
      toast.error('Product name is required');
      return;
    }
    setSaving(true);
    try {
      const payload = {
        name: form.name.trim(),
        description: form.description.trim() || undefined,
        image_url: form.image_url.trim() || undefined,
        price: form.price ? parseFloat(form.price) : undefined,
        currency: form.currency,
        category: form.category.trim() || undefined,
        is_active: form.is_active,
      };
      if (editingId) {
        await productsApi.update(editingId, payload);
        toast.success('Product updated');
      } else {
        await productsApi.create(payload as any);
        toast.success('Product created');
      }
      setShowForm(false);
      loadProducts();
    } catch {
      toast.error('Failed to save product');
    } finally {
      setSaving(false);
    }
  };

  const allSelected = products.length > 0 && products.every((p) => selectedIds.has(p.id));

  const toggleSelectAll = () => {
    if (allSelected) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(products.map((p) => p.id)));
    }
  };

  const toggleSelect = (id: string) => {
    const next = new Set(selectedIds);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSelectedIds(next);
  };

  const handleBulkDelete = async () => {
    if (selectedIds.size === 0) return;
    if (!confirm(`Delete ${selectedIds.size} selected product(s)? This cannot be undone.`)) return;
    setBulkDeleting(true);
    try {
      const { data } = await productsApi.bulkDelete(Array.from(selectedIds));
      toast.success(data.message || `Deleted ${data.count} product(s)`);
      await loadProducts();
    } catch (err: unknown) {
      handleApiError(err, 'Bulk delete failed');
    } finally {
      setBulkDeleting(false);
    }
  };

  const deleteProduct = async (id: string) => {
    if (!confirm('Delete this product?')) return;
    setDeletingId(id);
    try {
      await productsApi.delete(id);
      toast.success('Product deleted');
      loadProducts();
    } catch {
      toast.error('Failed to delete product');
    } finally {
      setDeletingId(null);
    }
  };

  const toggleActive = async (p: Product) => {
    try {
      await productsApi.update(p.id, { is_active: !p.is_active });
      loadProducts();
    } catch {
      toast.error('Failed to update product');
    }
  };

  const resetImportModal = () => {
    setShowImportModal(false);
    setImportStep('upload');
    setPreview(null);
    setPendingFile(null);
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleFileSelect = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const ext = file.name.split('.').pop()?.toLowerCase() || '';
    if (!['csv', 'xlsx', 'xls'].includes(ext)) {
      toast.error('Only CSV and XLSX files are supported');
      return;
    }
    setUploading(true);
    setPendingFile(file);
    try {
      const { data } = await productsApi.previewUpload(file);
      setPreview(data);
      setImportStep('preview');
    } catch (err: any) {
      const detail = err.response?.data?.detail;
      toast.error(typeof detail === 'string' ? detail : 'Failed to analyze file', { duration: 8000 });
      setPendingFile(null);
    } finally {
      setUploading(false);
    }
  };

  const confirmImport = async () => {
    if (!pendingFile || !preview) return;
    setUploading(true);
    try {
      const { data } = await productsApi.uploadFile(pendingFile, preview.column_mapping);
      toast.success(data.message || `Imported ${data.count} products`, { duration: 8000 });
      if (data.skipped_limit) {
        toast(
          `${data.skipped_limit} row(s) skipped — plan limit ${data.catalog_limit} products (${data.catalog_current}/${data.catalog_limit} in catalog).`,
          { icon: '⚠️', duration: 10000 },
        );
      } else if (data.skipped_duplicate) {
        toast(`${data.skipped_duplicate} duplicate row(s) skipped`, { icon: 'ℹ️' });
      }
      resetImportModal();
      loadProducts();
    } catch (err: unknown) {
      const ax = err as { code?: string };
      if (ax.code === 'ECONNABORTED') {
        toast.error('Import timed out. Try a smaller file.', { duration: 8000 });
      } else {
        handleApiError(err, 'File import failed', { duration: 8000 });
      }
    } finally {
      setUploading(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <Loader2 className="w-8 h-8 animate-spin text-gray-400" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Product Catalog</h1>
          <p className="text-gray-500 dark:text-gray-400 mt-1">
            Manage products for chat, WhatsApp, and e-commerce calls.
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <button
            onClick={() => { setShowImportModal(true); setImportStep('upload'); setPreview(null); }}
            className="px-4 py-2 border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-300 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 text-sm font-medium flex items-center gap-2"
          >
            <Upload className="w-4 h-4" /> Bulk Import
          </button>
          <button
            onClick={openCreate}
            className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 text-sm font-medium flex items-center gap-2"
          >
            <Plus className="w-4 h-4" /> Add Product
          </button>
        </div>
      </div>

      {/* Product Form Modal */}
      {showForm && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" onClick={() => setShowForm(false)}>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-xl w-full max-w-lg p-6 mx-4 max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-gray-900 dark:text-white">
                {editingId ? 'Edit Product' : 'Add Product'}
              </h2>
              <button onClick={() => setShowForm(false)} className="text-gray-400 hover:text-gray-600">
                <X className="w-5 h-5" />
              </button>
            </div>
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Name *</label>
                <input type="text" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Description</label>
                <textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" rows={3} />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Image URL</label>
                <input type="url" value={form.image_url} onChange={(e) => setForm({ ...form, image_url: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
                {form.image_url && <ProductImage url={form.image_url} alt="Preview" />}
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Price (catalog)</label>
                  <input type="number" step="0.01" value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })}
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Currency</label>
                  <select value={form.currency} onChange={(e) => setForm({ ...form, currency: e.target.value })}
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm">
                    <option value="USD">USD</option>
                    <option value="EUR">EUR</option>
                    <option value="GBP">GBP</option>
                    <option value="INR">INR</option>
                    <option value="AED">AED</option>
                    <option value="SAR">SAR</option>
                    <option value="PKR">PKR</option>
                  </select>
                </div>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Category</label>
                <input type="text" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
              </div>
              <div className="flex items-center gap-3">
                <input type="checkbox" checked={form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} className="rounded" />
                <span className="text-sm text-gray-700 dark:text-gray-300">Active (visible in widget)</span>
              </div>
            </div>
            <div className="flex justify-end gap-3 mt-6">
              <button onClick={() => setShowForm(false)} className="px-4 py-2 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg text-sm">Cancel</button>
              <button onClick={saveProduct} disabled={saving} className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 text-sm font-medium flex items-center gap-2">
                {saving && <Loader2 className="w-4 h-4 animate-spin" />}
                {editingId ? 'Update' : 'Create'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Bulk Import Modal */}
      {showImportModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={() => !uploading && resetImportModal()}>
          <div className="bg-white dark:bg-gray-800 rounded-xl shadow-xl w-full max-w-2xl p-6 max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-lg font-semibold text-gray-900 dark:text-white">
                {importStep === 'preview' ? 'Review Import' : 'Bulk Import Products'}
              </h2>
              <button onClick={() => !uploading && resetImportModal()} disabled={uploading} className="text-gray-400 hover:text-gray-600">
                <X className="w-5 h-5" />
              </button>
            </div>

            {importStep === 'upload' && (
              <>
                <p className="text-sm text-gray-600 dark:text-gray-400 mb-3">
                  Upload CSV or XLSX. AI will detect columns (name, price, image, description) before import.
                </p>
                <a href="/products-import-example.csv" download="products-import-example.csv"
                  className="inline-flex items-center gap-1.5 text-sm text-primary-600 dark:text-primary-400 hover:underline mb-4">
                  <Download className="w-4 h-4" /> Download example CSV
                </a>
                <input type="file" ref={fileInputRef} onChange={handleFileSelect} accept=".csv,.xlsx,.xls" className="hidden" />
                <button onClick={() => fileInputRef.current?.click()} disabled={uploading}
                  className="w-full border-2 border-dashed border-gray-300 dark:border-gray-600 hover:border-primary-400 rounded-lg p-6 text-center">
                  {uploading ? (
                    <>
                      <Loader2 className="w-8 h-8 text-primary-500 mx-auto animate-spin" />
                      <p className="text-sm text-gray-600 dark:text-gray-400 mt-2">Analyzing columns with AI...</p>
                    </>
                  ) : (
                    <>
                      <FileSpreadsheet className="w-8 h-8 text-gray-400 mx-auto" />
                      <p className="text-sm text-gray-600 dark:text-gray-400 mt-2">Click to upload CSV or XLSX</p>
                    </>
                  )}
                </button>
              </>
            )}

            {importStep === 'preview' && preview && (
              <>
                <p className="text-sm text-gray-600 dark:text-gray-400 mb-3">
                  <strong>{preview.filename}</strong> — {preview.total_rows.toLocaleString()} rows found.
                </p>

                {preview.warnings.length > 0 && (
                  <div className="mb-4 p-3 bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-lg">
                    <div className="flex items-center gap-2 text-amber-800 dark:text-amber-300 text-sm font-medium mb-2">
                      <AlertTriangle className="w-4 h-4" /> Import notes
                    </div>
                    <ul className="text-xs text-amber-700 dark:text-amber-400 space-y-1 list-disc list-inside">
                      {preview.warnings.map((w, i) => <li key={i}>{w}</li>)}
                    </ul>
                  </div>
                )}

                <div className="mb-4">
                  <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Column mapping</h3>
                  <div className="text-xs font-mono bg-gray-50 dark:bg-gray-900 rounded-lg p-3 max-h-32 overflow-y-auto">
                    {Object.entries(preview.column_mapping).map(([col, field]) => (
                      <div key={col}><span className="text-gray-500">{col}</span> → <span className="text-primary-600">{field}</span></div>
                    ))}
                  </div>
                </div>

                <div className="mb-4">
                  <h3 className="text-sm font-medium text-gray-700 dark:text-gray-300 mb-2">Sample products</h3>
                  <div className="space-y-2 max-h-48 overflow-y-auto">
                    {preview.sample_products.map((sp, i) => (
                      <div key={i} className="text-xs border border-gray-200 dark:border-gray-700 rounded-lg p-2">
                        <div className="font-medium">{String(sp.name || '—')}</div>
                        <div className="text-gray-500 truncate">{plainText(String(sp.description || '')) || '—'}</div>
                        <div className="text-primary-600">{sp.price != null ? `${sp.currency || 'USD'} ${sp.price}` : 'No price'}</div>
                        {sp.image_url ? <div className="text-gray-400 truncate">{String(sp.image_url)}</div> : <div className="text-amber-600">No image URL</div>}
                      </div>
                    ))}
                  </div>
                </div>

                <div className="flex justify-end gap-3">
                  <button onClick={() => { setImportStep('upload'); setPreview(null); setPendingFile(null); }}
                    disabled={uploading} className="px-4 py-2 text-gray-700 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-700 rounded-lg text-sm">
                    Back
                  </button>
                  <button onClick={confirmImport} disabled={uploading}
                    className="px-4 py-2 bg-primary-600 text-white rounded-lg hover:bg-primary-700 disabled:opacity-50 text-sm font-medium flex items-center gap-2">
                    {uploading && <Loader2 className="w-4 h-4 animate-spin" />}
                    Confirm import
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}

      {/* Product Grid */}
      {products.length === 0 ? (
        <div className="text-center py-16 bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700">
          <Package className="w-12 h-12 mx-auto text-gray-400 mb-3" />
          <h3 className="text-lg font-medium text-gray-900 dark:text-white">No products yet</h3>
          <p className="text-gray-500 dark:text-gray-400 mt-1 mb-4">Add products manually or bulk import from CSV/XLSX.</p>
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between flex-wrap gap-3 px-1">
            <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300 cursor-pointer select-none">
              <input
                type="checkbox"
                checked={allSelected}
                ref={(el) => {
                  if (el) el.indeterminate = selectedIds.size > 0 && !allSelected;
                }}
                onChange={toggleSelectAll}
                className="rounded border-gray-300 dark:border-gray-600"
              />
              Select all ({products.length})
            </label>
            {selectedIds.size > 0 && (
              <span className="text-sm text-gray-500 dark:text-gray-400">
                {selectedIds.size} selected
              </span>
            )}
          </div>

          {selectedIds.size > 0 && (
            <div className="flex items-center justify-between flex-wrap gap-3 p-3 bg-primary-50 dark:bg-primary-900/20 border border-primary-200 dark:border-primary-800 rounded-lg">
              <span className="text-sm font-medium text-primary-800 dark:text-primary-200">
                <CheckSquare className="w-4 h-4 inline mr-1" />
                {selectedIds.size} product{selectedIds.size > 1 ? 's' : ''} selected
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setSelectedIds(new Set())}
                  disabled={bulkDeleting}
                  className="px-3 py-1.5 text-sm text-gray-700 dark:text-gray-300 hover:bg-white/60 dark:hover:bg-gray-700 rounded-lg"
                >
                  Clear selection
                </button>
                <button
                  type="button"
                  onClick={handleBulkDelete}
                  disabled={bulkDeleting}
                  className="px-4 py-1.5 text-sm font-medium text-white bg-red-600 hover:bg-red-700 rounded-lg disabled:opacity-50 flex items-center gap-2"
                >
                  {bulkDeleting ? <Loader2 className="w-4 h-4 animate-spin" /> : <Trash2 className="w-4 h-4" />}
                  Delete selected
                </button>
              </div>
            </div>
          )}

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {products.map((p) => (
              <div
                key={p.id}
                className={`bg-white dark:bg-gray-800 rounded-xl border overflow-hidden ${
                  selectedIds.has(p.id)
                    ? 'ring-2 ring-primary-500 border-primary-300 dark:border-primary-600'
                    : p.is_active
                      ? 'border-gray-200 dark:border-gray-700'
                      : 'border-gray-200 dark:border-gray-700 opacity-60'
                }`}
              >
                <div className="relative">
                  <div className="absolute top-2 left-2 z-10">
                    <input
                      type="checkbox"
                      checked={selectedIds.has(p.id)}
                      onChange={() => toggleSelect(p.id)}
                      className="w-4 h-4 rounded border-gray-300 bg-white shadow"
                      aria-label={`Select ${p.name}`}
                    />
                  </div>
                  <ProductImage url={p.image_url} alt={p.name} />
                </div>
                <div className="p-4">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="text-sm font-semibold text-gray-900 dark:text-white pl-6">{p.name}</h3>
                    {!p.is_active && <span className="text-xs px-1.5 py-0.5 bg-gray-100 dark:bg-gray-700 text-gray-500 rounded">Inactive</span>}
                  </div>
                  {p.description && (
                    <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 line-clamp-2">{plainText(p.description)}</p>
                  )}
                  <div className="flex items-center justify-between mt-3">
                    {p.price != null ? (
                      <span className="text-sm font-bold text-primary-600 dark:text-primary-400">
                        {p.currency} {p.price.toFixed(2)}
                      </span>
                    ) : <span />}
                    {p.category && <span className="text-xs text-gray-500 bg-gray-100 dark:bg-gray-700 px-2 py-0.5 rounded-full">{p.category}</span>}
                  </div>
                  <div className="flex items-center gap-2 mt-3 pt-3 border-t border-gray-100 dark:border-gray-700">
                    <button onClick={() => openEdit(p)} className="flex-1 px-3 py-1.5 text-xs font-medium text-gray-700 dark:text-gray-300 bg-gray-100 dark:bg-gray-700 hover:bg-gray-200 rounded-lg flex items-center justify-center gap-1">
                      <Pencil className="w-3 h-3" /> Edit
                    </button>
                    <button onClick={() => toggleActive(p)} className={`px-3 py-1.5 text-xs font-medium rounded-lg ${p.is_active ? 'text-amber-700 bg-amber-100' : 'text-emerald-700 bg-emerald-100'}`}>
                      {p.is_active ? 'Hide' : 'Show'}
                    </button>
                    <button onClick={() => deleteProduct(p.id)} disabled={deletingId === p.id} className="px-3 py-1.5 text-xs font-medium text-red-700 bg-red-100 rounded-lg disabled:opacity-50">
                      {deletingId === p.id ? <Loader2 className="w-3 h-3 animate-spin" /> : <Trash2 className="w-3 h-3" />}
                    </button>
                  </div>
                </div>
              </div>
          ))}
        </div>
        </>
      )}
    </div>
  );
}
