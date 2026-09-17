import { useEffect, useState } from 'react';
import { useOutletContext } from 'react-router-dom';
import { Loader2, ShoppingCart } from 'lucide-react';
import toast from 'react-hot-toast';
import { productProjectApi } from '../../services/api';
import { storeDomainHost } from '../../lib/utils';
import type { ProductCatalogOutletContext } from './ProductCatalogLayout';

export default function CatalogOrderSettings() {
  const { catalog, reloadCatalog } = useOutletContext<ProductCatalogOutletContext>();
  const storeHost = storeDomainHost(catalog.store_domain) || 'yourstore.com';
  const [enabled, setEnabled] = useState(catalog.ai_order_taking_enabled);
  const [showStoreLinks, setShowStoreLinks] = useState(catalog.show_store_links);
  const [sheetId, setSheetId] = useState(catalog.google_sheet_orders_id || '');
  const [sheetName, setSheetName] = useState(catalog.google_sheet_orders_name || 'Orders');
  const [buyNowEnabled, setBuyNowEnabled] = useState(catalog.whatsapp_buy_now_enabled ?? false);
  const [buttonLabel, setButtonLabel] = useState(catalog.buy_now_button_label || 'Buy now');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setEnabled(catalog.ai_order_taking_enabled);
    setShowStoreLinks(catalog.show_store_links);
    setSheetId(catalog.google_sheet_orders_id || '');
    setSheetName(catalog.google_sheet_orders_name || 'Orders');
    setBuyNowEnabled(catalog.whatsapp_buy_now_enabled ?? false);
    setButtonLabel(catalog.buy_now_button_label || 'Buy now');
  }, [catalog]);

  const handleSave = async () => {
    setSaving(true);
    try {
      await productProjectApi.update(catalog.id, {
        ai_order_taking_enabled: enabled,
        show_store_links: showStoreLinks,
        google_sheet_orders_id: sheetId.trim() || null,
        google_sheet_orders_name: sheetName.trim() || 'Orders',
        whatsapp_buy_now_enabled: buyNowEnabled,
        checkout_base_url: null,
        buy_now_button_label: buttonLabel.trim() || 'Buy now',
      });
      toast.success('Order settings saved');
      reloadCatalog();
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof detail === 'string' ? detail : 'Failed to save');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="card border-2 border-emerald-200 dark:border-emerald-800 bg-emerald-50/30 dark:bg-emerald-900/20">
        <div className="flex items-start gap-3 mb-4">
          <ShoppingCart className="w-6 h-6 text-emerald-600 mt-1" />
          <div>
            <h3 className="font-semibold text-gray-900 dark:text-white">AI Order Taking</h3>
            <p className="text-sm text-gray-500 mt-1">
              Enable AI-assisted order capture for products in <strong>{catalog.name}</strong>. Orders can log to Google Sheets (configure sheet in Integrations if needed).
            </p>
          </div>
        </div>
        <div className="flex items-center justify-between p-3 rounded-lg bg-white/60 dark:bg-gray-900/40 mb-4">
          <span className="text-sm font-medium">Enable AI order taking for this catalog</span>
          <button
            type="button"
            role="switch"
            aria-checked={enabled}
            onClick={() => setEnabled((v) => !v)}
            className={`relative inline-flex h-7 w-12 rounded-full transition-colors ${enabled ? 'bg-emerald-600' : 'bg-gray-300 dark:bg-gray-600'}`}
          >
            <span className={`inline-block h-6 w-6 transform rounded-full bg-white shadow transition ${enabled ? 'translate-x-5' : 'translate-x-1'}`} />
          </button>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-sm font-medium mb-1">Google Sheet ID (orders)</label>
            <input className="input-field font-mono text-sm" value={sheetId} onChange={(e) => setSheetId(e.target.value)} placeholder="Optional - from Integrations" />
          </div>
          <div>
            <label className="block text-sm font-medium mb-1">Sheet tab name</label>
            <input className="input-field" value={sheetName} onChange={(e) => setSheetName(e.target.value)} />
          </div>
        </div>
        <button type="button" onClick={handleSave} disabled={saving} className="btn-primary mt-4 flex items-center gap-2">
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
          Save order settings
        </button>
      </div>

      <div className="card border border-gray-200 dark:border-gray-700">
        <h3 className="font-semibold text-gray-900 dark:text-white mb-2">Product store links &amp; Buy now</h3>
        <p className="text-sm text-gray-500 mb-4">
          Add a <strong>Store / website link</strong> on each product in Products. Buy now opens that page on{' '}
          <strong>{catalog.store_domain || storeHost}</strong> in embed chat, WhatsApp, and staff live chat.
        </p>

        <div className="space-y-3">
          <div className="flex items-center justify-between p-3 rounded-lg bg-gray-50 dark:bg-gray-800/50">
            <span className="text-sm font-medium">Enable Buy now on product cards</span>
            <button
              type="button"
              role="switch"
              aria-checked={buyNowEnabled}
              onClick={() => setBuyNowEnabled((v) => !v)}
              className={`relative inline-flex h-7 w-12 rounded-full transition-colors ${buyNowEnabled ? 'bg-violet-600' : 'bg-gray-300 dark:bg-gray-600'}`}
            >
              <span className={`inline-block h-6 w-6 transform rounded-full bg-white shadow transition ${buyNowEnabled ? 'translate-x-5' : 'translate-x-1'}`} />
            </button>
          </div>

          <div className="max-w-md">
            <label className="block text-sm font-medium mb-1">Button label</label>
            <input
              className="input-field"
              value={buttonLabel}
              onChange={(e) => setButtonLabel(e.target.value)}
              placeholder="Buy now"
              maxLength={20}
              disabled={!buyNowEnabled}
            />
            <p className="text-xs text-gray-500 mt-1">
              Shown on product cards in chat and WhatsApp (e.g. Buy now, Register now, Book now).
            </p>
          </div>

          <div className="flex items-center justify-between p-3 rounded-lg bg-gray-50 dark:bg-gray-800/50">
            <span className="text-sm font-medium">Show store links in AI replies</span>
            <button
              type="button"
              role="switch"
              aria-checked={showStoreLinks}
              onClick={() => setShowStoreLinks((v) => !v)}
              className={`relative inline-flex h-7 w-12 rounded-full transition-colors ${showStoreLinks ? 'bg-emerald-600' : 'bg-gray-300 dark:bg-gray-600'}`}
            >
              <span className={`inline-block h-6 w-6 transform rounded-full bg-white shadow transition ${showStoreLinks ? 'translate-x-5' : 'translate-x-1'}`} />
            </button>
          </div>
        </div>

        <button type="button" onClick={handleSave} disabled={saving} className="btn-primary mt-4 flex items-center gap-2">
          {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : null}
          Save link settings
        </button>
      </div>
    </div>
  );
}
