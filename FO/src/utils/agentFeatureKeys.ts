/** Preset id (tenant.agent_voice_preset) → package feature module key */
export const PRESET_TO_AGENT_FEATURE: Record<string, string> = {
  marketing_pro: 'agent_marketing_pro',
  cold_caller: 'agent_cold_caller',
  warm_outreach: 'agent_warm_outreach',
  consultant: 'agent_consultant',
  sales_ace: 'agent_sales_ace',
  executive: 'agent_executive',
  customer_support: 'agent_customer_support',
  ecommerce_order_taker: 'agent_ecommerce_order_taker',
};

export const AGENT_FEATURE_KEYS = Object.values(PRESET_TO_AGENT_FEATURE);

export const LEGACY_ALL_AGENTS_FEATURE = 'custom_voice_preset';

export function moduleKeyForPreset(presetId: string): string | undefined {
  return PRESET_TO_AGENT_FEATURE[presetId];
}

export function hasAgentEntitlement(featureSet: Set<string>, presetId: string): boolean {
  const mk = moduleKeyForPreset(presetId);
  if (!mk) return false;
  if (featureSet.has(mk)) return true;
  if (featureSet.has(LEGACY_ALL_AGENTS_FEATURE)) return true;
  return false;
}
