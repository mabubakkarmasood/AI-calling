import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { Plus, ShoppingBag, Loader2, Search, Package } from 'lucide-react';
import toast from 'react-hot-toast';
import { productProjectApi } from '../../services/api';
import { handleApiError } from '../../utils/limitReached';
import { cn, formatDate } from '../../lib/utils';
import type { ProductProject } from '../../types';

export default function ProductCatalogs() {
  const navigate = useNavigate();
  const [catalogs, setCatalogs] = useState<ProductProject[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [showCreate, setShowCreate] = useState(false);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [storeDomain, setStoreDomain] = useState('');

  useEffect(() => {
    loadCatalogs();
  }, [search]);

  const loadCatalogs = async () => {
    try {
      const { data } = await productProjectApi.list({ search: search || undefined, page_size: 100 });
      setCatalogs(data.projects || []);
    } catch {
      toast.error('Failed to load catalogs');
    } finally {
      setLoading(false);
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    if (!storeDomain.trim()) {
      toast.error('Store domain is required');
      return;
    }
    setCreating(true);
    try {
      const { data } = await productProjectApi.create({
        name: name.trim(),
        description: description.trim() || undefined,
        store_domain: storeDomain.trim(),
      });
      toast.success('Catalog created');
      setShowCreate(false);
      navigate(`/chat/catalogs/${data.id}/products`);
    } catch (err) {
      handleApiError(err, 'Failed to create catalog');
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex border-b border-gray-200 dark:border-gray-700 gap-6">
        <Link to="/chat" className="pb-3 text-sm font-medium text-gray-500 hover:text-gray-800 dark:hover:text-gray-200">
          Chat Agents
        </Link>
        <Link to="/chat/catalogs" className="pb-3 text-sm font-medium border-b-2 border-primary-500 text-primary-700 dark:text-primary-300">
          Product Catalogs
        </Link>
      </div>

      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white">Product Catalogs</h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Separate product stores per client — link catalogs to chat agents when needed.
          </p>
        </div>
        <button type="button" onClick={() => setShowCreate(true)} className="btn-primary flex items-center gap-2">
          <Plus className="w-4 h-4" />
          Create
        </button>
      </div>

      <div className="relative max-w-md">
        <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-400" />
        <input type="text" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search catalogs..." className="input-field pl-10" />
      </div>

      {loading ? (
        <div className="flex justify-center py-16"><Loader2 className="w-10 h-10 animate-spin text-primary-500" /></div>
      ) : catalogs.length === 0 ? (
        <div className="card border-dashed border-2 py-16 text-center">
          <ShoppingBag className="w-12 h-12 mx-auto text-gray-400 mb-4" />
          <p className="text-gray-500">No product catalogs yet.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4">
          {catalogs.map((c) => (
            <button
              key={c.id}
              type="button"
              onClick={() => navigate(`/chat/catalogs/${c.id}/products`)}
              className={cn('card text-left p-5 hover:border-primary-400 transition-all min-h-[130px] flex flex-col')}
            >
              <div className="flex items-center gap-3 mb-2">
                <div className="w-10 h-10 rounded-xl bg-emerald-100 dark:bg-emerald-900/40 flex items-center justify-center">
                  <Package className="w-5 h-5 text-emerald-600" />
                </div>
                <h3 className="font-semibold truncate">{c.name}</h3>
              </div>
              {c.store_domain && (
                <p className="text-[10px] text-gray-400 truncate mb-1">{c.store_domain}</p>
              )}
              <p className="text-xs text-gray-500 mt-auto pt-2 border-t border-gray-100 dark:border-gray-800">
                {c.product_count} products · {c.document_count} docs · {formatDate(c.created_at)}
              </p>
            </button>
          ))}
        </div>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50">
          <form onSubmit={handleCreate} className="bg-white dark:bg-gray-900 rounded-2xl p-6 w-full max-w-lg space-y-4 border border-gray-200 dark:border-gray-700">
            <h2 className="text-lg font-semibold">Create product catalog</h2>
            <input className="input-field" placeholder="Catalog name *" value={name} onChange={(e) => setName(e.target.value)} required />
            <input className="input-field" placeholder="Store domain * (https://mystore.com)" value={storeDomain} onChange={(e) => setStoreDomain(e.target.value)} required />
            <p className="text-xs text-gray-500 -mt-2">Locked after create — one website per catalog</p>
            <textarea className="input-field" placeholder="Description" rows={3} value={description} onChange={(e) => setDescription(e.target.value)} />
            <div className="flex justify-end gap-3">
              <button type="button" className="btn-secondary" onClick={() => setShowCreate(false)}>Cancel</button>
              <button type="submit" className="btn-primary" disabled={creating}>{creating ? 'Creating...' : 'Create'}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
