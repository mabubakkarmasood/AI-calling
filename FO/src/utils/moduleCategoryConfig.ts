/** Shared category → billing / limit units for Modules + Package builder. */

import { AGENT_FEATURE_KEYS } from './agentFeatureKeys';
import { filterBillingOptionsNoFlat } from './billingGridHelpers';

export function isAgentFeatureKey(featureKey: string): boolean {
  return featureKey.startsWith('agent_') || AGENT_FEATURE_KEYS.includes(featureKey);
}

const NO_FLAT = (units: string[]) => units.filter((u) => u !== 'flat');

export const CATEGORY_CONFIG: Record<string, { priceUnits: string[]; limitUnits: string[] }> = {
  Calling: {
    priceUnits: ['per_call', 'per_minute', 'per_month'],
    limitUnits: ['calls', 'minutes'],
  },
  Campaigns: {
    priceUnits: ['per_month', 'per_unit'],
    limitUnits: ['campaigns', 'runs'],
  },
  'Leads & Lists': {
    priceUnits: ['per_unit', 'per_month'],
    limitUnits: ['leads', 'imports', 'lists'],
  },
  'Knowledge Base': {
    priceUnits: ['per_month', 'per_unit'],
    limitUnits: ['documents', 'tokens', 'MB'],
  },
  'Google Integrations': {
    priceUnits: ['per_month'],
    limitUnits: [],
  },
  'CRM Integrations': {
    priceUnits: ['per_month'],
    limitUnits: [],
  },
  Email: {
    priceUnits: ['per_unit', 'per_month'],
    limitUnits: ['emails'],
  },
  Chat: {
    priceUnits: ['per_unit', 'per_month'],
    limitUnits: ['projects', 'catalogs', 'products', 'tokens', 'documents'],
  },
  Phone: {
    priceUnits: ['per_month'],
    limitUnits: ['numbers'],
  },
  Advanced: {
    priceUnits: ['per_month'],
    limitUnits: [],
  },
  'AI Agents': {
    priceUnits: ['per_unit'],
    limitUnits: ['tokens'],
  },
};

const ALL_PRICE_UNITS = NO_FLAT(['per_call', 'per_minute', 'per_month', 'per_unit']);

export function getPriceUnits(category: string, featureKey?: string): string[] {
  if (featureKey && isAgentFeatureKey(featureKey)) {
    return ['per_unit'];
  }
  if (featureKey === 'chat_projects' || featureKey === 'product_projects') {
    return ['per_unit'];
  }
  if (featureKey === 'embed_chat_widget') {
    return ['per_month'];
  }
  if (featureKey === 'knowledge_base_chat') {
    return ['per_unit', 'per_month'];
  }
  if (featureKey === 'products_catalog') {
    return ['per_unit', 'per_month'];
  }
  return NO_FLAT(CATEGORY_CONFIG[category]?.priceUnits ?? ALL_PRICE_UNITS);
}

export function getLimitUnits(category: string, featureKey?: string): string[] {
  if (featureKey && isAgentFeatureKey(featureKey)) {
    return ['tokens'];
  }
  if (featureKey === 'chat_projects') return ['projects'];
  if (featureKey === 'product_projects') return ['catalogs'];
  if (featureKey === 'embed_chat_widget') return ['tokens'];
  if (featureKey === 'knowledge_base_chat') return ['documents'];
  if (featureKey === 'products_catalog') return ['products'];
  return CATEGORY_CONFIG[category]?.limitUnits ?? [];
}

export function getTemplateBillingUnits(category: string, featureKey?: string): string[] {
  return filterBillingOptionsNoFlat(getPriceUnits(category, featureKey).map((unit) => ({ unit }))).map(
    (o) => o.unit,
  );
}
