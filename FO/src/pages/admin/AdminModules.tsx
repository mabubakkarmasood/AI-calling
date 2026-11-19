import { useEffect, useState, useCallback, useMemo, useRef } from 'react';
import { Link } from 'react-router-dom';
import { Layers, RefreshCw, Save, Pencil, Table2, Zap, CalendarRange, Plus, Trash2, ExternalLink } from 'lucide-react';
import { adminApi } from '../../services/api';
import toast from 'react-hot-toast';
import { labelForBillingUnitContext } from '../../utils/featureModuleUnits';
import {
  type BillingOptionRow,
  buildBillingOptionsFromRow,
  getDefaultBillingUnit,
  applyBillingDraftToRow,
  billingOptionsSummary,
  getAllowedPriceUnitsForPersist,
} from '../../utils/billingOptions';
import { billingGridShowPrice, filterBillingOptionsNoFlat, formatBillingGridTotal } from '../../utils/billingGridHelpers';
import {
  getDefaultMaxDataLimitForRow,
  getMaxDataLimitAbsoluteForRow,
  getMaxDataLimitCap,
} from '../../utils/propertyLimits';
import {
  DEFAULT_VOICE_MIN_BILLABLE_SEC,
  DEFAULT_VOICE_BILLING_BLOCK_SEC,
  isVoiceBillingFeatureKey,
  voiceBillingRulesToPayload,
} from '../../utils/voiceBillingRules';
import {
  customerRateForFeatureKey,
  estimateMinutesCost,
  formatProviderUsd,
  formatProviderUsdExact,
  formatUnitPriceUsd,
  isOpenAiSyncedModule,
  openaiCustomerUsdPerToken,
  openaiWholesaleUsdPerMinute,
  elevenLabsWholesaleUsdPerMinute,
  roundUsd,
  markupFromSellPerMinute,
  parseProviderPricing,
  twilioRateForFeatureKey,
  type ProviderPricingConfig,
} from '../../utils/providerPricing';
import { sortFeatureCategories, CATEGORY_ICONS } from './AdminPackages';

interface BillingPeriodRow {
  id: string;
  months: number;
  label?: string | null;
  sort_order: number;
  is_active: boolean;
}

interface ModuleProp {
  id: string;
  feature_key: string;
  category: string;
  label: string;
  description?: string | null;
  price_unit: string;
  base_price_usd: number;
  individual_price_usd: number;
  data_limit_default?: number | null;
  data_limit_unit?: string | null;
  extra_metadata?: Record<string, unknown> | null;
  sort_order: number;
  is_active: boolean;
}

function normalizeDefaultUnit(allowed: string[], current: string): string {
  if (allowed.includes(current)) return current;
  return allowed[0] ?? current;
}

const ADVANCED_CATEGORY = 'Advanced';

/** Under Advanced: property grid vs global billing-period config (separate feature). */
type AdvancedSubView = 'properties' | 'billing';

export default function AdminModules() {
  const [byCategory, setByCategory] = useState<Record<string, ModuleProp[]>>({});
  const [categories, setCategories] = useState<string[]>([]);
  const [tab, setTab] = useState<string>('');
  const [advancedSubView, setAdvancedSubView] = useState<AdvancedSubView>('properties');
  const [loading, setLoading] = useState(true);
  const [localRows, setLocalRows] = useState<ModuleProp[]>([]);
  const [savingAll, setSavingAll] = useState(false);
  const [editMeta, setEditMeta] = useState<ModuleProp | null>(null);
  const [savingMeta, setSavingMeta] = useState(false);

  const [pricingModal, setPricingModal] = useState<ModuleProp | null>(null);
  const [pricingDraft, setPricingDraft] = useState<{ options: BillingOptionRow[]; defaultUnit: string } | null>(null);
  const [savingPricing, setSavingPricing] = useState(false);
  /** Caps per-line limits in Package Builder for this property. */
  const [packageLimitCapInput, setPackageLimitCapInput] = useState(5000);
  const [calcMinutes, setCalcMinutes] = useState(30);
  const [providerPricing, setProviderPricing] = useState<ProviderPricingConfig>(() =>
    parseProviderPricing(null),
  );

  const voiceContext = useMemo(() => {
    if (!pricingModal || !isVoiceBillingFeatureKey(pricingModal.feature_key)) return null;
    const tw = providerPricing.twilio;
    const featureKey = pricingModal.feature_key;
    const twilioPerMin = twilioRateForFeatureKey(tw, featureKey);
    const customerPerMin = customerRateForFeatureKey(tw, featureKey);
    return {
      featureKey,
      direction: featureKey === 'inbound_calling' ? ('Inbound' as const) : ('Outbound' as const),
      twilioPerMin,
      customerPerMin,
    };
  }, [pricingModal, providerPricing]);

  const voiceMarginOneMin = useMemo(() => {
    if (!voiceContext) return { margin: 0, pct: 0 };
    const m = voiceContext.customerPerMin - voiceContext.twilioPerMin;
    const pct = voiceContext.customerPerMin > 0 ? (m / voiceContext.customerPerMin) * 100 : 0;
    return { margin: m, pct };
  }, [voiceContext]);

  const minutesEstimate = useMemo(() => {
    if (!voiceContext) {
      return {
        minutes: 0,
        twilio_cost_usd: 0,
        openai_cost_usd: 0,
        elevenlabs_cost_usd: 0,
        combined_cost_usd: 0,
        sell_revenue_usd: 0,
        margin_usd: 0,
        margin_percent: 0,
      };
    }
    const openaiPerMin = openaiWholesaleUsdPerMinute(providerPricing.openai);
    const elPerMin = providerPricing.elevenlabs.enabled_globally
      ? elevenLabsWholesaleUsdPerMinute(providerPricing.elevenlabs)
      : 0;
    return estimateMinutesCost(
      calcMinutes,
      voiceContext.twilioPerMin,
      openaiPerMin,
      voiceContext.customerPerMin,
      elPerMin,
    );
  }, [calcMinutes, voiceContext, providerPricing.openai, providerPricing.elevenlabs]);

  const skipPerMinSyncRef = useRef(false);

  const [billingPeriods, setBillingPeriods] = useState<BillingPeriodRow[]>([]);
  const [bpLoading, setBpLoading] = useState(false);
  const [bpModalOpen, setBpModalOpen] = useState(false);
  const [bpMonths, setBpMonths] = useState(3);
  const [bpLabel, setBpLabel] = useState('');
  const [bpSaving, setBpSaving] = useState(false);

  const loadBillingPeriods = useCallback(() => {
    setBpLoading(true);
    adminApi
      .getBillingPeriods()
      .then(({ data }) => {
        const rows = Array.isArray(data?.periods) ? data.periods : [];
        setBillingPeriods(rows as BillingPeriodRow[]);
      })
      .catch(() => toast.error('Failed to load billing periods'))
      .finally(() => setBpLoading(false));
  }, []);

  const loadProviderPricing = useCallback(() => {
    adminApi
      .getProviderPricing()
      .then(({ data }) => setProviderPricing(parseProviderPricing(data)))
      .catch(() => {
        /* keep defaults */
      });
  }, []);

  const load = useCallback(() => {
    setLoading(true);
    loadProviderPricing();
    adminApi
      .getFeatureModuleProperties()
      .then(({ data }) => {
        setByCategory(data.by_category || {});
        const raw = data.categories || Object.keys(data.by_category || {});
        const cats = sortFeatureCategories(raw);
        setCategories(cats);
        setTab((t) => (t && cats.includes(t) ? t : cats.length ? cats[0] : ''));
      })
      .catch(() => toast.error('Failed to load modules'))
      .finally(() => setLoading(false));
  }, [loadProviderPricing]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    loadBillingPeriods();
  }, [loadBillingPeriods]);

  useEffect(() => {
    if (!pricingModal || !voiceContext) return;
    if (skipPerMinSyncRef.current) {
      skipPerMinSyncRef.current = false;
      return;
    }
    const sell = voiceContext.customerPerMin;
    setPricingDraft((d) => {
      if (!d) return d;
      const perMin = d.options.find((o) => o.unit === 'per_minute');
      if (perMin && perMin.price_usd === sell) return d;
      return {
        ...d,
        options: d.options.map((o) =>
          o.unit === 'per_minute' ? { ...o, price_usd: sell } : o,
        ),
      };
    });
  }, [voiceContext, pricingModal]);

  useEffect(() => {
    if (!tab) {
      setLocalRows([]);
      return;
    }
    const rows = byCategory[tab] || [];
    setLocalRows(rows.map((r) => ({ ...r, extra_metadata: r.extra_metadata ? { ...r.extra_metadata } : {} })));
  }, [tab, byCategory]);

  const syncCatalog = async () => {
    try {
      const { data: initial } = await adminApi.getFeatureModuleProperties();
      const hasRows = Object.keys(initial.by_category || {}).length > 0;
      if (!hasRows) {
        const { data } = await adminApi.seedFeatureModules();
        if (data.seeded) toast.success(`Seeded ${data.count} feature properties`);
        else toast(data.message || 'Already seeded');
      } else {
        const { data } = await adminApi.seedMissingFeatureModules();
        const added = Number(data.added ?? 0);
        const updated = Number(data.updated ?? 0);
        if (added > 0 || updated > 0) {
          const parts = [];
          if (added > 0) parts.push(`${added} new`);
          if (updated > 0) parts.push(`${updated} updated`);
          toast.success(`Catalog synced (${parts.join(', ')})`);
        } else {
          toast.success(data.message || 'Catalog is up to date');
        }
      }
      load();
    } catch {
      toast.error('Catalog sync failed');
    }
  };

  const patchRow = (id: string, patch: Partial<ModuleProp>) => {
    setLocalRows((prev) => prev.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  };

  const openPricing = (row: ModuleProp) => {
    if (!tab) return;
    const options = filterBillingOptionsNoFlat(buildBillingOptionsFromRow(row, tab));
    setPricingModal(row);
    setPricingDraft({
      options,
      defaultUnit: getDefaultBillingUnit(row, tab),
    });
    setPackageLimitCapInput(getMaxDataLimitCap(row));
  };

  const saveRow = async (row: ModuleProp) => {
    if (!tab) return;
    const allowed = getAllowedPriceUnitsForPersist(row, tab);
    if (allowed.length === 0) {
      toast.error('Open Pricing and enable at least one billing mode.');
      return;
    }
    const price_unit = normalizeDefaultUnit(allowed, row.price_unit);
    const extra = {
      ...(typeof row.extra_metadata === 'object' && row.extra_metadata ? row.extra_metadata : {}),
      allowed_price_units: allowed,
    };
    await adminApi.updateFeatureModuleProperty(row.id, {
      label: row.label.trim(),
      description: row.description?.trim() || null,
      price_unit,
      base_price_usd: row.base_price_usd,
      individual_price_usd: row.individual_price_usd ?? 0,
      data_limit_default: row.data_limit_default ?? null,
      data_limit_unit: row.data_limit_unit || null,
      sort_order: row.sort_order,
      is_active: row.is_active,
      extra_metadata: extra,
    });
  };

  const saveAllInTab = async () => {
    setSavingAll(true);
    try {
      for (const row of localRows) {
        await saveRow(row);
      }
      toast.success('Saved all rows in this category');
      load();
    } catch (err: unknown) {
      const d = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Save failed');
    } finally {
      setSavingAll(false);
    }
  };

  const savePricingModal = async () => {
    if (!pricingModal || !pricingDraft || !tab) return;
    setSavingPricing(true);
    try {
      let draftForSave = pricingDraft;
      if (isVoiceBillingFeatureKey(pricingModal.feature_key) && voiceContext) {
        const sell = roundUsd(voiceContext.customerPerMin, 4);
        draftForSave = {
          ...pricingDraft,
          options: pricingDraft.options.map((o) =>
            o.unit === 'per_minute' ? { ...o, price_usd: sell } : o,
          ),
        };
      }
      const merged = applyBillingDraftToRow(pricingModal, tab, draftForSave) as ModuleProp;
      const absMax = getMaxDataLimitAbsoluteForRow(merged);
      const requested = Math.floor(Number(packageLimitCapInput) || getDefaultMaxDataLimitForRow(merged));
      const cap = Math.min(absMax, Math.max(1, requested));
      if (requested > absMax) {
        toast(`Max limit capped at ${absMax.toLocaleString()} for this property`, { icon: 'ℹ️' });
      }
      const extraBase: Record<string, unknown> = { ...(merged.extra_metadata || {}), max_data_limit: cap };
      if (isVoiceBillingFeatureKey(pricingModal.feature_key) && voiceContext) {
        const twilioPerMin = voiceContext.twilioPerMin;
        const markup = markupFromSellPerMinute(twilioPerMin, voiceContext.customerPerMin);
        extraBase.voice_billing_rules = voiceBillingRulesToPayload(
          DEFAULT_VOICE_MIN_BILLABLE_SEC,
          DEFAULT_VOICE_BILLING_BLOCK_SEC,
          twilioPerMin,
          markup,
        );
      }
      const mergedWithCap = {
        ...merged,
        extra_metadata: extraBase,
      };
      await saveRow(mergedWithCap);
      setLocalRows((prev) => prev.map((r) => (r.id === mergedWithCap.id ? mergedWithCap : r)));
      toast.success('Pricing saved');
      setPricingModal(null);
      setPricingDraft(null);
      load();
    } catch (err: unknown) {
      const d = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Save failed');
    } finally {
      setSavingPricing(false);
    }
  };

  const saveEditMeta = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!editMeta) return;
    setSavingMeta(true);
    try {
      await adminApi.updateFeatureModuleProperty(editMeta.id, {
        label: editMeta.label.trim(),
        description: editMeta.description?.trim() || null,
        price_unit: editMeta.price_unit,
        base_price_usd: editMeta.base_price_usd,
        individual_price_usd: editMeta.individual_price_usd ?? 0,
        data_limit_default: editMeta.data_limit_default ?? null,
        data_limit_unit: editMeta.data_limit_unit || null,
        sort_order: editMeta.sort_order,
        is_active: editMeta.is_active,
        extra_metadata: editMeta.extra_metadata || {},
      });
      toast.success('Saved');
      setEditMeta(null);
      load();
    } catch (err: unknown) {
      const d = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Save failed');
    } finally {
      setSavingMeta(false);
    }
  };

  const updateDraftOption = (unit: string, patch: Partial<BillingOptionRow>) => {
    if (
      unit === 'per_minute' &&
      pricingModal &&
      isVoiceBillingFeatureKey(pricingModal.feature_key)
    ) {
      toast('Customer $/min is set in Config → Twilio', { icon: 'ℹ️' });
      return;
    }
    setPricingDraft((d) => {
      if (!d) return d;
      let nextPatch = { ...patch };
      if ('data_limit' in patch && patch.data_limit != null && patch.data_limit !== undefined) {
        const howManyCap = Math.max(1, Math.floor(Number(packageLimitCapInput) || 1));
        nextPatch = {
          ...nextPatch,
          data_limit: Math.min(howManyCap, Math.max(0, Math.floor(Number(patch.data_limit)))),
        };
      }
      if ('price_for' in patch && patch.price_for != null && patch.price_for !== undefined) {
        nextPatch = {
          ...nextPatch,
          price_for: Math.max(1, Math.floor(Number(patch.price_for) || 1)),
        };
      }
      return {
        ...d,
        options: d.options.map((o) => (o.unit === unit ? { ...o, ...nextPatch } : o)),
      };
    });
  };

  if (loading && !categories.length) {
    return (
      <div className="flex justify-center py-16">
        <div className="w-8 h-8 border-2 border-amber-500/30 border-t-amber-500 rounded-full animate-spin" />
      </div>
    );
  }

  const saveBillingPeriod = async (e: React.FormEvent) => {
    e.preventDefault();
    const m = Math.floor(Number(bpMonths));
    if (!Number.isFinite(m) || m < 1 || m > 60) {
      toast.error('Months must be between 1 and 60');
      return;
    }
    setBpSaving(true);
    try {
      await adminApi.createBillingPeriod({
        months: m,
        label: bpLabel.trim() || null,
      });
      toast.success('Billing period created');
      setBpModalOpen(false);
      setBpLabel('');
      setBpMonths(3);
      loadBillingPeriods();
    } catch (err: unknown) {
      const d = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Could not create billing period');
    } finally {
      setBpSaving(false);
    }
  };

  const removeBillingPeriod = async (row: BillingPeriodRow) => {
    if (!confirm(`Remove ${row.months}-month billing period? Packages referencing it may need updating.`)) return;
    try {
      await adminApi.deleteBillingPeriod(row.id);
      toast.success('Billing period removed');
      loadBillingPeriods();
    } catch (err: unknown) {
      const d = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Could not remove');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-gray-900 dark:text-white flex items-center gap-2">
            <Layers className="w-7 h-7 text-amber-500" /> Modules
          </h1>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 max-w-2xl">
            Click a property to open pricing: pick the default billing mode with one control, set price and limit per
            mode (all modes are available in Package Builder). Names are fixed per mode.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" onClick={syncCatalog} className="btn-secondary flex items-center gap-2 text-sm">
            <RefreshCw className="w-4 h-4" /> Sync catalog
          </button>
          {localRows.length > 0 && !(tab === ADVANCED_CATEGORY && advancedSubView === 'billing') && (
            <button
              type="button"
              onClick={saveAllInTab}
              disabled={savingAll}
              className="btn-primary flex items-center gap-2 text-sm"
            >
              <Save className="w-4 h-4" /> {savingAll ? 'Saving…' : `Save ${tab || ''}`}
            </button>
          )}
        </div>
      </div>

      {categories.length === 0 ? (
        <p className="text-gray-500 text-sm">No properties yet. Click &quot;Sync catalog&quot; to create rows from the platform feature list.</p>
      ) : (
        <div className="rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden bg-white dark:bg-gray-900/40">
          <div className="flex flex-col md:flex-row md:min-h-[min(68vh,560px)]">
            <nav
              className="flex flex-col gap-1 p-2 md:w-52 lg:w-60 shrink-0 border-b md:border-b-0 md:border-r border-gray-200 dark:border-gray-700 bg-gray-50/90 dark:bg-gray-800/50 max-h-[min(42vh,300px)] md:max-h-none md:overflow-y-auto overflow-y-auto overflow-x-hidden [scrollbar-width:thin]"
              aria-label="Module categories"
            >
              {categories.map((c) => {
                const Icon = CATEGORY_ICONS[c] || Zap;
                if (c === ADVANCED_CATEGORY) {
                  const propsSel = tab === ADVANCED_CATEGORY && advancedSubView === 'properties';
                  const billingSel = tab === ADVANCED_CATEGORY && advancedSubView === 'billing';
                  return (
                    <div key={ADVANCED_CATEGORY} className="flex flex-col gap-0.5">
                      <button
                        type="button"
                        onClick={() => {
                          setTab(ADVANCED_CATEGORY);
                          setAdvancedSubView('properties');
                        }}
                        className={`w-full flex items-start gap-2.5 rounded-lg px-2.5 py-2.5 text-left transition-colors ${
                          propsSel
                            ? 'bg-amber-500/20 text-amber-900 dark:text-amber-100 ring-1 ring-amber-500/40 shadow-sm'
                            : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800/80'
                        }`}
                      >
                        <Icon
                          className={`w-4 h-4 shrink-0 mt-0.5 ${propsSel ? 'text-amber-600 dark:text-amber-400' : 'text-gray-400'}`}
                        />
                        <span className="text-[11px] sm:text-xs font-semibold leading-snug">{c}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setTab(ADVANCED_CATEGORY);
                          setAdvancedSubView('billing');
                        }}
                        className={`w-full flex items-start gap-2 rounded-lg py-2 pl-7 pr-2.5 text-left transition-colors ${
                          billingSel
                            ? 'bg-amber-500/20 text-amber-900 dark:text-amber-100 ring-1 ring-amber-500/40 shadow-sm'
                            : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800/80'
                        }`}
                      >
                        <CalendarRange
                          className={`w-3.5 h-3.5 shrink-0 mt-0.5 ${billingSel ? 'text-amber-600 dark:text-amber-400' : 'text-gray-400'}`}
                        />
                        <span className="text-[10px] sm:text-[11px] font-semibold leading-snug">Billing periods</span>
                      </button>
                    </div>
                  );
                }
                const sel = tab === c;
                return (
                  <button
                    key={c}
                    type="button"
                    onClick={() => {
                      setTab(c);
                      setAdvancedSubView('properties');
                    }}
                    className={`w-full flex items-start gap-2.5 rounded-lg px-2.5 py-2.5 text-left transition-colors ${
                      sel
                        ? 'bg-amber-500/20 text-amber-900 dark:text-amber-100 ring-1 ring-amber-500/40 shadow-sm'
                        : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800/80'
                    }`}
                  >
                    <Icon className={`w-4 h-4 shrink-0 mt-0.5 ${sel ? 'text-amber-600 dark:text-amber-400' : 'text-gray-400'}`} />
                    <span className="text-[11px] sm:text-xs font-semibold leading-snug">{c}</span>
                  </button>
                );
              })}
            </nav>

            <div className="flex-1 min-w-0 flex flex-col border-t md:border-t-0 md:border-l border-gray-200 dark:border-gray-700">
            {tab === ADVANCED_CATEGORY && advancedSubView === 'billing' ? (
              <div className="p-4 md:p-6 flex-1 overflow-y-auto min-h-0">
                <div className="rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/40 p-4 shadow-sm max-w-3xl">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <h2 className="text-sm font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                        <CalendarRange className="w-4 h-4 text-amber-500" /> Billing periods
                      </h2>
                      <p className="text-xs text-gray-500 dark:text-gray-400 mt-1 max-w-2xl">
                        Defines renewal lengths (1 / 3 / 9 / 12 months, etc.) for Packages, Promotions, and checkout. Add{' '}
                        <strong className="text-gray-600 dark:text-gray-300">1 month</strong> here if you want it as an
                        explicit selectable term alongside multi-month options.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setBpModalOpen(true)}
                      className="btn-primary inline-flex items-center gap-2 text-sm"
                    >
                      <Plus className="w-4 h-4" /> Create
                    </button>
                  </div>
                  {bpLoading ? (
                    <p className="text-xs text-gray-400 mt-3">Loading…</p>
                  ) : billingPeriods.length === 0 ? (
                    <p className="text-xs text-gray-500 mt-3">
                      No extra periods yet — defaults (3 / 9 / 12) apply until you create rows.
                    </p>
                  ) : (
                    <ul className="mt-3 divide-y divide-gray-100 dark:divide-gray-700/80">
                      {billingPeriods.map((p) => (
                        <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
                          <span className="text-gray-800 dark:text-gray-200">
                            <span className="font-medium tabular-nums">{p.months}</span> months
                            {p.label ? <span className="text-gray-500 dark:text-gray-400 ml-2">— {p.label}</span> : null}
                          </span>
                          <button
                            type="button"
                            onClick={() => removeBillingPeriod(p)}
                            className="inline-flex items-center gap-1 text-xs text-red-600 dark:text-red-400 hover:underline"
                          >
                            <Trash2 className="w-3.5 h-3.5" /> Remove
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                  <p className="text-[10px] text-gray-400 mt-2">
                    <strong>{billingPeriods.length}</strong> period{billingPeriods.length === 1 ? '' : 's'} in database.
                  </p>
                </div>
              </div>
            ) : (
            <>
            <div className="overflow-x-auto max-h-[calc(100vh-14rem)] overflow-y-auto flex-1 min-h-0">
              <table className="min-w-[640px] w-full border-collapse text-sm">
                <thead className="sticky top-0 z-20 bg-gray-100 dark:bg-gray-800 shadow-sm">
                  <tr className="text-left text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400">
                    <th className="border-b border-gray-200 dark:border-gray-700 px-3 py-2 min-w-[220px]">Property</th>
                    <th className="border-b border-gray-200 dark:border-gray-700 px-2 py-2 text-center w-14">On</th>
                    <th className="border-b border-gray-200 dark:border-gray-700 px-3 py-2 min-w-[240px]">Billing summary</th>
                    <th className="border-b border-gray-200 dark:border-gray-700 px-2 py-2 w-36">Pricing</th>
                    <th className="border-b border-gray-200 dark:border-gray-700 px-2 py-2 w-12" />
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-700/80">
                  {localRows.map((row) => (
                    <tr
                      key={row.id}
                      className="hover:bg-amber-50/40 dark:hover:bg-amber-900/10 cursor-pointer"
                      onClick={() => openPricing(row)}
                    >
                      <td className="px-3 py-3 align-top">
                        <p className="font-medium text-gray-900 dark:text-white leading-tight">{row.label}</p>
                        <p className="text-[10px] font-mono text-gray-400 mt-0.5">{row.feature_key}</p>
                        {isOpenAiSyncedModule(row.feature_key) && (
                          <p className="text-[10px] text-violet-600 dark:text-violet-400 mt-0.5">
                            OpenAI config →{' '}
                            {row.feature_key === 'embed_chat_widget'
                              ? `${formatUnitPriceUsd(openaiCustomerUsdPerToken(providerPricing.openai))}/token (add-ons)`
                              : `${formatUnitPriceUsd(row.base_price_usd)}/token`}
                          </p>
                        )}
                        {row.description && (
                          <p className="text-[10px] text-gray-500 mt-1 line-clamp-2" title={row.description || ''}>
                            {row.description}
                          </p>
                        )}
                      </td>
                      <td className="px-2 py-3 text-center align-middle" onClick={(e) => e.stopPropagation()}>
                        <input
                          type="checkbox"
                          className="rounded accent-amber-500"
                          checked={row.is_active}
                          onChange={(e) => patchRow(row.id, { is_active: e.target.checked })}
                        />
                      </td>
                      <td className="px-3 py-3 align-middle text-xs text-gray-600 dark:text-gray-300">
                        {tab ? billingOptionsSummary(row, tab) : '—'}
                      </td>
                      <td className="px-2 py-3 align-middle" onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          onClick={() => openPricing(row)}
                          className="btn-secondary inline-flex items-center gap-1.5 text-xs py-1.5 px-2.5"
                        >
                          <Table2 className="w-3.5 h-3.5" /> Edit grid
                        </button>
                      </td>
                      <td className="px-2 py-3 align-middle" onClick={(e) => e.stopPropagation()}>
                        <button
                          type="button"
                          className="p-1.5 rounded-lg text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800"
                          title="Edit name & description"
                          onClick={() => setEditMeta({ ...row })}
                        >
                          <Pencil className="w-4 h-4" />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="text-[10px] text-gray-400 px-3 py-2 border-t border-gray-100 dark:border-gray-800 bg-gray-50/50 dark:bg-gray-900/50 shrink-0">
              Edit grid: Price for N units × (How many ÷ Price for) = Show price. Changing Price, Price for, or How many updates Show price.
            </p>
            </>
            )}
            </div>
          </div>
        </div>
      )}

      {pricingModal && pricingDraft && tab && (
        <div
          className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4 bg-black/50"
          onClick={() => !savingPricing && (setPricingModal(null), setPricingDraft(null))}
        >
          <div
            className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl max-w-4xl w-full border border-gray-200 dark:border-gray-700 max-h-[90vh] flex flex-col"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-800 shrink-0">
              <h2 className="font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                <Table2 className="w-5 h-5 text-amber-500" /> Pricing — {pricingModal.label}
              </h2>
              <p className="text-xs text-gray-400 font-mono mt-1">{pricingModal.feature_key}</p>
            </div>
            <div className="overflow-auto p-4 flex-1 min-h-0">
              <table className="w-full border-collapse text-xs sm:text-sm">
                <thead>
                  <tr className="text-left text-[10px] font-semibold uppercase tracking-wide text-gray-500 dark:text-gray-400 border-b border-gray-200 dark:border-gray-700">
                    <th className="py-2 pr-2 w-12 text-center">Default</th>
                    <th className="py-2 pr-2 min-w-[100px]">Mode</th>
                    <th className="py-2 pr-2 w-24 text-right">Price ($)</th>
                    <th className="py-2 pr-2 w-24 text-right">Price for</th>
                    <th className="py-2 pr-2 w-24 text-right">How many</th>
                    <th className="py-2 w-28 text-right">Show price ($)</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-100 dark:divide-gray-700/80">
                  {pricingDraft.options.map((opt) => (
                    <tr key={opt.id}>
                      <td className="py-2 pr-2 text-center align-middle">
                        <input
                          type="radio"
                          name="default-billing-unit"
                          className="accent-amber-500"
                          checked={pricingDraft.defaultUnit === opt.unit}
                          onChange={() => setPricingDraft((d) => (d ? { ...d, defaultUnit: opt.unit } : d))}
                        />
                      </td>
                      <td className="py-2 pr-2 align-middle">
                        <span className="text-gray-900 dark:text-white font-medium">
                          {labelForBillingUnitContext(opt.unit, tab, pricingModal.feature_key)}
                        </span>
                      </td>
                      <td className="py-2 pr-2 align-middle">
                        {voiceContext && opt.unit === 'per_minute' ? (
                          <span className="block text-right text-xs tabular-nums font-medium text-gray-700 dark:text-gray-300">
                            {formatProviderUsdExact(voiceContext.customerPerMin)}
                          </span>
                        ) : (
                          <input
                            type="number"
                            min={0}
                            step={0.01}
                            className="input-field w-full text-xs py-1 text-right"
                            value={opt.price_usd}
                            onChange={(e) => updateDraftOption(opt.unit, { price_usd: +e.target.value })}
                          />
                        )}
                      </td>
                      <td className="py-2 pr-2 align-middle">
                        <input
                          type="number"
                          min={1}
                          step={1}
                          className="input-field w-full text-xs py-1 text-right"
                          value={opt.price_for ?? 1}
                          onChange={(e) =>
                            updateDraftOption(opt.unit, {
                              price_for: e.target.value === '' ? 1 : +e.target.value,
                            })
                          }
                        />
                      </td>
                      <td className="py-2 align-middle">
                        <input
                          type="number"
                          min={0}
                          className="input-field w-full text-xs py-1 text-right"
                          placeholder="—"
                          value={opt.data_limit ?? ''}
                          onChange={(e) =>
                            updateDraftOption(opt.unit, {
                              data_limit: e.target.value === '' ? null : +e.target.value,
                            })
                          }
                        />
                      </td>
                      <td className="py-2 align-middle text-right tabular-nums font-semibold text-emerald-700 dark:text-emerald-400">
                        {formatBillingGridTotal(
                          billingGridShowPrice(opt.price_usd, opt.price_for ?? 1, opt.data_limit),
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {pricingModal && voiceContext && (
                <div className="mt-4 space-y-4">
                  <p className="text-[11px] text-gray-500 dark:text-gray-400">
                    {voiceContext.direction} — customer $/min comes from{' '}
                    <Link
                      to="/admin/config/twilio"
                      className="text-sky-600 dark:text-sky-400 hover:underline inline-flex items-center gap-0.5"
                    >
                      Config → Twilio <ExternalLink className="w-3 h-3" />
                    </Link>
                    . Syncs to <strong>Per min</strong> above when you save.
                  </p>

                  <div className="rounded-xl border border-emerald-200/70 dark:border-emerald-900/50 bg-emerald-50/20 dark:bg-emerald-950/10 p-4 space-y-3">
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-emerald-700 dark:text-emerald-400">
                      Customer charge ($/min) — from Config
                    </p>
                    <p className="text-2xl font-bold tabular-nums text-emerald-800 dark:text-emerald-300">
                      {formatProviderUsdExact(voiceContext.customerPerMin)}
                      <span className="text-sm font-normal text-gray-500 ml-2">per minute</span>
                    </p>

                    <div className="rounded-lg bg-slate-50 dark:bg-gray-950/40 border border-slate-200/60 dark:border-slate-700/60 px-3 py-2.5 space-y-1.5 text-xs font-mono text-gray-700 dark:text-gray-300">
                      <p className="text-[10px] font-sans font-semibold uppercase tracking-wide text-gray-500">
                        Per 1 billable minute
                      </p>
                      <p>Twilio costs us = {formatProviderUsdExact(voiceContext.twilioPerMin)}</p>
                      <p>
                        Customer pays ={' '}
                        <span className="text-emerald-700 dark:text-emerald-400 font-semibold">
                          {formatProviderUsdExact(voiceContext.customerPerMin)}
                        </span>
                      </p>
                      <p>
                        Margin = {formatProviderUsdExact(voiceContext.customerPerMin)} −{' '}
                        {formatProviderUsdExact(voiceContext.twilioPerMin)} ={' '}
                        <span className="font-semibold">
                          {formatProviderUsdExact(voiceMarginOneMin.margin)}
                        </span>
                        {voiceContext.customerPerMin > 0
                          ? ` (${voiceMarginOneMin.pct.toFixed(1)}%)`
                          : ''}
                      </p>
                    </div>
                  </div>

                  <div className="rounded-xl border border-violet-200/60 dark:border-violet-900/50 bg-violet-50/40 dark:bg-violet-950/20 p-4 space-y-3">
                    <p className="text-[10px] font-semibold uppercase tracking-wide text-gray-500">
                      Minute calculator (Twilio + OpenAI
                      {providerPricing.elevenlabs.enabled_globally ? ' + ElevenLabs' : ''} vs customer)
                    </p>
                    <p className="text-[11px] text-gray-500 dark:text-gray-400">
                      OpenAI wholesale from{' '}
                      <Link
                        to="/admin/config/openai"
                        className="text-violet-600 dark:text-violet-400 hover:underline inline-flex items-center gap-0.5"
                      >
                        Config → OpenAI <ExternalLink className="w-3 h-3" />
                      </Link>
                      : {formatProviderUsdExact(openaiWholesaleUsdPerMinute(providerPricing.openai))}/min
                    </p>
                    <div className="w-28">
                      <label className="block text-[11px] font-medium text-gray-600 dark:text-gray-400 mb-1">
                        Minutes
                      </label>
                      <input
                        type="number"
                        min={0}
                        step={1}
                        className="input-field w-full text-sm py-1.5"
                        value={calcMinutes}
                        onChange={(e) => setCalcMinutes(+e.target.value)}
                      />
                    </div>
                    <dl className="space-y-1.5 text-[11px]">
                      <div className="flex justify-between gap-2">
                        <dt className="text-gray-500">
                          Twilio charges us ({calcMinutes} × {formatProviderUsdExact(voiceContext.twilioPerMin)})
                        </dt>
                        <dd className="font-medium tabular-nums">
                          {formatProviderUsd(minutesEstimate.twilio_cost_usd)}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-gray-500">
                          OpenAI charges us ({calcMinutes} ×{' '}
                          {formatProviderUsdExact(openaiWholesaleUsdPerMinute(providerPricing.openai))})
                        </dt>
                        <dd className="font-medium tabular-nums">
                          {formatProviderUsd(minutesEstimate.openai_cost_usd)}
                        </dd>
                      </div>
                      {providerPricing.elevenlabs.enabled_globally ? (
                        <div className="flex justify-between gap-2">
                          <dt className="text-gray-500">
                            ElevenLabs TTS (
                            {calcMinutes} ×{' '}
                            {formatProviderUsdExact(
                              elevenLabsWholesaleUsdPerMinute(providerPricing.elevenlabs),
                            )}
                            ) —{' '}
                            <Link
                              to="/admin/config/elevenlabs"
                              className="text-sky-600 dark:text-sky-400 hover:underline inline-flex items-center gap-0.5"
                            >
                              Config <ExternalLink className="w-3 h-3" />
                            </Link>
                          </dt>
                          <dd className="font-medium tabular-nums">
                            {formatProviderUsd(minutesEstimate.elevenlabs_cost_usd)}
                          </dd>
                        </div>
                      ) : null}
                      <div className="flex justify-between gap-2">
                        <dt className="text-gray-500">Combined wholesale</dt>
                        <dd className="font-medium tabular-nums">
                          {formatProviderUsd(minutesEstimate.combined_cost_usd)}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2">
                        <dt className="text-gray-500">
                          Customer pays ({calcMinutes} × {formatProviderUsdExact(voiceContext.customerPerMin)})
                        </dt>
                        <dd className="font-semibold text-emerald-700 dark:text-emerald-400 tabular-nums">
                          {formatProviderUsd(minutesEstimate.sell_revenue_usd)}
                        </dd>
                      </div>
                      <div className="flex justify-between gap-2 border-t border-violet-200/50 dark:border-violet-800/50 pt-2">
                        <dt className="text-gray-600 font-medium">Margin</dt>
                        <dd className="font-bold tabular-nums">
                          {formatProviderUsd(minutesEstimate.margin_usd)} (
                          {minutesEstimate.margin_percent.toFixed(1)}%)
                        </dd>
                      </div>
                    </dl>
                  </div>
                </div>
              )}
              <div className="mt-4 rounded-xl border border-amber-200/50 dark:border-amber-900/40 bg-amber-50/40 dark:bg-amber-950/20 px-4 py-3">
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                  Max limit for packages (this property)
                </label>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="number"
                    min={1}
                    max={pricingModal ? getMaxDataLimitAbsoluteForRow(pricingModal) : 5000}
                    className="input-field w-28 text-sm py-1.5"
                    value={packageLimitCapInput}
                    onChange={(e) => setPackageLimitCapInput(+e.target.value)}
                    onBlur={() => {
                      const absMax = pricingModal ? getMaxDataLimitAbsoluteForRow(pricingModal) : 5000;
                      const n = Math.floor(Number(packageLimitCapInput));
                      if (!Number.isFinite(n) || n < 1) {
                        setPackageLimitCapInput(pricingModal ? getDefaultMaxDataLimitForRow(pricingModal) : 5000);
                        return;
                      }
                      setPackageLimitCapInput(Math.min(absMax, Math.max(1, n)));
                    }}
                  />
                  <span className="text-[11px] text-gray-500 dark:text-gray-400">
                    Package Builder line limits cannot exceed this (1–
                    {(pricingModal ? getMaxDataLimitAbsoluteForRow(pricingModal) : 5000).toLocaleString()}
                    ). Saved when you click <strong>Save pricing</strong>.
                  </span>
                </div>
              </div>
            </div>
            <div className="px-5 py-4 border-t border-gray-100 dark:border-gray-800 flex gap-2 justify-end shrink-0">
              <button
                type="button"
                className="btn-secondary"
                disabled={savingPricing}
                onClick={() => {
                  setPricingModal(null);
                  setPricingDraft(null);
                }}
              >
                Cancel
              </button>
              <button type="button" className="btn-primary" disabled={savingPricing} onClick={savePricingModal}>
                {savingPricing ? 'Saving…' : 'Save pricing'}
              </button>
            </div>
          </div>
        </div>
      )}

      {bpModalOpen && (
        <div
          className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4 bg-black/50"
          onClick={() => !bpSaving && setBpModalOpen(false)}
        >
          <form
            onSubmit={saveBillingPeriod}
            onClick={(e) => e.stopPropagation()}
            className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl max-w-md w-full border border-gray-200 dark:border-gray-700"
          >
            <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-800">
              <h2 className="font-semibold text-gray-900 dark:text-white">Create billing period</h2>
              <p className="text-xs text-gray-400 mt-1">
                Renewal length in months (2–60). The 1-month base rate is always available and is not stored here.
              </p>
            </div>
            <div className="p-5 space-y-3">
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Months</label>
                <input
                  type="number"
                  min={1}
                  max={60}
                  className="input-field w-full"
                  value={bpMonths}
                  onChange={(e) => setBpMonths(+e.target.value)}
                  required
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Label (optional)</label>
                <input
                  className="input-field w-full"
                  value={bpLabel}
                  onChange={(e) => setBpLabel(e.target.value)}
                  placeholder="e.g. 6 months prepaid"
                />
              </div>
            </div>
            <div className="px-5 py-4 border-t border-gray-100 dark:border-gray-800 flex gap-2 justify-end">
              <button type="button" className="btn-secondary" disabled={bpSaving} onClick={() => setBpModalOpen(false)}>
                Cancel
              </button>
              <button type="submit" className="btn-primary" disabled={bpSaving}>
                {bpSaving ? 'Saving…' : 'Create'}
              </button>
            </div>
          </form>
        </div>
      )}

      {editMeta && (
        <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center p-4 bg-black/40" onClick={() => setEditMeta(null)}>
          <form
            onSubmit={saveEditMeta}
            onClick={(e) => e.stopPropagation()}
            className="bg-white dark:bg-gray-900 rounded-2xl shadow-xl max-w-md w-full border border-gray-200 dark:border-gray-700"
          >
            <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-800">
              <h2 className="font-semibold text-gray-900 dark:text-white">Name &amp; description</h2>
              <p className="text-xs text-gray-400 font-mono mt-1">{editMeta.feature_key}</p>
            </div>
            <div className="p-5 space-y-3">
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Label</label>
                <input
                  className="input-field w-full"
                  value={editMeta.label}
                  onChange={(e) => setEditMeta({ ...editMeta, label: e.target.value })}
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-gray-500 mb-1">Description</label>
                <textarea
                  className="input-field w-full text-sm min-h-[80px]"
                  value={editMeta.description || ''}
                  onChange={(e) => setEditMeta({ ...editMeta, description: e.target.value })}
                />
              </div>
            </div>
            <div className="px-5 py-4 border-t border-gray-100 dark:border-gray-800 flex gap-2 justify-end">
              <button type="button" className="btn-secondary" onClick={() => setEditMeta(null)}>
                Cancel
              </button>
              <button type="submit" className="btn-primary" disabled={savingMeta}>
                {savingMeta ? 'Saving…' : 'Save'}
              </button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
