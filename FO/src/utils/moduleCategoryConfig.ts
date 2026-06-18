/** Shared category → billing / limit units for Modules + Package builder. */

import { AGENT_FEATURE_KEYS } from './agentFeatureKeys';

export function isAgentFeatureKey(featureKey: string): boolean {
  return featureKey.startsWith('agent_') || AGENT_FEATURE_KEYS.includes(featureKey);
}

export const CATEGORY_CONFIG: Record<string, { priceUnits: string[]; limitUnits: string[] }> = {
  Calling: {
    /** Voice usage: per call / minute / month + individual; no separate "flat" row (use per month or flat fee elsewhere). */
    priceUnits: ['per_call', 'per_minute', 'per_month'],
    limitUnits: ['calls', 'minutes'],
  },
  Campaigns: {
    priceUnits: ['flat', 'per_month', 'per_unit'],
    limitUnits: ['campaigns', 'runs'],
  },
  'Leads & Lists': {
    priceUnits: ['per_unit', 'flat', 'per_month'],
    limitUnits: ['leads', 'imports', 'lists'],
  },
  'Knowledge Base': {
    priceUnits: ['per_month', 'flat', 'per_unit'],
    limitUnits: ['documents', 'tokens', 'MB'],
  },
  'Google Integrations': {
    priceUnits: ['flat', 'per_month'],
    limitUnits: [],
  },
  'CRM Integrations': {
    priceUnits: ['flat', 'per_month'],
    limitUnits: [],
  },
  Messaging: {
    priceUnits: ['per_unit', 'per_month', 'flat'],
    limitUnits: ['messages', 'emails'],
  },
  'E-commerce': {
    priceUnits: ['flat', 'per_month', 'per_unit'],
    limitUnits: ['orders', 'products'],
  },
  'Customer Support': {
    priceUnits: ['flat', 'per_month'],
    limitUnits: [],
  },
  Phone: {
    priceUnits: ['flat', 'per_month'],
    limitUnits: ['numbers'],
  },
  Advanced: {
    priceUnits: ['flat', 'per_month'],
    limitUnits: [],
  },
  'AI Agents': {
    /** Token metering only — no flat / per-call / per-minute / per-month modes. */
    priceUnits: ['per_unit'],
    limitUnits: ['tokens'],
  },
};

const ALL_PRICE_UNITS = ['flat', 'per_call', 'per_minute', 'per_month', 'per_unit'];

export function getPriceUnits(category: string, featureKey?: string): string[] {
  if (featureKey && isAgentFeatureKey(featureKey)) {
    return ['per_unit'];
  }
  return CATEGORY_CONFIG[category]?.priceUnits ?? ALL_PRICE_UNITS;
}

export function getLimitUnits(category: string, featureKey?: string): string[] {
  if (featureKey && isAgentFeatureKey(featureKey)) {
    return ['tokens'];
  }
  return CATEGORY_CONFIG[category]?.limitUnits ?? [];
}

/** Category billing units (no individual/standalone). */
export function getTemplateBillingUnits(category: string, featureKey?: string): string[] {
  return getPriceUnits(category, featureKey);
}
