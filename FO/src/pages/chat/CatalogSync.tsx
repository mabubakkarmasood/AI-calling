import { useCallback, useEffect, useState } from 'react';
import { useOutletContext, useParams } from 'react-router-dom';
import {
  CheckCircle2,
  Copy,
  Eye,
  EyeOff,
  Key,
  Loader2,
  Server,
  XCircle,
} from 'lucide-react';
import toast from 'react-hot-toast';
import { productProjectApi, type CatalogSyncLogEntry } from '../../services/api';
import type { ProductCatalogOutletContext } from './ProductCatalogLayout';
import {
  ADD_PRODUCT_EXAMPLE,
  buildAddCurl,
  buildCatalogApiHeaders,
  buildDeleteCurl,
  buildUpdateCurl,
  CATALOG_ADD_URL,
  catalogApiUrl,
  clearLegacyStoredCatalogSyncKey,
  fmtBuiltAt,
  PRICE_REQUEST_EXAMPLE,
  PRICE_RESPONSE_EXAMPLE,
  SYNC_KEY_MASKED,
  SYNC_KEY_PLACEHOLDER,
  UPDATE_PRODUCT_EXAMPLE,
} from '../../utils/catalogFileSync';

type IntegrationStatus =
  | 'active'
  | 'syncing'
  | 'stale'
  | 'error'
  | 'never_synced'
  | 'not_configured';

interface CatalogLiveStatus {
  catalog_id: string;
  sync_configured: boolean;
  price_api_configured: boolean;
  integration_status: IntegrationStatus;
  last_sync_at: string | null;
  product_count: number;
  db_product_count?: number;
  config: {
    catalog_price_api_url: string | null;
    has_price_api_auth: boolean;
    price_api_config?: PriceApiConfig;
    price_api_config_defaults?: PriceApiConfig;
  };
}

interface PriceApiConfig {
  request_id_field: string;
  numeric_ids: boolean;
  response_rows_fields: string[];
  id_fields: string[];
  price_field: string;
  discount_price_field: string;
  currency_field: string;
}

// Only the text fields are editable here; the list fields stay on their
// defaults, which already accept the common spellings.
const PRICE_FIELD_LABELS: { key: keyof PriceApiConfig; label: string; hint: string }[] = [
  { key: 'request_id_field', label: 'Request ID field', hint: 'Key holding product IDs in the request body' },
  { key: 'price_field', label: 'Price field', hint: 'Key holding the list price in each response row' },
  { key: 'discount_price_field', label: 'Discount price field', hint: 'Key holding the sale price, if any' },
  { key: 'currency_field', label: 'Currency field', hint: 'Key holding the currency code' },
];

const STATUS_LABELS: Record<IntegrationStatus, string> = {
  active: 'Active',
  syncing: 'Syncing',
  stale: 'Stale',
  error: 'Error',
  never_synced: 'Never synced',
  not_configured: 'Not configured',
};

function copyText(text: string, label: string) {
  void navigator.clipboard.writeText(text);
  toast.success(`${label} copied`);
}

function CodeBlock({ title, text, onCopy }: { title: string; text: string; onCopy: () => void }) {
  return (
    <div className="space-y-1.5">
      <div className="flex justify-between items-center gap-2">
        <p className="text-xs font-medium text-gray-500 uppercase">{title}</p>
        <button type="button" onClick={onCopy} className="text-xs text-primary-600 flex items-center gap-1 shrink-0">
          <Copy className="w-3.5 h-3.5" /> Copy
        </button>
      </div>
      <pre className="text-xs font-mono bg-gray-50 dark:bg-gray-900/60 rounded-lg p-3 overflow-x-auto whitespace-pre-wrap break-all">
        {text}
      </pre>
    </div>
  );
}

function ApiEndpointSection({
  title,
  method,
  url,
  headers,
  bodyJson,
  curl,
}: {
  title: string;
  method: string;
  url: string;
  headers: string;
  bodyJson?: string;
  curl: string;
}) {
  const copyAll = [method, url, '', 'Headers:', headers, bodyJson ? `\nBody:\n${bodyJson}` : '', `\ncURL:\n${curl}`]
    .filter(Boolean)
    .join('\n');
  return (
    <div className="rounded-xl border border-gray-200 dark:border-gray-700 p-4 space-y-3">
      <div className="flex justify-between items-start gap-2">
        <h4 className="font-semibold text-gray-900 dark:text-white">{title}</h4>
        <button
          type="button"
          onClick={() => copyText(copyAll, title)}
          className="text-xs text-primary-600 flex items-center gap-1 shrink-0"
        >
          <Copy className="w-3.5 h-3.5" /> Copy all
        </button>
      </div>
      <div>
        <p className="text-xs font-medium text-gray-500 uppercase mb-1">API</p>
        <pre className="text-xs font-mono bg-gray-50 dark:bg-gray-900/60 rounded-lg p-3 overflow-x-auto whitespace-pre-wrap break-all">
          {method} {url}
        </pre>
      </div>
      <CodeBlock title="Headers" text={headers} onCopy={() => copyText(headers, 'Headers')} />
      {bodyJson && (
        <CodeBlock title="Request JSON" text={bodyJson} onCopy={() => copyText(bodyJson, 'JSON')} />
      )}
      <CodeBlock title="cURL" text={curl} onCopy={() => copyText(curl, 'cURL')} />
    </div>
  );
}

export default function CatalogSync() {
  const { catalogId } = useParams<{ catalogId: string }>();
  const { catalog } = useOutletContext<ProductCatalogOutletContext>();
  const [status, setStatus] = useState<CatalogLiveStatus | null>(null);
  const [logs, setLogs] = useState<CatalogSyncLogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [revealing, setRevealing] = useState(false);
  const [testing, setTesting] = useState(false);
  const [saving, setSaving] = useState(false);
  const [newKey, setNewKey] = useState<string | null>(null);
  const [revealedSyncKey, setRevealedSyncKey] = useState<string | null>(null);
  const [syncKeyRevealed, setSyncKeyRevealed] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; message?: string } | null>(null);
  const [priceUrl, setPriceUrl] = useState('');
  const [priceAuth, setPriceAuth] = useState('');
  const [priceFields, setPriceFields] = useState<Partial<PriceApiConfig>>({});
  const [showFieldMapping, setShowFieldMapping] = useState(false);

  const load = useCallback(async (opts?: { silent?: boolean }) => {
    if (!catalogId) return;
    if (!opts?.silent) setLoading(true);
    try {
      const [statusRes, historyRes] = await Promise.all([
        productProjectApi.getCatalogLiveStatus(catalogId),
        productProjectApi.getCatalogSyncHistory(catalogId),
      ]);
      const s = statusRes.data as CatalogLiveStatus;
      setStatus(s);
      setPriceUrl(s.config?.catalog_price_api_url || '');
      setPriceFields(s.config?.price_api_config || {});
      setLogs(historyRes.data.logs || []);
    } catch {
      if (!opts?.silent) toast.error('Failed to load Live API settings');
    } finally {
      if (!opts?.silent) setLoading(false);
    }
  }, [catalogId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    setRevealedSyncKey(null);
    setSyncKeyRevealed(false);
    setNewKey(null);
  }, [catalogId]);

  const revealSyncKey = async () => {
    if (!catalogId) return;
    setRevealing(true);
    try {
      const { data } = await productProjectApi.getCatalogSyncKey(catalogId);
      const key = data.catalog_sync_api_key?.trim();
      if (!key) {
        toast.error('No sync key configured');
        return;
      }
      clearLegacyStoredCatalogSyncKey(catalogId);
      setRevealedSyncKey(key);
      setSyncKeyRevealed(true);
      toast.success('Sync key revealed');
    } catch {
      toast.error('Failed to reveal sync key');
    } finally {
      setRevealing(false);
    }
  };

  const hideSyncKey = () => {
    setSyncKeyRevealed(false);
  };

  const generateKey = async () => {
    if (!catalogId) return;
    if (!window.confirm('Generate a new sync key? The old key stops working immediately.')) return;
    setGenerating(true);
    try {
      const { data } = await productProjectApi.regenerateCatalogSyncKey(catalogId);
      const key = data.catalog_sync_api_key?.trim();
      if (key) {
        clearLegacyStoredCatalogSyncKey(catalogId);
        setRevealedSyncKey(key);
        setSyncKeyRevealed(true);
        setNewKey(key);
      }
      toast.success('Sync key generated');
      await load();
    } catch {
      toast.error('Failed to generate key');
    } finally {
      setGenerating(false);
    }
  };

  const saveConfig = async () => {
    if (!catalogId) return;
    setSaving(true);
    try {
      await productProjectApi.updateCatalogLiveConfig(catalogId, {
        catalog_price_api_url: priceUrl.trim() || null,
        catalog_price_api_auth: priceAuth.trim() || undefined,
        price_api_config: {
          ...priceFields,
          numeric_ids: priceFields.numeric_ids ?? true,
        },
      });
      toast.success('Price server saved');
      setPriceAuth('');
      await load();
    } catch {
      toast.error('Failed to save');
    } finally {
      setSaving(false);
    }
  };

  const runTest = async () => {
    if (!catalogId) return;
    setTesting(true);
    setTestResult(null);
    try {
      const { data } = await productProjectApi.testCatalogSync(catalogId);
      setTestResult(data);
      if (data.ok) toast.success(data.message || 'Test passed');
      else toast.error(data.message || 'Test failed');
    } catch {
      toast.error('Test failed');
    } finally {
      setTesting(false);
    }
  };

  if (loading) {
    return (
      <div className="flex justify-center py-16">
        <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
      </div>
    );
  }

  const integrationStatus = status?.integration_status || 'not_configured';
  const addJson = JSON.stringify(ADD_PRODUCT_EXAMPLE, null, 2);
  const updateJson = JSON.stringify(UPDATE_PRODUCT_EXAMPLE, null, 2);
  const priceReqJson = JSON.stringify(PRICE_REQUEST_EXAMPLE, null, 2);
  const priceRespJson = JSON.stringify(PRICE_RESPONSE_EXAMPLE, null, 2);
  const syncConfigured = Boolean(status?.sync_configured);
  const activeSyncKey = syncKeyRevealed ? revealedSyncKey : null;
  const keyDocOptions = { revealed: syncKeyRevealed, configured: syncConfigured };
  const apiHeaders = catalogId ? buildCatalogApiHeaders(catalogId, activeSyncKey, keyDocOptions) : '';
  const updateSku = String(ADD_PRODUCT_EXAMPLE.store_product_id);
  const updateUrl = catalogId
    ? catalogApiUrl(`/catalog/v1/products/${encodeURIComponent(updateSku)}`)
    : '';
  const deleteUrl = updateUrl;

  return (
    <div className="space-y-6 max-w-5xl">
      <div>
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Live API</h2>
        <p className="text-sm text-gray-500 mt-1">
          Bulk upload once (CSV with store_product_id) for {catalog.name}. Add / update / delete APIs update one product at a time.
        </p>
      </div>

      <div className="card flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <p className="text-sm text-gray-500">Status</p>
          <p className="font-medium">{STATUS_LABELS[integrationStatus]}</p>
          <p className="text-xs text-gray-400 mt-1">
            {status?.db_product_count ?? status?.product_count ?? 0} products in DB
          </p>
        </div>
        <div className="flex gap-2 flex-wrap">
          <button type="button" onClick={() => void generateKey()} disabled={generating} className="btn-secondary flex items-center gap-2 text-sm">
            {generating ? <Loader2 className="w-4 h-4 animate-spin" /> : <Key className="w-4 h-4" />}
            {status?.sync_configured ? 'Rotate sync key' : 'Generate sync key'}
          </button>
          <button type="button" onClick={() => void runTest()} disabled={testing} className="btn-secondary flex items-center gap-2 text-sm">
            {testing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Server className="w-4 h-4" />}
            Test price API
          </button>
        </div>
      </div>

      {newKey && (
        <div className="rounded-xl border border-amber-200 bg-amber-50/80 dark:border-amber-800 dark:bg-amber-900/20 p-4">
          <p className="text-sm font-medium text-amber-900 dark:text-amber-200 mb-2">
            Sync key rotated — shown below and in API docs. Other browsers can click Reveal to get the same key.
          </p>
          <code className="block text-xs break-all bg-white/60 dark:bg-black/30 p-2 rounded">{newKey}</code>
          <button type="button" className="mt-2 text-xs text-amber-700 hover:underline" onClick={() => copyText(newKey, 'Key')}>
            Copy key
          </button>
        </div>
      )}

      {syncConfigured && (
        <div className="card flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
          <div>
            <p className="text-sm font-medium text-gray-900 dark:text-white">Catalog sync key</p>
            <p className="text-xs text-gray-500 mt-1">
              Stored on the server — same key for all browsers after Reveal.
            </p>
            <code className="block text-xs font-mono mt-2 break-all bg-gray-50 dark:bg-gray-900/60 rounded-lg p-2">
              {syncKeyRevealed && revealedSyncKey ? revealedSyncKey : SYNC_KEY_MASKED}
            </code>
          </div>
          <div className="flex gap-2 flex-wrap shrink-0">
            {!syncKeyRevealed ? (
              <button
                type="button"
                onClick={() => void revealSyncKey()}
                disabled={revealing}
                className="btn-secondary flex items-center gap-2 text-sm"
              >
                {revealing ? <Loader2 className="w-4 h-4 animate-spin" /> : <Eye className="w-4 h-4" />}
                Reveal sync key
              </button>
            ) : (
              <>
                <button
                  type="button"
                  onClick={() => revealedSyncKey && copyText(revealedSyncKey, 'Sync key')}
                  disabled={!revealedSyncKey}
                  className="btn-secondary flex items-center gap-2 text-sm"
                >
                  <Copy className="w-4 h-4" /> Copy
                </button>
                <button type="button" onClick={hideSyncKey} className="btn-secondary flex items-center gap-2 text-sm">
                  <EyeOff className="w-4 h-4" /> Hide
                </button>
              </>
            )}
          </div>
        </div>
      )}

      {testResult && (
        <div className={`rounded-xl border px-4 py-3 flex items-start gap-3 ${testResult.ok ? 'border-emerald-200 bg-emerald-50/80' : 'border-red-200 bg-red-50/80'}`}>
          {testResult.ok ? <CheckCircle2 className="w-5 h-5 text-emerald-600 shrink-0" /> : <XCircle className="w-5 h-5 text-red-600 shrink-0" />}
          <p className="text-sm">{testResult.message}</p>
        </div>
      )}

      <section className="card space-y-4">
        <h3 className="font-semibold">Client price server</h3>
        <p className="text-sm text-gray-500">
          We POST <code className="text-xs">product_id</code> (store IDs) before each card reply. Live prices are saved to DB and cache.
          Sends <code className="text-xs">token</code> + <code className="text-xs">Authorization: Bearer</code> headers.
        </p>
        <div>
          <label className="text-xs font-medium text-gray-500 uppercase">Price API URL</label>
          <input className="input w-full mt-1 text-sm" value={priceUrl} onChange={(e) => setPriceUrl(e.target.value)} placeholder="https://www.yourstore.com/api/product_price" />
        </div>
        <div>
          <label className="text-xs font-medium text-gray-500 uppercase">Auth token</label>
          <input className="input w-full mt-1 text-sm" type="password" value={priceAuth} onChange={(e) => setPriceAuth(e.target.value)} placeholder={status?.config?.has_price_api_auth ? 'Leave blank to keep existing' : 'Store API token'} />
        </div>
        <CodeBlock title="Request body (JSON)" text={priceReqJson} onCopy={() => copyText(priceReqJson, 'Price request')} />
        <CodeBlock title="Expected response" text={priceRespJson} onCopy={() => copyText(priceRespJson, 'Price response')} />

        <div className="rounded-xl border border-gray-200 dark:border-gray-700">
          <button
            type="button"
            onClick={() => setShowFieldMapping((v) => !v)}
            className="w-full flex items-center justify-between px-4 py-3 text-sm font-medium text-left"
          >
            <span>Field names</span>
            <span className="text-xs font-normal text-gray-500">
              {showFieldMapping ? 'Hide' : 'Only needed if your API uses different names'}
            </span>
          </button>
          {showFieldMapping && (
            <div className="px-4 pb-4 space-y-3 border-t border-gray-200 dark:border-gray-700 pt-3">
              {PRICE_FIELD_LABELS.map(({ key, label, hint }) => (
                <div key={key}>
                  <label className="text-xs font-medium text-gray-500 uppercase">{label}</label>
                  <input
                    className="input w-full mt-1 text-sm font-mono"
                    value={String(priceFields[key] ?? '')}
                    onChange={(e) => setPriceFields((prev) => ({ ...prev, [key]: e.target.value }))}
                    placeholder={String(status?.config?.price_api_config_defaults?.[key] ?? '')}
                  />
                  <p className="text-xs text-gray-500 mt-1">{hint}</p>
                </div>
              ))}
              <label className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={priceFields.numeric_ids ?? true}
                  onChange={(e) => setPriceFields((prev) => ({ ...prev, numeric_ids: e.target.checked }))}
                />
                Send product IDs as numbers rather than strings
              </label>
            </div>
          )}
        </div>

        <button type="button" onClick={() => void saveConfig()} disabled={saving} className="btn-primary text-sm">
          {saving ? 'Saving…' : 'Save price server'}
        </button>
      </section>

      <section className="card space-y-4">
        <div>
          <h3 className="font-semibold">Client product APIs</h3>
          <p className="text-sm text-gray-500 mt-1">
            Headers use this catalog&apos;s ID automatically.
            {syncConfigured
              ? syncKeyRevealed
                ? ' Sync key is shown in headers and cURL below.'
                : ' Click Reveal sync key to fill X-Catalog-Sync-Key in headers and cURL.'
              : ' Generate a sync key above first.'}
          </p>
        </div>
        {!syncConfigured && (
          <p className="text-xs text-amber-700 dark:text-amber-300 bg-amber-50 dark:bg-amber-900/20 rounded-lg px-3 py-2">
            X-Catalog-Sync-Key shows <code className="font-mono">{SYNC_KEY_PLACEHOLDER}</code> until you generate a key.
          </p>
        )}
        {syncConfigured && !syncKeyRevealed && (
          <p className="text-xs text-gray-600 dark:text-gray-400 bg-gray-50 dark:bg-gray-900/40 rounded-lg px-3 py-2">
            X-Catalog-Sync-Key is masked as <code className="font-mono">{SYNC_KEY_MASKED}</code> until you reveal it.
          </p>
        )}
        {catalogId && (
          <div className="space-y-4">
            <ApiEndpointSection
              title="ADD API"
              method="POST"
              url={CATALOG_ADD_URL()}
              headers={apiHeaders}
              bodyJson={addJson}
              curl={buildAddCurl(catalogId, activeSyncKey, keyDocOptions)}
            />
            <ApiEndpointSection
              title="UPDATE API"
              method="PUT"
              url={updateUrl}
              headers={apiHeaders}
              bodyJson={updateJson}
              curl={buildUpdateCurl(catalogId, activeSyncKey, updateSku, keyDocOptions)}
            />
            <ApiEndpointSection
              title="DELETE API"
              method="DELETE"
              url={deleteUrl}
              headers={apiHeaders}
              curl={buildDeleteCurl(catalogId, activeSyncKey, updateSku, keyDocOptions)}
            />
          </div>
        )}
      </section>

      <section className="card">
        <h3 className="font-semibold mb-3">API history</h3>
        {logs.length === 0 ? (
          <p className="text-sm text-gray-500">No API calls recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="min-w-full text-sm">
              <thead className="text-xs uppercase text-gray-400 text-left">
                <tr>
                  <th className="pb-2 pr-4">Time</th>
                  <th className="pb-2 pr-4">Mode</th>
                  <th className="pb-2 pr-4">Products</th>
                  <th className="pb-2">IP</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
                {logs.map((log) => (
                  <tr key={log.id}>
                    <td className="py-2 pr-4 whitespace-nowrap text-gray-500">{fmtBuiltAt(log.created_at)}</td>
                    <td className="py-2 pr-4">{log.mode}</td>
                    <td className="py-2 pr-4 tabular-nums">{log.active_products}</td>
                    <td className="py-2 text-gray-400 text-xs">{log.client_ip || '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}
