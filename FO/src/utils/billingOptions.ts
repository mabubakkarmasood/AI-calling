import { labelForBillingUnit, labelForBillingUnitContext } from './featureModuleUnits';
import { getLimitUnits, getPriceUnits, getTemplateBillingUnits } from './moduleCategoryConfig';
import { filterBillingOptionsNoFlat, unitPriceFromGridPrice } from './billingGridHelpers';
import { roundUsd } from './providerPricing';

export type BillingOptionRow = {
  id: string;
  unit: string;
  label: string;
  /** Grid "Price" — amount for `price_for` units (not always per single unit). */
  price_usd: number;
  /** Grid "Price for" — how many units the Price column applies to (default 1). */
  price_for: number;
  data_limit: number | null;
  data_limit_unit: string | null;
  enabled: boolean;
};

export type ModuleRowBilling = {
  feature_key: string;
  category: string;
  price_unit: string;
  base_price_usd: number;
  individual_price_usd?: number;
  data_limit_default?: number | null;
  data_limit_unit?: string | null;
  extra_metadata?: Record<string, unknown> | null;
};

function optionId(featureKey: string, unit: string): string {
  return `${featureKey}:${unit}`;
}

/** When the UI does not pick a limit unit, derive one from billing unit + category (for APIs that need a unit). */
export function inferDataLimitUnit(unit: string, category: string, featureKey?: string): string | null {
  const limits = getLimitUnits(category, featureKey);
  if (!limits.length) return null;
  if (unit === 'per_call' && limits.includes('calls')) return 'calls';
  if (unit === 'per_minute' && limits.includes('minutes')) return 'minutes';
  if (unit === 'per_month') {
    if (limits.includes('minutes')) return 'minutes';
    if (limits.includes('calls')) return 'calls';
  }
  if (unit === 'per_unit') {
    if (
      featureKey &&
      (featureKey === 'knowledge_base_calling' || featureKey === 'knowledge_base_chat')
    ) {
      return 'documents';
    }
    if (featureKey && featureKey.startsWith('agent_')) {
      return 'tokens';
    }
    return limits[0] ?? null;
  }
  if (unit === 'flat') return limits[0] ?? null;
  return limits[0] ?? null;
}

function resolvedLimitUnitForOption(
  unit: string,
  category: string,
  data_limit: number | null,
  storedUnit: string | null | undefined,
  featureKey?: string,
): string | null {
  if (data_limit == null) return null;
  if (storedUnit) return storedUnit;
  return inferDataLimitUnit(unit, category, featureKey);
}

function parseStoredOptions(
  meta: Record<string, unknown> | null | undefined,
  category: string,
  featureKey: string,
): BillingOptionRow[] | null {
  const raw = meta?.billing_options;
  if (!Array.isArray(raw) || raw.length === 0) return null;
  const out: BillingOptionRow[] = [];
  for (const r of raw) {
    if (!r || typeof r !== 'object') continue;
    const o = r as Record<string, unknown>;
    const unit = typeof o.unit === 'string' ? o.unit : '';
    if (!unit) continue;
    out.push({
      id: typeof o.id === 'string' ? o.id : `legacy:${unit}`,
      unit,
      label:
        typeof o.label === 'string'
          ? o.label
          : labelForBillingUnitContext(unit, category, featureKey),
      price_usd: typeof o.price_usd === 'number' ? o.price_usd : Number(o.price_usd) || 0,
      price_for:
        o.price_for === null || o.price_for === undefined || o.price_for === ''
          ? 1
          : Math.max(1, Math.floor(Number(o.price_for) || 1)),
      data_limit:
        o.data_limit === null || o.data_limit === undefined || o.data_limit === ''
          ? null
          : Number(o.data_limit),
      data_limit_unit:
        typeof o.data_limit_unit === 'string'
          ? o.data_limit_unit
          : o.data_limit_unit
            ? String(o.data_limit_unit)
            : null,
      enabled: true,
    });
  }
  return out.length ? out : null;
}

function getAllowedUnitsLegacy(row: ModuleRowBilling, category: string): string[] {
  const template = getTemplateBillingUnits(category, row.feature_key);
  const em = row.extra_metadata as { allowed_price_units?: string[] } | undefined;
  if (Array.isArray(em?.allowed_price_units) && em.allowed_price_units.length > 0) {
    return [...new Set(em.allowed_price_units.filter((u) => template.includes(u)))];
  }
  return template;
}

function getDefaultUnit(row: ModuleRowBilling, category: string): string {
  const em = row.extra_metadata as { default_billing_unit?: string } | undefined;
  if (typeof em?.default_billing_unit === 'string' && em.default_billing_unit) {
    return em.default_billing_unit;
  }
  const allowed = getAllowedUnitsLegacy(row, category);
  return allowed.includes(row.price_unit) ? row.price_unit : allowed[0] ?? row.price_unit;
}

/** Build editable rows: from saved billing_options or legacy single-price fields. */
export function buildBillingOptionsFromRow(row: ModuleRowBilling, category: string): BillingOptionRow[] {
  const stored = parseStoredOptions(row.extra_metadata ?? undefined, category, row.feature_key);
  if (stored) {
    const template = getTemplateBillingUnits(category, row.feature_key);
    const byUnit = new Map(filterBillingOptionsNoFlat(stored).map((s) => [s.unit, s]));
    return template.map((unit) => {
      const existing = byUnit.get(unit);
      if (existing) {
        const dl = existing.data_limit;
        const limU = resolvedLimitUnitForOption(unit, category, dl, existing.data_limit_unit, row.feature_key);
        return {
          ...existing,
          id: optionId(row.feature_key, unit),
          label: labelForBillingUnitContext(unit, category, row.feature_key),
          enabled: true,
          price_for: existing.price_for > 0 ? existing.price_for : 1,
          data_limit_unit: limU,
        };
      }
      return {
        id: optionId(row.feature_key, unit),
        unit,
        label: labelForBillingUnitContext(unit, category, row.feature_key),
        price_usd: 0,
        price_for: 1,
        data_limit: null,
        data_limit_unit: null,
        enabled: true,
      };
    });
  }

  const template = getTemplateBillingUnits(category, row.feature_key);

  return template.map((unit) => {
    const isDefaultRow = unit === row.price_unit;
    const price =
      unit === 'individual'
        ? row.individual_price_usd ?? 0
        : isDefaultRow
          ? row.base_price_usd
          : 0;
    const dl = isDefaultRow ? row.data_limit_default ?? null : null;
    const limU = resolvedLimitUnitForOption(
      unit,
      category,
      dl,
      isDefaultRow ? row.data_limit_unit : null,
      row.feature_key,
    );
    return {
      id: optionId(row.feature_key, unit),
      unit,
      label: labelForBillingUnitContext(unit, category, row.feature_key),
      price_usd: price,
      price_for: 1,
      data_limit: dl,
      data_limit_unit: limU,
      enabled: true,
    };
  });
}

export function getDefaultBillingUnit(row: ModuleRowBilling, category: string): string {
  const opts = buildBillingOptionsFromRow(row, category);
  const em = row.extra_metadata as { default_billing_unit?: string } | undefined;
  if (typeof em?.default_billing_unit === 'string' && opts.some((o) => o.unit === em.default_billing_unit)) {
    return em.default_billing_unit;
  }
  const du = getDefaultUnit(row, category);
  if (opts.some((o) => o.unit === du)) return du;
  return opts[0]?.unit ?? row.price_unit;
}

export function findBillingOption(
  row: ModuleRowBilling,
  unit: string,
  category: string,
): BillingOptionRow | undefined {
  const opts = buildBillingOptionsFromRow(row, category);
  return opts.find((o) => o.unit === unit);
}

/** Package builder: enabled options with display labels (from property-level spreadsheet). */
export function getEnabledPackageOptions(
  row: ModuleRowBilling,
  category: string,
): {
  value: string;
  label: string;
  price_usd: number;
  price_for: number;
  data_limit: number | null;
  data_limit_unit: string | null;
}[] {
  const opts = buildBillingOptionsFromRow(row, category);
  return opts.map((o) => ({
    value: o.unit,
    label: labelForBillingUnitContext(o.unit, category, row.feature_key),
    price_usd: o.price_usd,
    price_for: o.price_for > 0 ? o.price_for : 1,
    data_limit: o.data_limit,
    data_limit_unit: resolvedLimitUnitForOption(o.unit, category, o.data_limit, o.data_limit_unit, row.feature_key),
  }));
}

/** Line price + limit when a billing unit is selected in Package builder. */
export function getLinePriceAndLimitForRow(
  row: ModuleRowBilling,
  unit: string,
  category: string,
): {
  line_price: number;
  data_limit: number | null;
  data_limit_unit: string | null;
} {
  const opt = findBillingOption(row, unit, category);
  if (opt) {
    return {
      line_price: unitPriceFromGridPrice(opt.price_usd, opt.price_for),
      data_limit: opt.data_limit,
      data_limit_unit: resolvedLimitUnitForOption(unit, category, opt.data_limit, opt.data_limit_unit, row.feature_key),
    };
  }
  return {
    line_price: roundUsd(unit === 'individual' ? row.individual_price_usd ?? 0 : row.base_price_usd, 4),
    data_limit: row.data_limit_default ?? null,
    data_limit_unit: row.data_limit_unit ?? null,
  };
}

/** Persist modal → row fields + extra_metadata (also keeps legacy columns in sync). */
export function applyBillingDraftToRow(
  row: ModuleRowBilling,
  category: string,
  draft: { options: BillingOptionRow[]; defaultUnit: string },
): ModuleRowBilling {
  const defaultOpt = draft.options.find((o) => o.unit === draft.defaultUnit) ?? draft.options[0];
  const individualOpt = draft.options.find((o) => o.unit === 'individual');
  const enabledUnits = draft.options.map((o) => o.unit);

  const billing_options = filterBillingOptionsNoFlat(draft.options).map((o) => ({
    id: o.id || optionId(row.feature_key, o.unit),
    unit: o.unit,
    label: labelForBillingUnitContext(o.unit, category, row.feature_key),
    price_usd: o.price_usd,
    price_for: o.price_for > 0 ? o.price_for : 1,
    data_limit: o.data_limit,
    data_limit_unit: resolvedLimitUnitForOption(o.unit, category, o.data_limit, o.data_limit_unit, row.feature_key),
    enabled: true,
  }));

  const extra = {
    ...(typeof row.extra_metadata === 'object' && row.extra_metadata ? row.extra_metadata : {}),
    billing_options,
    default_billing_unit: defaultOpt?.unit ?? draft.defaultUnit,
    allowed_price_units: enabledUnits.length ? enabledUnits : getPriceUnits(category, row.feature_key),
  };

  const price_unit = defaultOpt?.unit ?? row.price_unit;
  const individual_price_usd = individualOpt?.price_usd ?? row.individual_price_usd ?? 0;
  const base_price_usd =
    defaultOpt && defaultOpt.unit !== 'individual'
      ? defaultOpt.price_usd
      : draft.options.find((o) => o.unit !== 'individual')?.price_usd ?? row.base_price_usd;

  const data_limit_default = defaultOpt?.data_limit ?? null;
  const data_limit_unit = defaultOpt
    ? resolvedLimitUnitForOption(
        defaultOpt.unit,
        category,
        defaultOpt.data_limit,
        defaultOpt.data_limit_unit,
        row.feature_key,
      )
    : null;

  return {
    ...row,
    price_unit,
    base_price_usd,
    individual_price_usd,
    data_limit_default,
    data_limit_unit,
    extra_metadata: extra,
  };
}

export function billingOptionsSummary(row: ModuleRowBilling, category: string): string {
  const opts = getEnabledPackageOptions(row, category);
  if (opts.length === 0) return 'No billing modes';
  const def = (row.extra_metadata as { default_billing_unit?: string } | undefined)?.default_billing_unit;
  const defLabel = opts.find((o) => o.value === def)?.label ?? opts[0]?.label;
  return `${opts.length} mode${opts.length === 1 ? '' : 's'} · default: ${defLabel ?? '—'}`;
}

/** Persist allowed_price_units from spreadsheet / legacy. */
export function getAllowedPriceUnitsForPersist(row: ModuleRowBilling, category: string): string[] {
  return buildBillingOptionsFromRow(row, category).map((o) => o.unit);
}
