import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Bot, Save, ExternalLink } from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import {
  DEFAULT_OPENAI_PRICING,
  PROVIDER_PRICING_KEY,
  formatProviderUsd,
  parseOpenAIPricing,
  parseProviderPricing,
  type OpenAIPricingConfig,
} from '../../utils/providerPricing';

export default function AdminConfigOpenAI() {
  const [openai, setOpenai] = useState<OpenAIPricingConfig>(DEFAULT_OPENAI_PRICING);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);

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
      .then(() => toast.success('OpenAI pricing saved'))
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
          <Bot className="w-6 h-6 text-violet-500" /> OpenAI cost config
        </h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          What we pay OpenAI for AI voice (Realtime). The{' '}
          <strong>$/min connected</strong> estimate is used in{' '}
          <Link to="/admin/modules" className="text-amber-600 dark:text-amber-400 hover:underline">
            Modules
          </Link>{' '}
          calculator alongside Twilio.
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
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Calculator estimate</p>
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="block sm:col-span-2">
            <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
              Estimated $/min (connected AI call)
            </span>
            <input
              type="number"
              min={0}
              step={0.001}
              className="input-field w-full mt-1 max-w-xs"
              value={openai.estimated_usd_per_minute_connected}
              onChange={(e) =>
                setOpenai((o) => ({ ...o, estimated_usd_per_minute_connected: +e.target.value }))
              }
            />
            <p className="text-[11px] text-gray-400 mt-1">
              Simplified planning number for Modules (30 min → OpenAI cost). Actual billing is token-based.
            </p>
          </label>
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
            <p className="text-[11px] text-gray-400 mt-1">Used in API Costs dashboard estimates.</p>
          </label>
        </div>
      </div>

      <div className="rounded-2xl border border-violet-200/60 dark:border-violet-900/50 bg-violet-50/40 dark:bg-violet-950/20 p-5 space-y-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Realtime audio (reference)</p>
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

      <div className="rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/60 dark:bg-gray-900/40 px-4 py-3 text-sm text-gray-600 dark:text-gray-400">
        OpenAI bills by <strong>tokens</strong> (audio + text), not per minute. The $/min estimate is for margin
        planning only — about{' '}
        <strong className="text-gray-900 dark:text-white">
          {formatProviderUsd(openai.estimated_usd_per_minute_connected)}
        </strong>{' '}
        per connected minute in the calculator.
      </div>

      <button type="button" onClick={save} disabled={saving} className="btn-primary inline-flex items-center gap-2">
        <Save className="w-4 h-4" />
        {saving ? 'Saving…' : 'Save OpenAI config'}
      </button>
    </div>
  );
}
