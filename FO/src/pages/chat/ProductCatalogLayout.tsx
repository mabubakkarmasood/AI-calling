import { useEffect, useState } from 'react';
import { NavLink, Outlet, useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, Loader2, Package, FileText, ShoppingCart, Link2, BookOpen } from 'lucide-react';
import toast from 'react-hot-toast';
import { productProjectApi } from '../../services/api';
import { cn } from '../../lib/utils';
import type { ProductProject } from '../../types';
import { usePlanFeatures } from '../../hooks/usePlanFeatures';

const tabs = [
  { name: 'Products', path: 'products', icon: Package, feature: 'products_catalog' },
  { name: 'Live API', path: 'live-api', icon: Link2, feature: 'products_catalog' },
  { name: 'Knowledge Base', path: 'knowledge-base', icon: FileText, feature: 'knowledge_base_ecommerce' },
  { name: 'Dictionary', path: 'dictionary', icon: BookOpen, feature: 'products_catalog' },
  { name: 'Order Settings', path: 'orders', icon: ShoppingCart, feature: 'ecommerce_orders' },
] as const;

export default function ProductCatalogLayout() {
  const { catalogId } = useParams<{ catalogId: string }>();
  const navigate = useNavigate();
  const { hasFeature } = usePlanFeatures();
  const [catalog, setCatalog] = useState<ProductProject | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!catalogId) return;
    loadCatalog();
  }, [catalogId]);

  const loadCatalog = async () => {
    try {
      const { data } = await productProjectApi.get(catalogId!);
      setCatalog(data);
    } catch {
      toast.error('Catalog not found');
      navigate('/chat/catalogs');
    } finally {
      setLoading(false);
    }
  };

  const visibleTabs = tabs.filter((t) => hasFeature(t.feature));

  if (loading) {
    return (
      <div className="flex flex-col items-center justify-center h-64 gap-3">
        <Loader2 className="w-10 h-10 text-primary-500 animate-spin" />
      </div>
    );
  }

  if (!catalog || !catalogId) return null;

  return (
    <div className="space-y-6">
      <button
        type="button"
        onClick={() => navigate('/chat/catalogs')}
        className="inline-flex items-center gap-2 text-sm text-gray-500 hover:text-gray-800 dark:hover:text-gray-200"
      >
        <ArrowLeft className="w-4 h-4" />
        All product catalogs
      </button>
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white">{catalog.name}</h1>
        {catalog.description && (
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">{catalog.description}</p>
        )}
      </div>
      <nav className="flex flex-wrap gap-2 border-b border-gray-200 dark:border-gray-700 pb-1">
        {visibleTabs.map((tab) => (
          <NavLink
            key={tab.path}
            to={`/chat/catalogs/${catalogId}/${tab.path}`}
            className={({ isActive }) =>
              cn(
                'inline-flex items-center gap-2 px-4 py-2.5 text-sm font-medium rounded-t-lg border-b-2 -mb-px transition-colors',
                isActive
                  ? 'border-primary-500 text-primary-700 dark:text-primary-300 bg-primary-50/50 dark:bg-primary-900/20'
                  : 'border-transparent text-gray-500 hover:text-gray-800 dark:hover:text-gray-200'
              )
            }
          >
            <tab.icon className="w-4 h-4" />
            {tab.name}
          </NavLink>
        ))}
      </nav>
      <Outlet context={{ catalog, reloadCatalog: loadCatalog }} />
    </div>
  );
}

export type ProductCatalogOutletContext = {
  catalog: ProductProject;
  reloadCatalog: () => Promise<void>;
};
