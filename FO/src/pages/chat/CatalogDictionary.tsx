import { useCallback, useEffect, useState } from 'react';
import { Loader2, Save } from 'lucide-react';
import toast from 'react-hot-toast';
import { useOutletContext, useParams } from 'react-router-dom';
import { productProjectApi } from '../../services/api';
import type { ProductCatalogOutletContext } from './ProductCatalogLayout';

interface DictionaryConfig {
  sell_keywords: string[] | Record<string, string[]>;
  except_keywords: string[];
}

function keywordListToText(value: string[] | Record<string, string[]> | undefined): string {
  if (!value) return '';
  if (Array.isArray(value)) {
    return value.join(', ');
  }
  const parts: string[] = [];
  for (const [term, vals] of Object.entries(value)) {
    if (term.trim()) parts.push(term.trim());
    if (Array.isArray(vals)) {
      parts.push(...vals.map((v) => v.trim()).filter(Boolean));
    }
  }
  return parts.join(', ');
}

function parseCommaList(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const part of text.split(',')) {
    const item = part.trim();
    if (!item) continue;
    const key = item.toLowerCase();
    if (seen.has(key)) continue;
    seen.add(key);
    out.push(item);
  }
  return out;
}

export default function CatalogDictionary() {
  const { catalogId } = useParams<{ catalogId: string }>();
  const { catalog } = useOutletContext<ProductCatalogOutletContext>();
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [sellText, setSellText] = useState('');
  const [exceptText, setExceptText] = useState('');

  const load = useCallback(async () => {
    if (!catalogId) return;
    setLoading(true);
    try {
      const { data } = await productProjectApi.getDictionary(catalogId);
      const dict = data.dictionary as DictionaryConfig;
      setSellText(keywordListToText(dict.sell_keywords));
      setExceptText((dict.except_keywords || []).join(', '));
    } catch {
      toast.error('Failed to load dictionary');
    } finally {
      setLoading(false);
    }
  }, [catalogId]);

  useEffect(() => {
    void load();
  }, [load]);

  const save = async () => {
    setSaving(true);
    try {
      await productProjectApi.updateDictionary(catalogId!, {
        sell_keywords: parseCommaList(sellText),
        except_keywords: parseCommaList(exceptText),
      });
      toast.success('Dictionary saved — search profile updated in cache');
      await load();
    } catch {
      toast.error('Failed to save dictionary');
    } finally {
      setSaving(false);
    }
  };

  if (loading) {
    return (
      <div className="flex justify-center py-16">
        <Loader2 className="w-8 h-8 animate-spin text-primary-500" />
      </div>
    );
  }

  return (
    <div className="space-y-8 max-w-5xl">
      <div className="rounded-lg border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/40 p-5 space-y-2">
        <h2 className="text-lg font-semibold text-gray-900 dark:text-white">Search dictionary</h2>
        <p className="text-sm text-gray-600 dark:text-gray-400">
          Tell the AI what <span className="font-medium">{catalog.name}</span> sells using
          comma-separated keywords. Product meta keywords on each SKU handle detailed search matching.
        </p>
        <div className="pt-2">
          <button
            type="button"
            onClick={() => void save()}
            disabled={saving}
            className="inline-flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-lg bg-primary-600 text-white hover:bg-primary-700 disabled:opacity-60"
          >
            {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Save className="w-4 h-4" />}
            Save dictionary
          </button>
        </div>
      </div>

      <div className="space-y-3">
        <div>
          <h4 className="text-sm font-medium text-gray-900 dark:text-white">Sell keywords</h4>
          <p className="text-xs text-gray-500 mt-0.5">
            Comma-separated words, types, and phrases this store sells — used in <strong>Alpha search</strong>{' '}
            (direct word match on titles and meta keywords). Add slang your customers use
            (e.g. nighty, nightie, make up, body lotion, perfume). Also set meta keywords on each product.
          </p>
        </div>
        <textarea
          value={sellText}
          onChange={(e) => setSellText(e.target.value)}
          rows={6}
          placeholder="nighty, nightie, night dress, lingerie, make up, body lotion, perfume"
          className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-900 px-3 py-2 text-sm text-gray-900 dark:text-gray-100 placeholder:text-gray-400 focus:outline-none focus:ring-2 focus:ring-primary-500"
        />
      </div>

      <div className="space-y-3">
        <div>
          <h4 className="text-sm font-medium text-gray-900 dark:text-white">Except — niches we do not sell</h4>
          <p className="text-xs text-gray-500 mt-0.5">
            Comma-separated niches you do not carry. The bot will say you do not sell these instead of
            showing unrelated products.
          </p>
        </div>
        <textarea
          value={exceptText}
          onChange={(e) => setExceptText(e.target.value)}
          rows={5}
          placeholder="after shave, baby care, bb cream, shaving"
          className="w-full rounded-lg border border-gray-300 dark:border-gray-600 bg-white dark:bg-gray-900 px-3 py-2 text-sm text-gray-900 dark:text-gray-100 placeholder:text-gray-400 focus:outline-none focus:ring-2 focus:ring-primary-500"
        />
      </div>
    </div>
  );
}
