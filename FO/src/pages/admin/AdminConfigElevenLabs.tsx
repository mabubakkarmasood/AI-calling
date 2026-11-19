import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import { Mic2, Save, ExternalLink, PlugZap } from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import {
  DEFAULT_ELEVENLABS_PRICING,
  PROVIDER_PRICING_KEY,
  VOICE_PRESET_IDS,
  elevenLabsCustomerUsdPerMinute,
  elevenLabsWholesaleUsdPerMinute,
  formatProviderUsd,
  formatUnitPriceUsd,
  parseElevenLabsPricing,
  parseProviderPricing,
  type ElevenLabsPricingConfig,
} from '../../utils/providerPricing';

type ElevenLabsStatus = {
  tts_provider: string;
  elevenlabs_configured: boolean;
  elevenlabs_enabled_globally: boolean;
  elevenlabs_active: boolean;
  env_voice_tts_provider: string;
  api_key_configured: boolean;
  default_model_id?: string;
  fallback_to_openai?: boolean;
};

export default function AdminConfigElevenLabs() {
  const [el, setEl] = useState<ElevenLabsPricingConfig>(DEFAULT_ELEVENLABS_PRICING);
  const [status, setStatus] = useState<ElevenLabsStatus | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);

  const wholesaleMin = useMemo(() => elevenLabsWholesaleUsdPerMinute(el), [el]);
  const customerMin = useMemo(() => elevenLabsCustomerUsdPerMinute(el), [el]);

  useEffect(() => {
    Promise.all([adminApi.getProviderPricing(), adminApi.getElevenLabsStatus()])
      .then(([{ data: pricing }, { data: st }]) => {
        setEl(parseElevenLabsPricing(pricing?.elevenlabs));
        setStatus(st);
      })
      .catch(() => toast.error('Failed to load ElevenLabs config'))
      .finally(() => setLoading(false));
  }, []);

  const save = () => {
    setSaving(true);
    adminApi
      .getProviderPricing()
      .then(({ data }) => {
        const current = parseProviderPricing(data);
        return adminApi.updateSystemConfig(PROVIDER_PRICING_KEY, {
          value: { ...current, elevenlabs: el },
        });
      })
      .then(() => {
        toast.success('ElevenLabs config saved');
        return adminApi.getElevenLabsStatus();
      })
      .then(({ data: st }) => setStatus(st))
      .catch(() => toast.error('Save failed'))
      .finally(() => setSaving(false));
  };

  const testVoice = () => {
    setTesting(true);
    adminApi
      .testElevenLabsTts({
        voice_id: el.default_voice_id,
        model_id: el.default_model_id,
      })
      .then(() => toast.success('ElevenLabs connection test OK'))
      .catch((err) => {
        const msg = err?.response?.data?.detail || 'Test failed';
        toast.error(String(msg));
      })
      .finally(() => setTesting(false));
  };

  const updatePresetMap = (presetId: string, voiceId: string) => {
    setEl((prev) => ({
      ...prev,
      preset_voice_map: { ...prev.preset_voice_map, [presetId]: voiceId },
    }));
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
          <Mic2 className="w-6 h-6 text-sky-500" /> ElevenLabs voice config
        </h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
          TTS for phone calls when <code className="text-xs">VOICE_TTS_PROVIDER=elevenlabs</code> and API key are set on
          the server. OpenAI Realtime still handles STT, LLM, and tools.
        </p>
        <a
          href="https://elevenlabs.io/pricing"
          target="_blank"
          rel="noreferrer"
          className="inline-flex items-center gap-1 text-xs text-sky-600 dark:text-sky-400 mt-2 hover:underline"
        >
          ElevenLabs pricing <ExternalLink className="w-3 h-3" />
        </a>
      </div>

      <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80 p-5 space-y-3">
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Live status</p>
        <dl className="grid sm:grid-cols-2 gap-2 text-sm">
          <div>
            <dt className="text-gray-500">API key (env)</dt>
            <dd className="font-medium">{status?.api_key_configured ? 'Configured' : 'Missing'}</dd>
          </div>
          <div>
            <dt className="text-gray-500">Env VOICE_TTS_PROVIDER</dt>
            <dd className="font-mono">{status?.env_voice_tts_provider ?? 'openai'}</dd>
          </div>
          <div>
            <dt className="text-gray-500">Enabled in config</dt>
            <dd>{el.enabled_globally ? 'Yes' : 'No'}</dd>
          </div>
          <div>
            <dt className="text-gray-500">Calls use ElevenLabs now</dt>
            <dd className={status?.elevenlabs_active ? 'text-emerald-600 font-semibold' : 'text-gray-600'}>
              {status?.elevenlabs_active ? 'Active' : 'Inactive (OpenAI voice)'}
            </dd>
          </div>
        </dl>
        <button
          type="button"
          onClick={testVoice}
          disabled={testing || !status?.api_key_configured}
          className="btn-secondary inline-flex items-center gap-2 text-sm"
        >
          <PlugZap className="w-4 h-4" />
          {testing ? 'Testing…' : 'Test TTS connection'}
        </button>
      </div>

      <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80 p-5 space-y-4">
        <label className="flex items-center gap-2 text-sm font-medium">
          <input
            type="checkbox"
            checked={el.enabled_globally}
            onChange={(e) => setEl((o) => ({ ...o, enabled_globally: e.target.checked }))}
          />
          Enable ElevenLabs TTS globally (still requires env key + VOICE_TTS_PROVIDER=elevenlabs)
        </label>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={el.fallback_to_openai}
            onChange={(e) => setEl((o) => ({ ...o, fallback_to_openai: e.target.checked }))}
          />
          Log fallback preference if ElevenLabs fails (text-only mode cannot auto-switch mid-call)
        </label>
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="block">
            <span className="text-sm font-medium">Default model ID</span>
            <input
              className="input-field w-full mt-1"
              value={el.default_model_id}
              onChange={(e) => setEl((o) => ({ ...o, default_model_id: e.target.value }))}
            />
          </label>
          <label className="block">
            <span className="text-sm font-medium">Default voice ID</span>
            <input
              className="input-field w-full mt-1 font-mono text-xs"
              value={el.default_voice_id}
              onChange={(e) => setEl((o) => ({ ...o, default_voice_id: e.target.value }))}
              placeholder="ElevenLabs voice_id"
            />
          </label>
          <label className="block">
            <span className="text-sm font-medium">Output format</span>
            <input
              className="input-field w-full mt-1 font-mono text-xs"
              value={el.output_format}
              onChange={(e) => setEl((o) => ({ ...o, output_format: e.target.value }))}
            />
            <p className="text-[11px] text-gray-400 mt-1">Twilio: use ulaw_8000</p>
          </label>
        </div>
      </div>

      <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80 p-5 space-y-4">
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Pricing (planning)</p>
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="block">
            <span className="text-sm font-medium">Wholesale $/1K characters</span>
            <input
              type="number"
              min={0}
              step={0.01}
              className="input-field w-full mt-1"
              value={el.usd_per_1k_characters}
              onChange={(e) => setEl((o) => ({ ...o, usd_per_1k_characters: +e.target.value }))}
            />
            <p className="text-[11px] text-gray-400 mt-1">≈ {formatProviderUsd(wholesaleMin)}/min at {el.estimated_characters_per_minute} chars</p>
          </label>
          <label className="block">
            <span className="text-sm font-medium">Customer $/1K characters</span>
            <input
              type="number"
              min={0}
              step={0.01}
              className="input-field w-full mt-1"
              value={el.customer_usd_per_1k_characters}
              onChange={(e) => setEl((o) => ({ ...o, customer_usd_per_1k_characters: +e.target.value }))}
            />
            <p className="text-[11px] text-gray-400 mt-1">≈ {formatProviderUsd(customerMin)}/min sell</p>
          </label>
          <label className="block">
            <span className="text-sm font-medium">Est. characters / minute</span>
            <input
              type="number"
              min={50}
              step={10}
              className="input-field w-full mt-1"
              value={el.estimated_characters_per_minute}
              onChange={(e) => setEl((o) => ({ ...o, estimated_characters_per_minute: +e.target.value }))}
            />
          </label>
        </div>
        <p className="text-xs text-gray-500">
          Voice margin in{' '}
          <Link to="/admin/modules" className="text-amber-600 hover:underline">
            Modules
          </Link>{' '}
          can include ElevenLabs when active ({formatUnitPriceUsd(el.usd_per_1k_characters)}/1K chars wholesale).
        </p>
      </div>

      <div className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800/80 p-5 space-y-3">
        <p className="text-xs font-semibold uppercase tracking-wide text-gray-500">Preset → ElevenLabs voice_id</p>
        {VOICE_PRESET_IDS.map((pid) => (
          <label key={pid} className="block">
            <span className="text-xs font-mono text-gray-500">{pid}</span>
            <input
              className="input-field w-full mt-0.5 font-mono text-xs"
              value={el.preset_voice_map[pid] ?? ''}
              onChange={(e) => updatePresetMap(pid, e.target.value)}
              placeholder="voice_id (overrides default)"
            />
          </label>
        ))}
      </div>

      <button type="button" onClick={save} disabled={saving} className="btn-primary inline-flex items-center gap-2">
        <Save className="w-4 h-4" />
        {saving ? 'Saving…' : 'Save ElevenLabs config'}
      </button>
    </div>
  );
}
