/** Build absolute catalog API URL without duplicating /api prefix. */
export function catalogApiUrl(apiPath: string): string {
  const base = (import.meta.env.VITE_API_URL || 'https://api.khuruf.com/api').replace(/\/$/, '');
  let path = apiPath.startsWith('/') ? apiPath : `/${apiPath}`;
  if (base.endsWith('/api') && path.startsWith('/api/')) {
    path = path.slice(4);
  }
  return `${base}${path}`;
}

export const ADD_PRODUCT_EXAMPLE = {
  store_product_id: '7761',
  name: 'Acme Wireless Headphones',
  brand: 'Acme',
  description: 'Over-ear wireless headphones with noise cancelling',
  price: 2000,
  discount_price: 1500,
  currency: 'USD',
  category: 'Audio',
  color: 'Black',
  size: 'One Size',
  image_url: 'https://cdn.yourstore.com/sku-001.jpg',
  product_url: 'https://yourstore.com/p/sku-001',
  is_active: true,
  sort_order: 0,
};

export const UPDATE_PRODUCT_EXAMPLE = {
  price: 1800,
  discount_price: 1400,
  is_active: true,
};

export const PRICE_REQUEST_EXAMPLE = {
  product_id: [7761, 4680, 9001],
};

export const PRICE_RESPONSE_EXAMPLE = {
  success: true,
  message: 'Products found',
  data: [
    { product_id: '7761', price: '2500.00', discount_price: 1999 },
    { product_id: '4680', price: '6500.00', discount_price: 6000 },
  ],
};

export const SYNC_KEY_PLACEHOLDER = 'YOUR_SYNC_KEY';
export const SYNC_KEY_MASKED = '••••••••••••••••••••••••••••••••';

export const CATALOG_ADD_URL = () => catalogApiUrl('/catalog/v1/products');

/** @deprecated legacy localStorage — cleared on reveal/rotate */
export function clearLegacyStoredCatalogSyncKey(catalogId: string): void {
  try {
    localStorage.removeItem(`catalog_sync_key_${catalogId}`);
  } catch {
    /* ignore */
  }
}

export function resolveSyncKeyForDocs(
  syncKey?: string | null,
  options?: { revealed?: boolean; configured?: boolean },
): string {
  const revealed = options?.revealed ?? false;
  const configured = options?.configured ?? false;
  const k = (syncKey || '').trim();
  if (k && revealed) return k;
  if (configured) return SYNC_KEY_MASKED;
  return SYNC_KEY_PLACEHOLDER;
}

export function buildCatalogApiHeaders(
  catalogId: string,
  syncKey?: string | null,
  options?: { revealed?: boolean; configured?: boolean },
): string {
  const key = resolveSyncKeyForDocs(syncKey, options);
  return [
    'Content-Type: application/json',
    `X-Catalog-Id: ${catalogId}`,
    `X-Catalog-Sync-Key: ${key}`,
  ].join('\n');
}

export function buildAddCurl(
  catalogId: string,
  syncKey?: string | null,
  options?: { revealed?: boolean; configured?: boolean },
): string {
  const url = CATALOG_ADD_URL();
  const key = resolveSyncKeyForDocs(syncKey, options);
  const body = JSON.stringify(ADD_PRODUCT_EXAMPLE, null, 2);
  return `curl -X POST "${url}" \\
  -H "Content-Type: application/json" \\
  -H "X-Catalog-Id: ${catalogId}" \\
  -H "X-Catalog-Sync-Key: ${key}" \\
  -d '${body.replace(/'/g, "'\\''")}'`;
}

export function buildUpdateCurl(
  catalogId: string,
  syncKey?: string | null,
  sku = '7761',
  options?: { revealed?: boolean; configured?: boolean },
): string {
  const url = catalogApiUrl(`/catalog/v1/products/${encodeURIComponent(sku)}`);
  const key = resolveSyncKeyForDocs(syncKey, options);
  const body = JSON.stringify(UPDATE_PRODUCT_EXAMPLE, null, 2);
  return `curl -X PUT "${url}" \\
  -H "Content-Type: application/json" \\
  -H "X-Catalog-Id: ${catalogId}" \\
  -H "X-Catalog-Sync-Key: ${key}" \\
  -d '${body.replace(/'/g, "'\\''")}'`;
}

export function buildDeleteCurl(
  catalogId: string,
  syncKey?: string | null,
  sku = '7761',
  options?: { revealed?: boolean; configured?: boolean },
): string {
  const url = catalogApiUrl(`/catalog/v1/products/${encodeURIComponent(sku)}`);
  const key = resolveSyncKeyForDocs(syncKey, options);
  return `curl -X DELETE "${url}" \\
  -H "Content-Type: application/json" \\
  -H "X-Catalog-Id: ${catalogId}" \\
  -H "X-Catalog-Sync-Key: ${key}"`;
}

export const SLOT_STATUS_COLORS: Record<string, string> = {
  latest: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300',
  support: 'bg-blue-100 text-blue-800 dark:bg-blue-900/30 dark:text-blue-300',
  building: 'bg-amber-100 text-amber-800 dark:bg-amber-900/30 dark:text-amber-300',
  idle: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/30 dark:text-emerald-300',
  error: 'bg-red-100 text-red-800 dark:bg-red-900/30 dark:text-red-300',
  old: 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-400',
  empty: 'bg-gray-50 text-gray-400 dark:bg-gray-900 dark:text-gray-500',
};

export function fmtBuiltAt(iso: string | null | undefined) {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}
