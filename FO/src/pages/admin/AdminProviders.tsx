import { useEffect, useState } from 'react';
import { Building2, RefreshCw } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';

interface FeatureDisplay {
  feature_key: string;
  label: string;
  category: string | null;
  description?: string | null;
}

interface Provider {
  id: string;
  slug: string;
  name: string;
  description?: string | null;
  website_url?: string | null;
  features_served: string[];
  features_display?: FeatureDisplay[];
  sort_order: number;
  is_active: boolean;
}

export default function AdminProviders() {
  const [list, setList] = useState<Provider[]>([]);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);

  const load = () => {
    setLoading(true);
    adminApi
      .getServiceProviders()
      .then(({ data }) => setList(data || []))
      .catch(() => toast.error('Failed to load providers'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const seedMissing = async () => {
    setSyncing(true);
    try {
      const { data } = await adminApi.seedMissingServiceProviders();
      const added = (data as { added?: number })?.added ?? 0;
      const updated = (data as { updated?: number })?.updated ?? 0;
      if (added > 0 || updated > 0) {
        toast.success(
          `Providers synced (added ${added}, updated ${updated}) — includes ElevenLabs when missing`,
        );
      } else toast('All catalog providers already exist');
      load();
    } catch {
      toast.error('Sync failed');
    } finally {
      setSyncing(false);
    }
  };

  if (loading) {
    return (
      <div className="flex justify-center py-16">
        <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <Building2 className="w-7 h-7 text-amber-500" /> Providers
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 max-w-2xl">
            Vendors that power parts of the platform (Twilio, Zoho, Google, CRMs, SendGrid, …). This list is{' '}
            <strong className="text-gray-700 dark:text-gray-300">read-only</strong> and loaded from the database. For each
            provider, only the <strong className="text-gray-700 dark:text-gray-300">feature modules</strong> linked to that
            vendor are shown; names and categories come from <strong className="text-gray-700 dark:text-gray-300">Modules</strong>{' '}
            (<code className="text-xs">feature_module_properties</code>) when available.
          </p>
        </div>
        <button
          type="button"
          onClick={seedMissing}
          disabled={syncing}
          className="btn-secondary flex items-center gap-2 text-sm shrink-0"
          title="Inserts missing vendors (ElevenLabs, CRMs, SendGrid, …) and refreshes feature links on existing rows"
        >
          <RefreshCw className={`w-4 h-4 ${syncing ? 'animate-spin' : ''}`} />
          {syncing ? 'Syncing…' : 'Add missing providers'}
        </button>
      </div>

      <div className="bg-white dark:bg-gray-800/80 rounded-2xl border border-gray-200/60 dark:border-gray-700/60 overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-gray-200 dark:border-gray-700 text-left text-gray-500">
              <th className="py-3 px-4">Provider</th>
              <th className="py-3 px-4">Website</th>
              <th className="py-3 px-4 w-24">Status</th>
              <th className="py-3 px-4 min-w-[280px]">Modules / features using this provider</th>
            </tr>
          </thead>
          <tbody>
            {list.length === 0 ? (
              <tr>
                <td colSpan={4} className="py-8 px-4 text-center text-gray-500 text-sm">
                  No providers in the database yet. Use <strong>Add missing providers</strong> above, or run the initial seed on the server.
                </td>
              </tr>
            ) : (
              list.map((p) => {
                const rows =
                  p.features_display && p.features_display.length > 0
                    ? p.features_display
                    : (p.features_served || []).map((feature_key) => ({
                        feature_key,
                        label: feature_key,
                        category: null as string | null,
                      }));
                return (
                  <tr key={p.id} className="border-b border-gray-100 dark:border-gray-800 align-top">
                    <td className="py-3 px-4">
                      <p className="font-medium text-gray-900 dark:text-white">{p.name}</p>
                      <code className="text-[10px] text-gray-400">{p.slug}</code>
                      {p.description && (
                        <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 max-w-xs">{p.description}</p>
                      )}
                    </td>
                    <td className="py-3 px-4">
                      {p.website_url ? (
                        <a
                          href={p.website_url}
                          target="_blank"
                          rel="noreferrer"
                          className="text-amber-600 dark:text-amber-400 hover:underline"
                        >
                          {p.website_url.replace(/^https?:\/\//, '')}
                        </a>
                      ) : (
                        '—'
                      )}
                    </td>
                    <td className="py-3 px-4">
                      <span
                        className={`text-xs font-medium px-2 py-0.5 rounded-full ${
                          p.is_active
                            ? 'bg-emerald-100/80 dark:bg-emerald-900/30 text-emerald-800 dark:text-emerald-200'
                            : 'bg-gray-100 dark:bg-gray-700 text-gray-500'
                        }`}
                      >
                        {p.is_active ? 'Active' : 'Inactive'}
                      </span>
                    </td>
                    <td className="py-3 px-4">
                      {rows.length === 0 ? (
                        <span className="text-xs text-gray-400">—</span>
                      ) : (
                        <ul className="space-y-1.5">
                          {rows.map((f) => (
                            <li key={f.feature_key} className="text-xs">
                              <span className="text-gray-900 dark:text-gray-100 font-medium">{f.label}</span>
                              {f.category ? (
                                <span className="text-gray-400 ml-1.5">· {f.category}</span>
                              ) : null}
                              <code className="block text-[10px] text-gray-400 font-mono mt-0.5">{f.feature_key}</code>
                            </li>
                          ))}
                        </ul>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
