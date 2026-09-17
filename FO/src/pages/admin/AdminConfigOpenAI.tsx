import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bot, Save, ExternalLink } from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import {
  DEFAULT_OPENAI_PRICING,
  PROVIDER_PRICING_KEY,
  addonPackPriceFromOpenai,
  formatProviderUsd,
  formatUnitPriceUsd,
  openaiWholesaleUsdPerMinute,
  parseOpenAIPricing,
  parseProviderPricing,
  type OpenAIPricingConfig,
} from '../../utils/providerPricing';

export default function AdminConfigOpenAI() {
  const [openai, setOpenai] = useState<OpenAIPricingConfig>(DEFAULT_OPENAI_PRICING);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

  const derivedWholesaleMin = useMemo(() => openaiWholesaleUsdPerMinute(openai), [openai]);

  const addonPreview = useMemo(
    () => [
      { qty: 10_000, price: addonPackPriceFromOpenai(10_000, openai.customer_usd_per_1k_tokens) },
      { qty: 50_000, price: addonPackPriceFromOpenai(50_000, openai.customer_usd_per_1k_tokens) },
      { qty: 200_000, price: addonPackPriceFromOpenai(200_000, openai.customer_usd_per_1k_tokens) },
    ],
    [openai.customer_usd_per_1k_tokens],
  );

  useEffect(() => {
    adminApi
      .getProviderPricing()
      .then(({ data }) => setOpenai(parseOpenAIPricing(data?.openai)))
      .catch(() => toast.error('Failed to load OpenAI config'))
      .finally(() => setLoading(false));
  }, []);

  const save = () => {
    setSaving(true);
    adminApi
      .getProviderPricing()
      .then(({ data }) => {
        const current = parseProviderPricing(data);
        return adminApi.updateSystemConfig(PROVIDER_PRICING_KEY, {
          value: { ...current, openai },
        });
      })
      .then(() => toast.success('OpenAI pricing saved — synced to Modules'))
      .catch(() => toast.error('Save failed'))
      .finally(() => setSaving(false));
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center h-64">
        <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-3xl">
      <div>
        <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
          <Bot className="w-6 h-6 text-violet-500" /> OpenAI pricing config
        </h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          Wholesale costs and customer sell rates. Saving syncs to{' '}
          <Link to="/admin/modules" className="text-amber-600 dark:text-amber-400 hover:underline">
            Modules
          </Link>{' '}
          (agent tokens, chat tokens) → Packages → Add-ons.
        </p>
        <a
          href="https://openai.com/api/pricing/"
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-xs text-violet-600 dark:text-violet-400 mt-2 hover:underline"
        >
          OpenAI API pricing <ExternalLink className="w-3 h-3" />
        </a>
      </div>

      <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80 p-5 space-y-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Wholesale (what we pay)</p>
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="block">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">LLM $/1K tokens</span>
            <input
              type="number"
              min={0}
              step={0.0001}
              className="input-field w-full mt-1"
              value={openai.cost_per_1k_tokens}
              onChange={(e) => setOpenai((o) => ({ ...o, cost_per_1k_tokens: +e.target.value }))}
            />
            <p className="text-[11px] text-gray-400 mt-1">API Costs dashboard + module cost reference.</p>
          </label>
          <label className="block">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">Fallback $/min (voice)</span>
            <input
              type="number"
              min={0}
              step={0.001}
              className="input-field w-full mt-1"
              value={openai.estimated_usd_per_minute_connected}
              onChange={(e) =>
                setOpenai((o) => ({ ...o, estimated_usd_per_minute_connected: +e.target.value }))
              }
            />
            <p className="text-[11px] text-gray-400 mt-1">
              Used when audio token rates below are unset. Derived now:{' '}
              <strong>{formatProviderUsd(derivedWholesaleMin)}/min</strong>
            </p>
          </label>
        </div>
      </div>

      <div className="rounded-2xl border border-emerald-200/60 dark:border-emerald-900/50 bg-emerald-50/30 dark:bg-emerald-950/20 p-5 space-y-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-emerald-700 dark:text-emerald-400">
          Customer sell rates (synced to Modules)
        </p>
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="block">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">Customer $/1K tokens</span>
            <input
              type="number"
              min={0}
              step={0.0001}
              className="input-field w-full mt-1"
              value={openai.customer_usd_per_1k_tokens}
              onChange={(e) => setOpenai((o) => ({ ...o, customer_usd_per_1k_tokens: +e.target.value }))}
            />
            <p className="text-[11px] text-gray-400 mt-1">
              Per token: {formatUnitPriceUsd(openai.customer_usd_per_1k_tokens / 1000)} → agent + chat modules
            </p>
          </label>
          <label className="block">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">Customer $/min (voice AI)</span>
            <input
              type="number"
              min={0}
              step={0.001}
              className="input-field w-full mt-1"
              value={openai.customer_usd_per_minute_connected}
              onChange={(e) =>
                setOpenai((o) => ({ ...o, customer_usd_per_minute_connected: +e.target.value }))
              }
            />
            <p className="text-[11px] text-gray-400 mt-1">Reference for voice margin planning in Modules.</p>
          </label>
          <label className="block">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">FAQ cache token cost</span>
            <input
              type="number"
              min={1}
              max={1000}
              step={1}
              className="input-field w-full mt-1 max-w-xs"
              value={openai.cache_token_cost}
              onChange={(e) => setOpenai((o) => ({ ...o, cache_token_cost: +e.target.value }))}
            />
            <p className="text-[11px] text-gray-400 mt-1">Debited per FAQ cache hit in chat usage.</p>
          </label>
        </div>
        <div className="text-xs text-gray-600 dark:text-gray-400 rounded-lg bg-white/60 dark:bg-gray-900/40 px-3 py-2">
          Suggested chat add-on packs:{' '}
          {addonPreview.map((p, i) => (
            <span key={p.qty}>
              {i > 0 ? ' · ' : ''}
              {(p.qty / 1000).toFixed(0)}k = {formatProviderUsd(p.price)}
            </span>
          ))}
        </div>
      </div>

      <div className="rounded-2xl border border-violet-200/60 dark:border-violet-900/50 bg-violet-50/40 dark:bg-violet-950/20 p-5 space-y-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">
          Realtime audio wholesale ($/1M tokens)
        </p>
        <p className="text-[11px] text-gray-500 dark:text-gray-400">
          Used to derive wholesale $/min ({formatProviderUsd(derivedWholesaleMin)}/min at ~500 in + 500 out tokens/min).
        </p>
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="block">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">Audio input $/1M tokens</span>
            <input
              type="number"
              min={0}
              step={0.01}
              className="input-field w-full mt-1"
              value={openai.realtime_audio_input_usd_per_1m_tokens}
              onChange={(e) =>
                setOpenai((o) => ({ ...o, realtime_audio_input_usd_per_1m_tokens: +e.target.value }))
              }
            />
          </label>
          <label className="block">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">Audio output $/1M tokens</span>
            <input
              type="number"
              min={0}
              step={0.01}
              className="input-field w-full mt-1"
              value={openai.realtime_audio_output_usd_per_1m_tokens}
              onChange={(e) =>
                setOpenai((o) => ({ ...o, realtime_audio_output_usd_per_1m_tokens: +e.target.value }))
              }
            />
          </label>
        </div>
      </div>

      <button type="button" onClick={save} disabled={saving} className="btn-primary inline-flex items-center gap-2">
        <Save className="w-4 h-4" />
        {saving ? 'Saving…' : 'Save OpenAI config'}
      </button>
    </div>
  );
}
