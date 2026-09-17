import { useState, useEffect, useRef } from 'react';
import { useParams } from 'react-router-dom';
import {
  Plus, Pencil, Trash2, Loader2, Package, X, Image as ImageIcon,
  Upload, FileSpreadsheet, Download, AlertTriangle, CheckSquare,
  ChevronLeft, ChevronRight, Search,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { handleApiError } from '../utils/limitReached';
import { productsApi } from '../services/api';
import { ProductVariantDisplay } from '../components/embed/ProductVariantDisplay';

interface Product {
  id: string;
  name: string;
  brand: string | null;
  description: string | null;
  image_url: string | null;
  store_url: string | null;
  store_product_id: string | null;
  price: number | null;
  discount_price: number | null;
  currency: string;
  audience: string | null;
  category: string | null;
  color: string | null;
  color_hex: string | null;
  size: string | null;
  cup_size: string | null;
  meta_keywords: string | null;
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
  brand: string;
  description: string;
  image_url: string;
  store_url: string;
  store_product_id: string;
  price: string;
  discount_price: string;
  currency: string;
  audience: string;
  category: string;
  color: string;
  color_hex: string;
  size: string;
  cup_size: string;
  meta_keywords: string;
  is_active: boolean;
}

const emptyForm: ProductForm = {
  name: '',
  brand: '',
  description: '',
  image_url: '',
  store_url: '',
  store_product_id: '',
  price: '',
  discount_price: '',
  currency: 'USD',
  audience: '',
  category: '',
  color: '',
  color_hex: '',
  size: '',
  cup_size: '',
  meta_keywords: '',
  is_active: true,
};

function formatProductVariant(
  color?: string | null,
  size?: string | null,
  cupSize?: string | null,
): string | null {
  const parts = [color?.trim(), size?.trim(), cupSize?.trim()].filter(Boolean) as string[];
  return parts.length ? parts.join(' · ') : null;
}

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

const PAGE_SIZE = 50;

export default function Products() {
  const { catalogId } = useParams<{ catalogId?: string }>();
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [showForm, setShowForm] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<ProductForm>(emptyForm);
  const [saving, setSaving] = useState(false);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [bulkDeleting, setBulkDeleting] = useState(false);
  const [deletingAll, setDeletingAll] = useState(false);
  const [showImportModal, setShowImportModal] = useState(false);
  const [importStep, setImportStep] = useState<'upload' | 'preview'>('upload');
  const [uploading, setUploading] = useState(false);
  const [preview, setPreview] = useState<ImportPreview | null>(null);
  const [pendingFile, setPendingFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    setPage(1);
  }, [catalogId]);

  useEffect(() => {
    const timer = window.setTimeout(() => setSearch(searchInput.trim()), 300);
    return () => window.clearTimeout(timer);
  }, [searchInput]);

  useEffect(() => {
    setPage(1);
  }, [search]);

  const loadProducts = async (opts?: { page?: number; search?: string }) => {
    const activePage = opts?.page ?? page;
    const activeSearch = opts?.search ?? search;
    setLoading(true);
    try {
      const { data } = await productsApi.list(catalogId, {
        page: activePage,
        page_size: PAGE_SIZE,
        search: activeSearch || undefined,
      });
      setProducts(data.products as unknown as Product[]);
      setTotal(data.total);
      setTotalPages(data.total_pages);
      setSelectedIds(new Set());
    } catch {
      toast.error('Failed to load products');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadProducts();
  }, [catalogId, page, search]);

  const openCreate = () => {
    setEditingId(null);
    setForm(emptyForm);
    setShowForm(true);
  };

  const openEdit = (p: Product) => {
    setEditingId(p.id);
    setForm({
      name: p.name,
      brand: p.brand || '',
      description: plainText(p.description),
      image_url: p.image_url || '',
      store_url: p.store_url || '',
      store_product_id: p.store_product_id || '',
      price: p.price != null ? String(p.price) : '',
      discount_price: p.discount_price != null ? String(p.discount_price) : '',
      currency: p.currency || 'USD',
      audience: p.audience || '',
      category: p.category || '',
      color: p.color || '',
      color_hex: p.color_hex || '',
      size: p.size || '',
      cup_size: p.cup_size || '',
      meta_keywords: p.meta_keywords || '',
      is_active: p.is_active,
    });
    setShowForm(true);
  };

  const saveProduct = async () => {
    if (!form.name.trim()) {
      toast.error('Product name is required');
      return;
    }
    if (catalogId && !form.store_product_id.trim()) {
      toast.error('Store product ID is required (your store product ID for price API and sync)');
      return;
    }
    setSaving(true);
    try {
      const parseOptionalPrice = (raw: string): number | null | undefined => {
        const trimmed = raw.trim();
        if (!trimmed) return null;
        const n = parseFloat(trimmed);
        return Number.isNaN(n) ? undefined : n;
      };
      const payload: Record<string, unknown> = {
        name: form.name.trim(),
        brand: form.brand.trim() || null,
        description: form.description.trim() || null,
        image_url: form.image_url.trim() || null,
        store_url: form.store_url.trim() || null,
        price: parseOptionalPrice(form.price),
        discount_price: parseOptionalPrice(form.discount_price),
        currency: form.currency,
        audience: form.audience.trim() || null,
        category: form.category.trim() || null,
        color: form.color.trim() || null,
        color_hex: form.color_hex.trim() || null,
        size: form.size.trim() || null,
        cup_size: form.cup_size.trim() || null,
        meta_keywords: form.meta_keywords.trim() || null,
        is_active: form.is_active,
      };
      if (catalogId) {
        payload.store_product_id = form.store_product_id.trim() || null;
      }
      if (editingId) {
        await productsApi.update(editingId, payload);
        toast.success('Product updated');
      } else {
        await productsApi.create({
          ...payload,
          ...(catalogId ? { product_project_id: catalogId } : {}),
        } as any);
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

  const handleDeleteAll = async () => {
    if (!catalogId || total === 0) return;
    const confirmed = confirm(
      `Delete ALL ${total.toLocaleString()} product(s) in this catalog?\n\nThis cannot be undone.`,
    );
    if (!confirmed) return;
    setDeletingAll(true);
    try {
      const { data } = await productsApi.deleteAll(catalogId);
      toast.success(data.message || `Deleted ${data.count} product(s)`);
      setPage(1);
      setSearchInput('');
      setSearch('');
      await loadProducts({ page: 1, search: '' });
    } catch (err: unknown) {
      handleApiError(err, 'Delete all failed');
    } finally {
      setDeletingAll(false);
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
      const { data } = await productsApi.uploadFile(pendingFile, preview.column_mapping, catalogId);
      toast.success(data.message || `Imported ${data.count} products`, { duration: 8000 });
      if (data.skipped_limit) {
        toast(
          `${data.skipped_limit} row(s) skipped — plan limit ${data.catalog_limit} products (${data.catalog_current}/${data.catalog_limit} in catalog).`,
          { duration: 10000 },
        );
      } else if (data.skipped_duplicate) {
        toast(`${data.skipped_duplicate} duplicate row(s) skipped`, { duration: 8000 });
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

  if (loading && products.length === 0) {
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
            Manage products in DB. Include <strong>store_product_id</strong> in CSV for Live API and price checks.
          </p>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {catalogId && total > 0 && (
            <button
              type="button"
              onClick={handleDeleteAll}
              disabled={deletingAll || bulkDeleting}
              className="px-4 py-2 border border-red-300 dark:border-red-800 text-red-700 dark:text-red-300 rounded-lg hover:bg-red-50 dark:hover:bg-red-900/20 text-sm font-medium flex items-center gap-2 disabled:opacity-50"
            >
              {deletingAll ? <Loader2 className="w-4 h-4 animate-spin" /> : <Trash2 className="w-4 h-4" />}
              Delete all ({total.toLocaleString()})
            </button>
          )}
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
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Brand</label>
                <input
                  type="text"
                  value={form.brand}
                  onChange={(e) => setForm({ ...form, brand: e.target.value })}
                  placeholder="e.g. Acme, L'Oréal, SilkSoft"
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm"
                />
                <p className="text-xs text-gray-500 mt-1">
                  Used for catalog search and live chat product matching. Also supported in CSV import as <code className="text-xs">brand</code> column.
                </p>
              </div>
              {catalogId && (
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Store product ID *</label>
                  <input
                    type="text"
                    value={form.store_product_id}
                    onChange={(e) => setForm({ ...form, store_product_id: e.target.value })}
                    placeholder="e.g. 7761"
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm font-mono"
                  />
                  <p className="text-xs text-gray-500 mt-1">
                    Your store&apos;s own product ID. Used for live price API, add/update/delete sync, and checkout — not the Advancall UUID.
                  </p>
                </div>
              )}
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Description</label>
                <textarea value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" rows={3} />
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Meta keywords</label>
                <input
                  type="text"
                  value={form.meta_keywords}
                  onChange={(e) => setForm({ ...form, meta_keywords: e.target.value })}
                  placeholder="optional, e.g. lotion, brightening, dry skin"
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm"
                />
                <p className="text-xs text-gray-500 mt-1">
                  Extra search words when they are not in the product title. Comma-separated. Stored as meta keywords for catalog search.
                </p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Image URL</label>
                <input type="url" value={form.image_url} onChange={(e) => setForm({ ...form, image_url: e.target.value })}
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
                {form.image_url && <ProductImage url={form.image_url} alt="Preview" />}
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Store / website link</label>
                <input type="url" value={form.store_url} onChange={(e) => setForm({ ...form, store_url: e.target.value })}
                  placeholder="https://yourstore.com/product/..."
                  className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
                <p className="text-xs text-gray-500 mt-1">Product page on your store. Used for Buy now and View on Website in chat.</p>
              </div>
              {catalogId && (
                <div className="rounded-lg border border-violet-200 dark:border-violet-800 bg-violet-50/50 dark:bg-violet-900/20 px-3 py-2 text-xs text-violet-900 dark:text-violet-200">
                  <strong>Buy now:</strong> enable it in Order Settings, then add this store link for each product.
                </div>
              )}
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Price (catalog)</label>
                  <input type="number" step="0.01" value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })}
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Discount price</label>
                  <input type="number" step="0.01" value={form.discount_price} onChange={(e) => setForm({ ...form, discount_price: e.target.value })}
                    placeholder="Optional sale price"
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Audience</label>
                  <select value={form.audience} onChange={(e) => setForm({ ...form, audience: e.target.value })}
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm">
                    <option value="">Auto (from title)</option>
                    <option value="women">Women</option>
                    <option value="men">Men</option>
                    <option value="unisex">Unisex</option>
                    <option value="kids">Kids</option>
                  </select>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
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
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Color</label>
                  <input type="text" value={form.color} onChange={(e) => setForm({ ...form, color: e.target.value })}
                    placeholder="e.g. Navy"
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Color swatch (hex)</label>
                  <div className="flex gap-2">
                    <input
                      type="color"
                      value={/^#[0-9A-Fa-f]{6}$/.test(form.color_hex) ? form.color_hex : '#808080'}
                      onChange={(e) => setForm({ ...form, color_hex: e.target.value.toUpperCase() })}
                      className="w-10 h-10 rounded border border-gray-300 dark:border-gray-600 cursor-pointer shrink-0"
                      title="Pick swatch color for website chat"
                    />
                    <input
                      type="text"
                      value={form.color_hex}
                      onChange={(e) => setForm({ ...form, color_hex: e.target.value })}
                      placeholder="#DC2626"
                      className="flex-1 px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm font-mono"
                    />
                  </div>
                  <p className="text-xs text-gray-500 mt-1">Website chat shows this dot instead of the color name. Presets apply if empty.</p>
                </div>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Size</label>
                  <input type="text" value={form.size} onChange={(e) => setForm({ ...form, size: e.target.value })}
                    placeholder="e.g. M"
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
                </div>
                <div>
                  <label className="block text-sm font-medium text-gray-700 dark:text-gray-300 mb-1">Second size</label>
                  <input type="text" value={form.cup_size} onChange={(e) => setForm({ ...form, cup_size: e.target.value })}
                    placeholder="optional, e.g. width D"
                    className="w-full px-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-700 text-gray-900 dark:text-white text-sm" />
                </div>
              </div>
              <p className="text-xs text-gray-500 -mt-2">
                One row = one sellable SKU — enter a single color and size per product. Add more variants as separate rows with the same name. Size can be S/M/L, a number, a capacity, or anything your store uses. Use second size only if your products need two size dimensions. List only combos you stock.
              </p>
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
                  Upload CSV or XLSX. Include <strong>store_product_id</strong> (your store&apos;s product ID). AI maps columns before import.
                </p>
                <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
                  One CSV row = one sellable SKU. List only combos you stock — e.g. if Green has no M/L, omit those rows instead of padding a full color×size grid.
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
                        {sp.store_product_id ? (
                          <div className="text-violet-600 dark:text-violet-400 font-mono">ID: {String(sp.store_product_id)}</div>
                        ) : (
                          <div className="text-amber-600">No store product ID</div>
                        )}
                        {formatProductVariant(String(sp.color || ''), String(sp.size || ''), String(sp.cup_size || '')) && (
                          <div className="text-gray-600">{formatProductVariant(String(sp.color || ''), String(sp.size || ''), String(sp.cup_size || ''))}</div>
                        )}
                        <div className="text-gray-500 truncate">{plainText(String(sp.description || '')) || '—'}</div>
                        {sp.meta_keywords ? (
                          <div className="text-emerald-700 dark:text-emerald-400 truncate">
                            Meta keywords: {String(sp.meta_keywords)}
                          </div>
                        ) : null}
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
      <div className="flex flex-col gap-3">
        <div className="flex flex-col sm:flex-row sm:items-center gap-3">
          <div className="relative flex-1 max-w-md">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-gray-400" />
            <input
              type="search"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search name, brand, store ID, category..."
              className="w-full pl-9 pr-3 py-2 border border-gray-300 dark:border-gray-600 rounded-lg bg-white dark:bg-gray-800 text-sm text-gray-900 dark:text-white"
            />
          </div>
          <p className="text-sm text-gray-500 dark:text-gray-400 shrink-0">
            {total.toLocaleString()} product{total === 1 ? '' : 's'}
            {search ? ` matching "${search}"` : ''}
          </p>
        </div>

        {products.length > 0 && (
          <div className="flex items-center justify-between flex-wrap gap-3">
            <p className="text-sm text-gray-500 dark:text-gray-400">
              Page {page} of {totalPages}
            </p>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page <= 1 || loading}
                className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-lg disabled:opacity-50 flex items-center gap-1 bg-white dark:bg-gray-800"
              >
                <ChevronLeft className="w-4 h-4" /> Previous
              </button>
              <button
                type="button"
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page >= totalPages || loading}
                className="px-3 py-1.5 text-sm border border-gray-300 dark:border-gray-600 rounded-lg disabled:opacity-50 flex items-center gap-1 bg-white dark:bg-gray-800"
              >
                Next <ChevronRight className="w-4 h-4" />
              </button>
              {loading && <Loader2 className="w-4 h-4 animate-spin text-gray-400" />}
            </div>
          </div>
        )}
      </div>

      {products.length === 0 ? (
        <div className="text-center py-16 bg-white dark:bg-gray-800 rounded-xl border border-gray-200 dark:border-gray-700">
          <Package className="w-12 h-12 mx-auto text-gray-400 mb-3" />
          <h3 className="text-lg font-medium text-gray-900 dark:text-white">
            {search ? 'No products match your search' : 'No products yet'}
          </h3>
          <p className="text-gray-500 dark:text-gray-400 mt-1 mb-4">
            {search
              ? 'Try a different name, store ID, or category.'
              : 'Add products manually or bulk import from CSV/XLSX.'}
          </p>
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
              Select all on this page ({products.length})
            </label>
            {selectedIds.size > 0 && (
              <span className="text-sm text-gray-500 dark:text-gray-400">
                {selectedIds.size} selected on this page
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
                  {p.brand && (
                    <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5 pl-6">{p.brand}</p>
                  )}
                  <div className="pl-6 mt-1">
                    <ProductVariantDisplay product={p} />
                  </div>
                  {catalogId && p.store_product_id && (
                    <p className="text-xs font-mono text-violet-600 dark:text-violet-400 mt-1 pl-6">
                      ID: {p.store_product_id}
                    </p>
                  )}
                  {catalogId && !p.store_product_id && (
                    <p className="text-xs text-amber-600 dark:text-amber-400 mt-1 pl-6">
                      Missing store product ID
                    </p>
                  )}
                  {p.description && (
                    <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 line-clamp-2">{plainText(p.description)}</p>
                  )}
                  <div className="flex items-center justify-between mt-3">
                    {p.price != null ? (
                      p.discount_price != null && p.discount_price > 0 && p.discount_price < p.price ? (
                        <span className="text-sm tabular-nums flex items-baseline gap-2">
                          <span className="text-red-500 line-through">{p.currency} {p.price.toFixed(2)}</span>
                          <span className="font-bold text-gray-900 dark:text-white">{p.currency} {p.discount_price.toFixed(2)}</span>
                        </span>
                      ) : (
                        <span className="text-sm font-bold text-primary-600 dark:text-primary-400">
                          {p.currency} {p.price.toFixed(2)}
                        </span>
                      )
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
