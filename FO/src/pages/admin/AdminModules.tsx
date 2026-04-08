import { useEffect, useState, useCallback } from 'react';
import { Layers, RefreshCw, Save, Pencil, Table2 } from 'lucide-react';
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
import { MAX_PROPERTY_DATA_LIMIT_ABS } from '../../utils/propertyLimits';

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

export default function AdminModules() {
  const [byCategory, setByCategory] = useState<Record<string, ModuleProp[]>>({});
  const [categories, setCategories] = useState<string[]>([]);
  const [tab, setTab] = useState<string>('');
  const [loading, setLoading] = useState(true);
  const [localRows, setLocalRows] = useState<ModuleProp[]>([]);
  const [savingAll, setSavingAll] = useState(false);
  const [editMeta, setEditMeta] = useState<ModuleProp | null>(null);
  const [savingMeta, setSavingMeta] = useState(false);

  const [pricingModal, setPricingModal] = useState<ModuleProp | null>(null);
  const [pricingDraft, setPricingDraft] = useState<{ options: BillingOptionRow[]; defaultUnit: string } | null>(null);
  const [savingPricing, setSavingPricing] = useState(false);
  /** Caps per-line limits in Package Builder for this property (1…5000). */
  const [packageLimitCapInput, setPackageLimitCapInput] = useState(MAX_PROPERTY_DATA_LIMIT_ABS);

  const load = useCallback(() => {
    setLoading(true);
    adminApi
      .getFeatureModuleProperties()
      .then(({ data }) => {
        setByCategory(data.by_category || {});
        const cats = data.categories || Object.keys(data.by_category || {});
        setCategories(cats);
        setTab((t) => (t || (cats.length ? cats[0] : '')));
      })
      .catch(() => toast.error('Failed to load modules'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!tab) {
      setLocalRows([]);
      return;
    }
    const rows = byCategory[tab] || [];
    setLocalRows(rows.map((r) => ({ ...r, extra_metadata: r.extra_metadata ? { ...r.extra_metadata } : {} })));
  }, [tab, byCategory]);

  const seed = async () => {
    try {
      const { data } = await adminApi.seedFeatureModules();
      if (data.seeded) toast.success(`Seeded ${data.count} feature properties`);
      else toast(data.message || 'Already seeded');
      load();
    } catch {
      toast.error('Seed failed');
    }
  };

  const patchRow = (id: string, patch: Partial<ModuleProp>) => {
    setLocalRows((prev) => prev.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  };

  const openPricing = (row: ModuleProp) => {
    if (!tab) return;
    setPricingModal(row);
    setPricingDraft({
      options: buildBillingOptionsFromRow(row, tab),
      defaultUnit: getDefaultBillingUnit(row, tab),
    });
    const raw =
      row.extra_metadata && typeof row.extra_metadata === 'object' && 'max_data_limit' in row.extra_metadata
        ? Number((row.extra_metadata as { max_data_limit?: number }).max_data_limit)
        : NaN;
    setPackageLimitCapInput(
      Number.isFinite(raw) && raw > 0 ? Math.min(MAX_PROPERTY_DATA_LIMIT_ABS, Math.max(1, Math.floor(raw))) : MAX_PROPERTY_DATA_LIMIT_ABS,
    );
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
      const merged = applyBillingDraftToRow(pricingModal, tab, pricingDraft) as ModuleProp;
      const cap = Math.min(
        MAX_PROPERTY_DATA_LIMIT_ABS,
        Math.max(1, Math.floor(Number(packageLimitCapInput) || MAX_PROPERTY_DATA_LIMIT_ABS)),
      );
      const mergedWithCap = {
        ...merged,
        extra_metadata: { ...(merged.extra_metadata || {}), max_data_limit: cap },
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
    setPricingDraft((d) => {
      if (!d) return d;
      let nextPatch = { ...patch };
      if ('data_limit' in patch && patch.data_limit != null && patch.data_limit !== undefined) {
        nextPatch = {
          ...nextPatch,
          data_limit: Math.min(
            MAX_PROPERTY_DATA_LIMIT_ABS,
            Math.max(0, Math.floor(Number(patch.data_limit))),
          ),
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
          <button type="button" onClick={seed} className="btn-secondary flex items-center gap-2 text-sm">
            <RefreshCw className="w-4 h-4" /> Seed from catalog
          </button>
          {localRows.length > 0 && (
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
        <p className="text-gray-500 text-sm">No properties yet. Click &quot;Seed from catalog&quot; to create rows from the platform feature list.</p>
      ) : (
        <>
          <div className="flex flex-wrap gap-x-1 gap-y-2 pb-2 border-b border-gray-200 dark:border-gray-700">
            {categories.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => setTab(c)}
                className={`px-3 sm:px-4 py-2 rounded-t-lg text-sm font-medium transition-colors ${
                  tab === c
                    ? 'bg-amber-500/15 text-amber-800 dark:text-amber-200 border-b-2 border-amber-500 -mb-px'
                    : 'text-gray-500 hover:text-gray-800 dark:hover:text-gray-200'
                }`}
              >
                {c}
              </button>
            ))}
          </div>

          <div className="rounded-xl border border-gray-200 dark:border-gray-700 overflow-hidden bg-white dark:bg-gray-900/40">
            <div className="overflow-x-auto max-h-[calc(100vh-14rem)] overflow-y-auto">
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
            <p className="text-[10px] text-gray-400 px-3 py-2 border-t border-gray-100 dark:border-gray-800 bg-gray-50/50 dark:bg-gray-900/50">
              Row click or &quot;Edit grid&quot; opens property-level pricing. The radio marks the default mode; Package Builder lists every mode with its price and limit.
            </p>
          </div>
        </>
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
                    <th className="py-2 pr-2 min-w-[140px]">Mode</th>
                    <th className="py-2 pr-2 w-28 text-right">Price ($)</th>
                    <th className="py-2 w-28 text-right">Limit</th>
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
                        <input
                          type="number"
                          min={0}
                          step={0.01}
                          className="input-field w-full text-xs py-1 text-right"
                          value={opt.price_usd}
                          onChange={(e) => updateDraftOption(opt.unit, { price_usd: +e.target.value })}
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
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="mt-4 rounded-xl border border-amber-200/50 dark:border-amber-900/40 bg-amber-50/40 dark:bg-amber-950/20 px-4 py-3">
                <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">
                  Max limit for packages (this property)
                </label>
                <div className="flex flex-wrap items-center gap-2">
                  <input
                    type="number"
                    min={1}
                    max={MAX_PROPERTY_DATA_LIMIT_ABS}
                    className="input-field w-28 text-sm py-1.5"
                    value={packageLimitCapInput}
                    onChange={(e) => setPackageLimitCapInput(+e.target.value)}
                  />
                  <span className="text-[11px] text-gray-500 dark:text-gray-400">
                    Package Builder line limits cannot exceed this (1–{MAX_PROPERTY_DATA_LIMIT_ABS}).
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
