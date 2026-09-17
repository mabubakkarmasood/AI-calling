/** Display labels for price_unit / billing keys (Modules grid + Package builder). */

export const BILLING_UNIT_LABELS: Record<string, string> = {
  per_call: 'Per call',
  per_minute: 'Per min',
  per_month: 'Per month',
  /** Fixed fee for the feature (same price regardless of usage volume). */
  flat: 'Flat fee',
  per_unit: 'Per unit',
  individual: 'Individual',
};

/**
 * When `per_unit` is used, the business meaning depends on the feature (campaign vs email vs lead…).
 * Keys are `feature_key` from the catalog / module properties.
 */
const PER_UNIT_LABEL_BY_FEATURE: Record<string, string> = {
  // Campaigns
  campaigns: 'Per campaign',
  follow_up_calls: 'Per call',
  custom_agent_prompt: 'Per campaign',
  campaign_scheduling: 'Per campaign',
  // Email
  bulk_email: 'Per email',
  // Leads & Lists
  lead_management: 'Per lead',
  lists: 'Per lead',
  csv_import: 'Per import',
  lead_followup_page: 'Per lead',
  // Knowledge Base
  knowledge_base_calling: 'Per document',
  knowledge_base_chat: 'Per document',
  // Chat
  chat_projects: 'Per project',
  product_projects: 'Per catalog',
  embed_chat_widget: 'Per token',
  products_catalog: 'Per product',
  ecommerce_orders: 'Per order',
  // AI Agents
  agent_marketing_pro: 'Per token',
  agent_cold_caller: 'Per token',
  agent_warm_outreach: 'Per token',
  agent_consultant: 'Per token',
  agent_sales_ace: 'Per token',
  agent_executive: 'Per token',
  agent_customer_support: 'Per token',
  agent_ecommerce_order_taker: 'Per token',
};

function perUnitLabelForCategory(category?: string): string {
  switch (category) {
    case 'Campaigns':
      return 'Per campaign';
    case 'Leads & Lists':
      return 'Per lead';
    case 'Knowledge Base':
      return 'Per document';
    case 'Email':
      return 'Per email';
    case 'Chat':
      return 'Per unit';
    case 'AI Agents':
      return 'Per token';
    default:
      return 'Per unit';
  }
}

/**
 * Human-readable billing mode label.
 * Use `labelForBillingUnitContext` when category and/or feature are known so "per unit" is not generic.
 */
export function labelForBillingUnit(value: string): string {
  return BILLING_UNIT_LABELS[value] ?? value.replace(/_/g, ' ');
}

/**
 * Same as {@link labelForBillingUnit}, but resolves `per_unit` to campaign / email / lead / etc.
 * from the feature or category. Use everywhere we show a mode for a specific property.
 */
export function labelForBillingUnitContext(unit: string, category?: string, featureKey?: string): string {
  if (unit === 'per_unit') {
    if (featureKey && PER_UNIT_LABEL_BY_FEATURE[featureKey]) {
      return PER_UNIT_LABEL_BY_FEATURE[featureKey];
    }
    return perUnitLabelForCategory(category);
  }
  return labelForBillingUnit(unit);
}
