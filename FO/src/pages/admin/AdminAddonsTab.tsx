import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Layers, Loader2, Pencil, Plus, Trash2, AlertTriangle, Zap, X } from 'lucide-react';
import toast from 'react-hot-toast';
import { adminApi } from '../../services/api';
import { getLinePriceAndLimitForRow, inferDataLimitUnit } from '../../utils/billingOptions';
import { clampDataLimitForPackage, getMaxDataLimitCap } from '../../utils/propertyLimits';
import { resolvePackageLimitUnit } from '../../utils/packageLimitUnits';
import { getPackageUnitOptionsForRow } from '../../utils/packageUnitOptions';
import { labelForBillingUnitContext } from '../../utils/featureModuleUnits';
import { addonPackPriceFromOpenai, formatUnitPriceUsd, parseProviderPricing } from '../../utils/providerPricing';
import { CATEGORY_ICONS, FEATURES_CATALOG, sortFeatureCategories } from './AdminPackages';

export interface AddonRow {
  id: string;
  slug: string;
  feature_key: string;
  name: string;
  description: string | null;
  unit: string;
  quantity: number;
  price: number;
  individual_price: number | null;
  is_active: boolean;
  sort_order: number;
}

interface ModuleRow {
  feature_key: string;
  category: string;
  label: string;
  description?: string | null;
  price_unit: string;
  base_price_usd: number;
  individual_price_usd?: number;
  data_limit_default?: number | null;
  data_limit_unit?: string | null;
  extra_metadata?: Record<string, unknown> | null;
  is_active: boolean;
}

type ModuleByCategory = Record<string, ModuleRow[]>;

const emptyForm = () => ({
  slug: '',
  feature_key: '',
  price_unit: '',
  name: '',
  description: '',
  unit: '',
  quantity: 100,
  price: 0,
  is_active: true,
  sort_order: 0,
});

function catalogLabel(featureKey: string): string {
  return FEATURES_CATALOG.find((f) => f.key === featureKey)?.label ?? featureKey;
}

function categoryForFeature(moduleByCategory: ModuleByCategory, featureKey: string): string | undefined {
  for (const [cat, rows] of Object.entries(moduleByCategory)) {
    if (rows.some((r) => r.feature_key === featureKey)) return cat;
  }
  return undefined;
}

/** Add-on packs are one-time lifetime credits — exclude subscription monthly mode. */
function getAddonModeOptions(row: ModuleRow) {
  return getPackageUnitOptionsForRow(row).filter((o) => o.value !== 'per_month');
}

function creditUnitForMode(row: ModuleRow, priceUnit: string): string {
  return (
    resolvePackageLimitUnit(row, priceUnit, null) ||
    inferDataLimitUnit(priceUnit, row.category, row.feature_key) ||
    row.data_limit_unit ||
    'units'
  );
}

function suggestSlug(featureKey: string, quantity: number, unit: string): string {
  const base = featureKey.replace(/_/g, '-');
  if (quantity >= 1000 && quantity % 1000 === 0) {
    return `${base}-${quantity / 1000}k-${unit.toLowerCase()}`.replace(/-units$/, '').replace(/-tokens$/, '-tokens');
  }
  return `${base}-${quantity}-${unit.toLowerCase()}`.replace(/-units$/, '');
}

function slugFromDisplayName(name: string, featureKey: string, quantity: number, unit: string): string {
  const fromName = name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/-+/g, '-')
    .replace(/^-|-$/g, '')
    .slice(0, 80);
  if (fromName.length >= 3 && /^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(fromName)) return fromName;
  return suggestSlug(featureKey, quantity, unit);
}

function suggestPackName(row: ModuleRow, quantity: number, creditUnit: string): string {
  const qtyLabel = quantity.toLocaleString();
  const label = row.label.replace(/\s*\(.*\)\s*/g, '').trim();
  return `${qtyLabel} ${label} (${creditUnit})`;
}

function inferPriceUnitFromAddon(addon: AddonRow, row: ModuleRow): string {
  const modes = getAddonModeOptions(row);
  for (const m of modes) {
    if (creditUnitForMode(row, m.value) === addon.unit) return m.value;
  }
  const u = addon.unit.toLowerCase();
  if (u === 'minutes') return modes.find((m) => m.value === 'per_minute')?.value ?? modes[0]?.value ?? row.price_unit;
  if (u === 'calls') return modes.find((m) => m.value === 'per_call')?.value ?? modes[0]?.value ?? row.price_unit;
  return modes.find((m) => m.value === row.price_unit)?.value ?? modes[0]?.value ?? row.price_unit;
}

function defaultsForModule(
  row: ModuleRow,
  priceUnit: string,
  prevQty = 100,
  prevPrice = 0,
  customerUsdPer1k = 0,
) {
  const billing = getLinePriceAndLimitForRow(row, priceUnit, row.category || '');
  const creditUnit = creditUnitForMode(row, priceUnit);
  const rawQty =
    row.data_limit_default && row.data_limit_default > 0
      ? row.data_limit_default
      : billing.data_limit && billing.data_limit > 0
        ? billing.data_limit
        : prevQty;
  const quantity = clampDataLimitForPackage(row, rawQty) ?? rawQty;
  let refPrice =
    row.individual_price_usd && row.individual_price_usd > 0
      ? row.individual_price_usd
      : row.base_price_usd > 0
        ? row.base_price_usd
        : prevPrice;
  if (
    row.feature_key === 'embed_chat_widget' &&
    creditUnit === 'tokens' &&
    customerUsdPer1k > 0 &&
    quantity > 0
  ) {
    refPrice = addonPackPriceFromOpenai(quantity, customerUsdPer1k);
  } else if (
    row.feature_key.startsWith('agent_') &&
    creditUnit === 'tokens' &&
    (row.individual_price_usd ?? 0) > 0 &&
    quantity > 0
  ) {
    refPrice = Math.round((row.individual_price_usd ?? 0) * quantity * 100) / 100;
  }
  return { creditUnit, quantity, refPrice, billing };
}

const BUILDER_GRID = '1.5rem minmax(0,1fr) minmax(148px,1fr) 88px 72px 88px';

export default function AdminAddonsTab() {
  const [addons, setAddons] = useState<AddonRow[]>([]);
  const [moduleByCategory, setModuleByCategory] = useState<ModuleByCategory>({});
  const [moduleCategories, setModuleCategories] = useState<string[]>([]);
  const [moduleTab, setModuleTab] = useState('');
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<AddonRow | null>(null);
  const [saving, setSaving] = useState(false);
  const [builderOpen, setBuilderOpen] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [nameTouched, setNameTouched] = useState(false);
  const [customerUsdPer1k, setCustomerUsdPer1k] = useState(0);
  const builderRef = useRef<HTMLElement>(null);

  const moduleByKey = useMemo(() => {
    const map = new Map<string, ModuleRow>();
    for (const rows of Object.values(moduleByCategory)) {
      for (const row of rows) map.set(row.feature_key, row);
    }
    return map;
  }, [moduleByCategory]);

  const moduleCount = useMemo(
    () => Object.values(moduleByCategory).reduce((n, rows) => n + rows.filter((r) => r.is_active !== false).length, 0),
    [moduleByCategory],
  );

  const load = useCallback(() => {
    setLoading(true);
    Promise.all([
      adminApi.getAddons(),
      adminApi.getFeatureModuleProperties(),
      adminApi.getProviderPricing(),
    ])
      .then(([addonsRes, modulesRes, pricingRes]) => {
        setAddons(Array.isArray(addonsRes.data) ? addonsRes.data : []);
        const parsed = parseProviderPricing(pricingRes.data);
        setCustomerUsdPer1k(parsed.openai.customer_usd_per_1k_tokens);
        const bycat: ModuleByCategory = {};
        const rawCats: string[] = modulesRes.data?.categories || Object.keys(modulesRes.data?.by_category || {});
        const cats = sortFeatureCategories(rawCats);
        cats.forEach((cat: string) => {
          bycat[cat] = ((modulesRes.data?.by_category || {})[cat] || []) as ModuleRow[];
        });
        setModuleByCategory(bycat);
        setModuleCategories(cats);
        setModuleTab((prev) => (prev && cats.includes(prev) ? prev : cats[0] || ''));
      })
      .catch(() => toast.error('Failed to load add-ons'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!builderOpen || loading || editing || form.feature_key) return;
    const cat = moduleTab || moduleCategories[0];
    if (!cat) return;
    const firstRow = (moduleByCategory[cat] || []).find((r) => r.is_active !== false);
    if (!firstRow) return;
    const modes = getAddonModeOptions(firstRow);
    setForm((prev) =>
      prev.feature_key
        ? prev
        : { ...emptyForm(), ...applySelection(firstRow, modes[0]?.value ?? firstRow.price_unit, emptyForm()) },
    );
  }, [builderOpen, loading, editing, form.feature_key, moduleTab, moduleCategories, moduleByCategory]);

  const activeCount = addons.filter((a) => a.is_active).length;
  const selectedModule = form.feature_key ? moduleByKey.get(form.feature_key) : undefined;
  const quantityCap = selectedModule ? getMaxDataLimitCap(selectedModule) : 10_000_000;

  const applySelection = (
    row: ModuleRow,
    priceUnit: string,
    prev: ReturnType<typeof emptyForm>,
    opts?: { resetNames?: boolean; keepQty?: number; keepPrice?: number },
  ) => {
    const modes = getAddonModeOptions(row);
    const pu = modes.some((m) => m.value === priceUnit) ? priceUnit : modes[0]?.value ?? row.price_unit;
    const { creditUnit, quantity, refPrice } = defaultsForModule(
      row,
      pu,
      opts?.keepQty ?? prev.quantity,
      opts?.keepPrice ?? prev.price,
      customerUsdPer1k,
    );
    const resetNames = opts?.resetNames !== false;
    const name = resetNames || !prev.name.trim() ? suggestPackName(row, quantity, creditUnit) : prev.name;
    return {
      feature_key: row.feature_key,
      price_unit: pu,
      unit: creditUnit,
      quantity,
      price: opts?.keepPrice != null && !resetNames ? opts.keepPrice : refPrice,
      name,
      slug: slugFromDisplayName(name, row.feature_key, quantity, creditUnit),
      description:
        resetNames || !prev.description.trim()
          ? 'One-time purchase — credits last until used (lifetime on account)'
          : prev.description,
      is_active: prev.is_active,
      sort_order: prev.sort_order,
    };
  };

  const closeBuilder = () => {
    setBuilderOpen(false);
    setEditing(null);
    setNameTouched(false);
    setForm(emptyForm());
  };

  const resetBuilderForm = () => {
    setNameTouched(false);
    const cat = moduleTab || moduleCategories[0] || '';
    const firstRow = cat ? (moduleByCategory[cat] || []).find((r) => r.is_active !== false) : undefined;
    setForm(() => {
      if (firstRow) {
        const modes = getAddonModeOptions(firstRow);
        return { ...emptyForm(), ...applySelection(firstRow, modes[0]?.value ?? firstRow.price_unit, emptyForm()) };
      }
      return emptyForm();
    });
  };

  const openCreateBuilder = () => {
    setEditing(null);
    setNameTouched(false);
    setBuilderOpen(true);
    const cat = moduleCategories[0] || '';
    if (cat) setModuleTab(cat);
    const firstRow = cat ? (moduleByCategory[cat] || []).find((r) => r.is_active !== false) : undefined;
    if (firstRow) {
      const modes = getAddonModeOptions(firstRow);
      setForm({ ...emptyForm(), ...applySelection(firstRow, modes[0]?.value ?? firstRow.price_unit, emptyForm()) });
    } else {
      setForm(emptyForm());
    }
    setTimeout(() => builderRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 50);
  };

  const startEdit = (row: AddonRow) => {
    const mod = moduleByKey.get(row.feature_key);
    const cat = categoryForFeature(moduleByCategory, row.feature_key);
    if (cat) setModuleTab(cat);
    setEditing(row);
    setNameTouched(true);
    setBuilderOpen(true);
    if (mod) {
      const pu = inferPriceUnitFromAddon(row, mod);
      setForm({
        slug: row.slug,
        feature_key: row.feature_key,
        price_unit: pu,
        name: row.name,
        description: row.description || '',
        unit: row.unit,
        quantity: row.quantity,
        price: row.price,
        is_active: row.is_active,
        sort_order: row.sort_order,
      });
    } else {
      setForm({
        slug: row.slug,
        feature_key: row.feature_key,
        price_unit: '',
        name: row.name,
        description: row.description || '',
        unit: row.unit,
        quantity: row.quantity,
        price: row.price,
        is_active: row.is_active,
        sort_order: row.sort_order,
      });
    }
    builderRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const selectProperty = (row: ModuleRow) => {
    if (editing) return;
    setForm((prev) => ({
      ...prev,
      ...applySelection(
        row,
        prev.price_unit && row.feature_key === prev.feature_key ? prev.price_unit : getAddonModeOptions(row)[0]?.value ?? row.price_unit,
        prev,
        { resetNames: !nameTouched },
      ),
    }));
    setModuleTab(row.category);
  };

  const selectMode = (row: ModuleRow, priceUnit: string) => {
    setForm((prev) => ({
      ...prev,
      ...applySelection(row, priceUnit, prev, {
        resetNames: !nameTouched,
        keepQty: prev.feature_key === row.feature_key ? prev.quantity : undefined,
        keepPrice: prev.feature_key === row.feature_key ? prev.price : undefined,
      }),
    }));
  };

  const validate = (slug: string): string | null => {
    if (!slug.trim()) return 'Could not generate pack id from name';
    if (!/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(slug.trim())) {
      return 'Name must produce a valid pack id (use letters and numbers)';
    }
    if (!form.feature_key) return 'Select a module property';
    if (!form.price_unit) return 'Select a billing mode';
    if (!form.name.trim()) return 'Pack name is required';
    if (!form.unit.trim()) return 'Credit unit missing — pick a mode';
    if (form.quantity < 1) return 'Pack size must be at least 1';
    if (form.price < 0) return 'Price cannot be negative';
    return null;
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    const slug = editing
      ? editing.slug
      : slugFromDisplayName(form.name.trim(), form.feature_key, form.quantity, form.unit.trim());
    const err = validate(slug);
    if (err) {
      toast.error(err);
      return;
    }
    setSaving(true);
    try {
      const payload = {
        slug,
        feature_key: form.feature_key,
        name: form.name.trim(),
        description: form.description.trim() || null,
        unit: form.unit.trim(),
        quantity: Math.floor(form.quantity),
        price: Number(form.price),
        is_active: form.is_active,
        sort_order: Math.floor(form.sort_order) || 0,
      };
      if (editing) {
        await adminApi.updateAddon(editing.id, {
          name: payload.name,
          description: payload.description,
          unit: payload.unit,
          quantity: payload.quantity,
          price: payload.price,
          is_active: payload.is_active,
          sort_order: payload.sort_order,
        });
        toast.success('Add-on updated');
      } else {
        await adminApi.createAddon(payload);
        toast.success('Add-on created');
      }
      closeBuilder();
      load();
    } catch (err: unknown) {
      const d = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(typeof d === 'string' ? d : 'Save failed');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (row: AddonRow) => {
    if (!confirm(`Delete add-on "${row.name}"?`)) return;
    try {
      await adminApi.deleteAddon(row.id);
      toast.success('Add-on deleted');
      if (editing?.id === row.id) closeBuilder();
      load();
    } catch {
      toast.error('Delete failed');
    }
  };

  const toggleActive = async (row: AddonRow) => {
    try {
      await adminApi.updateAddon(row.id, { is_active: !row.is_active });
      load();
    } catch {
      toast.error('Update failed');
    }
  };

  return (
    <div className="space-y-6">
      {activeCount === 0 && !loading && (
        <div className="flex items-start gap-3 rounded-xl border border-orange-200 dark:border-orange-900/50 bg-orange-50/80 dark:bg-orange-950/20 px-4 py-3">
          <AlertTriangle className="w-5 h-5 text-orange-600 shrink-0 mt-0.5" />
          <div className="text-sm">
            <p className="font-medium text-orange-900 dark:text-orange-200">No active add-ons</p>
            <p className="text-xs text-orange-800/80 dark:text-orange-300/80 mt-0.5">
              Click <strong>Create add-on pack</strong> to open the builder — same layout as Package Builder, one-time lifetime credits.
            </p>
          </div>
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-gray-500 dark:text-gray-400">
          {addons.length} add-on{addons.length === 1 ? '' : 's'} · {activeCount} active · {moduleCount} module
          {moduleCount === 1 ? '' : 's'}
        </p>
        {!builderOpen && (
          <button
            type="button"
            onClick={openCreateBuilder}
            disabled={moduleCount === 0 || loading}
            className="btn-primary flex items-center gap-2 text-sm disabled:opacity-50"
          >
            <Plus className="w-4 h-4" /> Create add-on pack
          </button>
        )}
      </div>

      {loading ? (
        <div className="flex justify-center py-12">
          <Loader2 className="w-8 h-8 animate-spin text-amber-500" />
        </div>
      ) : addons.length > 0 ? (
        <div className="overflow-x-auto rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/40">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[10px] font-semibold uppercase tracking-wide text-gray-500 border-b border-gray-200 dark:border-gray-700 bg-gray-50/80 dark:bg-gray-800/50">
                <th className="px-4 py-3">Name</th>
                <th className="px-4 py-3">Module</th>
                <th className="px-4 py-3 text-right">Pack size</th>
                <th className="px-4 py-3 text-right">Price</th>
                <th className="px-4 py-3 text-center">Active</th>
                <th className="px-4 py-3 w-24" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-gray-800">
              {addons.map((row) => (
                <tr key={row.id} className="hover:bg-gray-50/80 dark:hover:bg-gray-800/30">
                  <td className="px-4 py-3">
                    <p className="font-medium text-gray-900 dark:text-white">{row.name}</p>
                    {row.description && <p className="text-xs text-gray-500 truncate max-w-[220px]">{row.description}</p>}
                  </td>
                  <td className="px-4 py-3">
                    <p className="text-xs font-medium text-gray-800 dark:text-gray-200">{catalogLabel(row.feature_key)}</p>
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {row.quantity.toLocaleString()} <span className="text-xs text-gray-500">{row.unit}</span>
                  </td>
                  <td className="px-4 py-3 text-right tabular-nums font-medium">${row.price.toFixed(2)}</td>
                  <td className="px-4 py-3 text-center">
                    <button
                      type="button"
                      onClick={() => void toggleActive(row)}
                      className={`inline-flex px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
                        row.is_active
                          ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300'
                          : 'bg-gray-200 text-gray-600 dark:bg-gray-700 dark:text-gray-400'
                      }`}
                    >
                      {row.is_active ? 'On' : 'Off'}
                    </button>
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex justify-end gap-1">
                      <button
                        type="button"
                        onClick={() => startEdit(row)}
                        className="p-2 rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-800"
                        title="Edit in builder"
                      >
                        <Pencil className="w-4 h-4" />
                      </button>
                      <button
                        type="button"
                        onClick={() => void handleDelete(row)}
                        className="p-2 rounded-lg text-red-500 hover:bg-red-50 dark:hover:bg-red-950/30"
                        title="Delete"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : !loading ? (
        <div className="card border-dashed border-2 py-14 text-center">
          <Layers className="w-10 h-10 text-amber-500 mx-auto mb-3 opacity-80" />
          <p className="font-medium text-gray-900 dark:text-white">No add-ons yet</p>
          <p className="text-sm text-gray-500 mt-1 max-w-md mx-auto">
            Click Create to open the Add-on Builder — pick a module, mode, pack size, and price.
          </p>
          {!builderOpen && (
            <button
              type="button"
              onClick={openCreateBuilder}
              disabled={moduleCount === 0}
              className="btn-primary mt-4 text-sm inline-flex items-center gap-2 disabled:opacity-50"
            >
              <Plus className="w-4 h-4" /> Create add-on pack
            </button>
          )}
        </div>
      ) : null}

      {builderOpen && (
      <section
        ref={builderRef}
        className="rounded-2xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-900/40 shadow-sm overflow-hidden"
      >
        <form onSubmit={(e) => void handleSave(e)}>
          <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-800 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="font-semibold text-gray-900 dark:text-white flex items-center gap-2">
                <Layers className="w-5 h-5 text-amber-500" />
                {editing ? 'Edit add-on pack' : 'Add-on Builder'}
              </h3>
              <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5 max-w-3xl">
                Pick a property and <strong className="text-gray-600 dark:text-gray-300">Mode</strong> (per min, per call,
                per campaign, per token, etc.) like Package Builder. One-time lifetime credits — not monthly. When credits
                run out, the customer buys again.
              </p>
            </div>
            <div className="flex items-center gap-2 shrink-0">
              {!editing && (
                <button type="button" onClick={resetBuilderForm} className="btn-secondary text-sm">
                  Reset
                </button>
              )}
              <button
                type="button"
                onClick={closeBuilder}
                className="p-2 rounded-lg text-gray-500 hover:bg-gray-100 dark:hover:bg-gray-800 hover:text-gray-700 dark:hover:text-gray-200"
                aria-label="Close add-on builder"
                title="Close"
              >
                <X className="w-5 h-5" />
              </button>
            </div>
          </div>

          {moduleCategories.length === 0 ? (
            <div className="p-8 text-center text-sm text-gray-500">
              No module properties. Go to <strong>Clients → Modules</strong> and seed defaults.
            </div>
          ) : (
            <div className="flex flex-col md:flex-row md:min-h-[min(56vh,480px)]">
              <nav
                className="flex flex-col gap-1 p-2 md:w-52 shrink-0 border-b md:border-b-0 md:border-r border-gray-200 dark:border-gray-700 bg-gray-50/90 dark:bg-gray-800/50 overflow-y-auto"
                aria-label="Module categories"
              >
                {moduleCategories.map((cat) => {
                  const rows = (moduleByCategory[cat] || []).filter((r) => r.is_active !== false);
                  if (rows.length === 0) return null;
                  const Icon = CATEGORY_ICONS[cat] || Zap;
                  const sel = moduleTab === cat;
                  const hasPack = rows.some((r) => addons.some((a) => a.feature_key === r.feature_key));
                  return (
                    <button
                      key={cat}
                      type="button"
                      onClick={() => setModuleTab(cat)}
                      className={`w-full flex items-start gap-2 rounded-lg px-2.5 py-2.5 text-left transition-colors ${
                        sel
                          ? 'bg-amber-500/20 text-amber-900 dark:text-amber-100 ring-1 ring-amber-500/40'
                          : 'text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-800/80'
                      }`}
                    >
                      <Icon className={`w-4 h-4 shrink-0 mt-0.5 ${sel ? 'text-amber-600' : 'text-gray-400'}`} />
                      <span className="min-w-0 flex-1">
                        <span className="text-xs font-semibold block">{cat}</span>
                        <span className="text-[10px] text-gray-500">
                          {rows.length} properties{hasPack ? ' · has packs' : ''}
                        </span>
                      </span>
                    </button>
                  );
                })}
              </nav>

              <div className="flex-1 min-w-0 flex flex-col">
                {moduleTab && (() => {
                  const rows = (moduleByCategory[moduleTab] || []).filter((r) => r.is_active !== false);
                  if (rows.length === 0) {
                    return <p className="p-6 text-sm text-gray-500">No active properties in this category.</p>;
                  }
                  return (
                    <div className="divide-y divide-gray-100 dark:divide-gray-700/50 overflow-x-auto flex-1">
                      <div
                        className="grid px-4 py-1.5 bg-gray-50/40 dark:bg-gray-800/30 text-[10px] font-semibold uppercase tracking-wider text-gray-400 sticky top-0"
                        style={{ gridTemplateColumns: BUILDER_GRID }}
                      >
                        <span />
                        <span>Property</span>
                        <span className="pl-1">Mode</span>
                        <span className="text-center">Pack size</span>
                        <span className="text-center">Price ($)</span>
                      </div>

                      {rows.map((row) => {
                        const selected = form.feature_key === row.feature_key;
                        const modeOptions = getAddonModeOptions(row);
                        const radioUnit =
                          selected && form.price_unit && modeOptions.some((o) => o.value === form.price_unit)
                            ? form.price_unit
                            : modeOptions.find((o) => o.value === row.price_unit)?.value ?? modeOptions[0]?.value;
                        const billing = getLinePriceAndLimitForRow(row, radioUnit || row.price_unit, row.category || '');
                        const limitCap = getMaxDataLimitCap(row);
                        const creditUnit = selected ? form.unit : creditUnitForMode(row, radioUnit || row.price_unit);

                        return (
                          <div
                            key={row.feature_key}
                            className={`grid items-center gap-2 px-4 py-3 transition-colors ${
                              selected
                                ? 'bg-amber-50/70 dark:bg-amber-950/20 ring-1 ring-inset ring-amber-500/25'
                                : 'hover:bg-gray-50/40 dark:hover:bg-gray-800/20'
                            }`}
                            style={{ gridTemplateColumns: BUILDER_GRID }}
                          >
                            <input
                              type="radio"
                              name="addon-property"
                              checked={selected}
                              onChange={() => selectProperty(row)}
                              disabled={!!editing}
                              className="w-4 h-4 accent-amber-500 cursor-pointer disabled:opacity-40"
                            />
                            <div className="min-w-0">
                              <div className="text-sm font-medium text-gray-900 dark:text-gray-100 truncate">{row.label}</div>
                              {row.description && (
                                <div className="text-[10px] text-gray-400 truncate mt-0.5">{row.description}</div>
                              )}
                            </div>
                            <div className="flex flex-col gap-1 min-w-0" onClick={(e) => e.stopPropagation()}>
                              {modeOptions.map((opt) => (
                                <label
                                  key={opt.value}
                                  className={`flex items-center gap-1.5 cursor-pointer rounded px-1 py-0.5 text-[10px] leading-tight ${
                                    selected && form.price_unit === opt.value
                                      ? 'text-gray-900 dark:text-gray-100 font-medium'
                                      : 'text-gray-500 hover:bg-gray-100/80 dark:hover:bg-gray-800/40'
                                  }`}
                                >
                                  <input
                                    type="radio"
                                    name={`addon-mode-${row.feature_key}`}
                                    className="w-3 h-3 accent-amber-500 shrink-0"
                                    checked={selected ? form.price_unit === opt.value : radioUnit === opt.value}
                                    disabled={!selected && !!editing}
                                    onChange={() => {
                                      selectProperty(row);
                                      selectMode(row, opt.value);
                                    }}
                                  />
                                  <span className="select-none">{opt.label}</span>
                                </label>
                              ))}
                            </div>
                            <div className="text-center">
                              {selected ? (
                                <div className="flex flex-col items-center gap-0.5">
                                  <input
                                    type="number"
                                    min={1}
                                    max={limitCap}
                                    value={form.quantity}
                                    onChange={(e) => {
                                      const quantity = e.target.value === '' ? 0 : +e.target.value;
                                      setForm((prev) => {
                                        const next = { ...prev, quantity };
                                        if (!nameTouched && !editing && selectedModule) {
                                          next.name = suggestPackName(selectedModule, quantity, prev.unit);
                                        }
                                        if (!editing) {
                                          next.slug = slugFromDisplayName(
                                            nameTouched ? prev.name : next.name,
                                            prev.feature_key,
                                            quantity,
                                            prev.unit,
                                          );
                                        }
                                        return next;
                                      });
                                    }}
                                    className="w-[4.25rem] text-xs text-center px-1 py-1 rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 focus:ring-1 focus:ring-amber-500 outline-none"
                                  />
                                  <span className="text-[9px] text-gray-400">{creditUnit}</span>
                                </div>
                              ) : (
                                <span className="text-xs text-gray-400">
                                  {row.data_limit_default
                                    ? `${row.data_limit_default} ${row.data_limit_unit || creditUnit}`
                                    : '—'}
                                </span>
                              )}
                            </div>
                            <div className="text-center">
                              {selected ? (
                                <input
                                  type="number"
                                  min={0}
                                  step={0.01}
                                  value={form.price}
                                  onChange={(e) => setForm({ ...form, price: +e.target.value })}
                                  className="w-[4.5rem] text-xs text-center px-1 py-1 rounded-lg border border-gray-200 dark:border-gray-600 bg-white dark:bg-gray-800 focus:ring-1 focus:ring-amber-500 outline-none"
                                  title="One-time pack price"
                                />
                              ) : (
                                <span
                                  className="text-xs text-gray-500 tabular-nums"
                                  title={
                                    billing.line_price
                                      ? `${formatUnitPriceUsd(Number(billing.line_price))} module ref`
                                      : undefined
                                  }
                                >
                                  ${(row.individual_price_usd ?? row.base_price_usd ?? 0).toFixed(2)}
                                </span>
                              )}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  );
                })()}
              </div>
            </div>
          )}

          {form.feature_key && (
            <div className="px-5 py-4 border-t border-gray-100 dark:border-gray-800 bg-gray-50/50 dark:bg-gray-800/30 space-y-4">
              <h4 className="text-[10px] font-semibold uppercase tracking-wider text-gray-400">Pack details</h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Pack name *</label>
                  <input
                    type="text"
                    className="input-field"
                    value={form.name}
                    onChange={(e) => {
                      const name = e.target.value;
                      setNameTouched(true);
                      setForm((prev) => ({
                        ...prev,
                        name,
                        ...(!editing
                          ? { slug: slugFromDisplayName(name.trim(), prev.feature_key, prev.quantity, prev.unit) }
                          : {}),
                      }));
                    }}
                    required
                  />
                  <p className="text-[10px] text-gray-400 mt-1">Shown to customers in Buy add-ons</p>
                </div>
                <div>
                  <label className="block text-xs font-medium text-gray-600 dark:text-gray-400 mb-1">Description</label>
                  <input
                    type="text"
                    className="input-field text-sm"
                    value={form.description}
                    onChange={(e) => setForm({ ...form, description: e.target.value })}
                  />
                </div>
              </div>
              <div className="flex flex-wrap items-center gap-4">
                <label className="flex items-center gap-2 text-sm text-gray-700 dark:text-gray-300 cursor-pointer">
                  <input
                    type="checkbox"
                    className="rounded accent-amber-500"
                    checked={form.is_active}
                    onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
                  />
                  Active (visible in Buy add-ons)
                </label>
                <div className="flex items-center gap-2">
                  <label className="text-xs text-gray-500">Sort</label>
                  <input
                    type="number"
                    className="input-field w-20 py-1.5 text-sm"
                    value={form.sort_order}
                    onChange={(e) => setForm({ ...form, sort_order: +e.target.value })}
                  />
                </div>
                {selectedModule && form.price_unit && (
                  <p className="text-xs text-gray-500 ml-auto">
                    Mode:{' '}
                    <strong className="text-gray-700 dark:text-gray-300">
                      {labelForBillingUnitContext(form.price_unit, selectedModule.category, selectedModule.feature_key)}
                    </strong>
                    {' · '}
                    Credits: <strong className="text-gray-700 dark:text-gray-300">{form.unit}</strong> (lifetime until used)
                  </p>
                )}
              </div>
            </div>
          )}

          <div className="px-5 py-4 border-t border-gray-100 dark:border-gray-800 flex justify-end gap-2">
            <button
              type="submit"
              className="btn-primary flex items-center gap-2"
              disabled={saving || !form.feature_key || moduleCategories.length === 0}
            >
              {saving ? <Loader2 className="w-4 h-4 animate-spin" /> : <Plus className="w-4 h-4" />}
              {editing ? 'Save changes' : 'Create add-on pack'}
            </button>
          </div>
        </form>
      </section>
      )}
    </div>
  );
}
