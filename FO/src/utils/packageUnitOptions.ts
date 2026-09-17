import { labelForBillingUnitContext } from './featureModuleUnits';
import { getEnabledPackageOptions, type ModuleRowBilling } from './billingOptions';

export type PackageUnitOptionRow = ModuleRowBilling & {
  label: string;
  description?: string | null;
};

/** Billing units per row — shared by Package Builder and Add-on pack creator. */
export function getPackageUnitOptionsForRow(row: PackageUnitOptionRow): { value: string; label: string }[] {
  const fromProperty = getEnabledPackageOptions(row, row.category || '');
  if (fromProperty.length > 0) {
    return fromProperty.map((o) => ({ value: o.value, label: o.label }));
  }

  const meta = row.extra_metadata as { allowed_price_units?: string[] } | null | undefined;
  const allowed = meta?.allowed_price_units;
  if (Array.isArray(allowed) && allowed.length > 0) {
    return allowed.map((value) => ({
      value,
      label: labelForBillingUnitContext(value, row.category, row.feature_key),
    }));
  }

  const k = row.feature_key;
  const c = row.category || '';

  if (k === 'bulk_email') {
    return [
      { value: 'per_month', label: 'Per month' },
      { value: 'per_unit', label: 'Per email' },
    ];
  }
  if (k === 'chat_projects') {
    return [{ value: 'per_unit', label: 'Per project (price × limit)' }];
  }
  if (k === 'product_projects') {
    return [{ value: 'per_unit', label: 'Per catalog (price × limit)' }];
  }
  if (k === 'dedicated_phone_number') {
    return [{ value: 'per_month', label: 'Per month' }];
  }
  if (k === 'lead_followup_page' || k === 'lists' || k === 'csv_import') {
    return [
      { value: 'per_month', label: 'Per month' },
      { value: 'per_unit', label: 'Per lead / import' },
    ];
  }
  if (k === 'embed_chat_widget') {
    return [{ value: 'per_month', label: 'Per month (token pool)' }];
  }
  if (k === 'knowledge_base_chat') {
    return [
      { value: 'per_unit', label: 'Per document' },
      { value: 'per_month', label: 'Per month' },
    ];
  }
  if (k === 'knowledge_base_calling' || k === 'knowledge_base_ecommerce') {
    return [
      { value: 'per_month', label: 'Per month' },
      { value: 'per_unit', label: 'Per document' },
    ];
  }
  if (k === 'products_catalog') {
    return [
      { value: 'per_unit', label: 'Per product' },
      { value: 'per_month', label: 'Per month' },
    ];
  }
  switch (c) {
    case 'Calling':
      return [
        { value: 'per_month', label: 'Per month' },
        { value: 'per_call', label: 'Per call' },
        { value: 'per_minute', label: 'Per min' },
      ];
    case 'Campaigns':
      return [
        { value: 'per_month', label: 'Per month' },
        { value: 'per_unit', label: 'Per campaign' },
      ];
    case 'Leads & Lists':
      return [
        { value: 'per_month', label: 'Per month' },
        { value: 'per_unit', label: 'Per lead' },
      ];
    case 'Knowledge Base':
      return [
        { value: 'per_month', label: 'Per month' },
        { value: 'per_unit', label: 'Per document' },
      ];
    case 'Google Integrations':
    case 'CRM Integrations':
      return [{ value: 'per_month', label: 'Per month' }];
    case 'Email':
      return [
        { value: 'per_month', label: 'Per month' },
        { value: 'per_unit', label: 'Per email' },
      ];
    case 'Chat':
      return [
        { value: 'per_unit', label: 'Per unit' },
        { value: 'per_month', label: 'Per month' },
      ];
    case 'Phone':
      return [{ value: 'per_month', label: 'Per month' }];
    case 'Advanced':
      return [{ value: 'per_month', label: 'Per month' }];
    default:
      return [
        { value: 'per_month', label: 'Per month' },
        { value: 'per_unit', label: 'Per unit' },
      ];
  }
}
