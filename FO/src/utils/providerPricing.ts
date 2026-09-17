/** Global provider cost config — synced with backend provider_pricing.py */

export const PROVIDER_PRICING_KEY = 'provider_pricing';

export type TwilioPricingConfig = {
  outbound_usd_per_minute: number;
  inbound_usd_per_minute: number;
  phone_number_usd_per_month: number;
  customer_outbound_usd_per_minute: number;
  customer_inbound_usd_per_minute: number;
  min_billable_sec: number;
  billing_block_sec: number;
  charge_customer_on_no_answer: boolean;
  charge_customer_on_busy_failed: boolean;
};

export type OpenAIPricingConfig = {
  cost_per_1k_tokens: number;
  customer_usd_per_1k_tokens: number;
  estimated_usd_per_minute_connected: number;
  customer_usd_per_minute_connected: number;
  realtime_audio_input_usd_per_1m_tokens: number;
  realtime_audio_output_usd_per_1m_tokens: number;
  cache_token_cost: number;
};

export type SendGridPricingConfig = {
  usd_per_email: number;
  customer_usd_per_email: number;
  monthly_plan_usd: number;
};

export type ProviderPricingConfig = {
  twilio: TwilioPricingConfig;
  openai: OpenAIPricingConfig;
  sendgrid: SendGridPricingConfig;
};

export const DEFAULT_TWILIO_PRICING: TwilioPricingConfig = {
  outbound_usd_per_minute: 0.014,
  inbound_usd_per_minute: 0.0085,
  phone_number_usd_per_month: 1.15,
  customer_outbound_usd_per_minute: 0.05,
  customer_inbound_usd_per_minute: 0.04,
  min_billable_sec: 60,
  billing_block_sec: 60,
  charge_customer_on_no_answer: true,
  charge_customer_on_busy_failed: false,
};

export const DEFAULT_OPENAI_PRICING: OpenAIPricingConfig = {
  cost_per_1k_tokens: 0.015,
  customer_usd_per_1k_tokens: 0.03,
  estimated_usd_per_minute_connected: 0.06,
  customer_usd_per_minute_connected: 0.12,
  realtime_audio_input_usd_per_1m_tokens: 100,
  realtime_audio_output_usd_per_1m_tokens: 200,
  cache_token_cost: 5,
};

const OPENAI_AUDIO_INPUT_TOKENS_PER_MIN = 500;
const OPENAI_AUDIO_OUTPUT_TOKENS_PER_MIN = 500;

export const DEFAULT_SENDGRID_PRICING: SendGridPricingConfig = {
  usd_per_email: 0.001,
  customer_usd_per_email: 0.002,
  monthly_plan_usd: 0,
};

function parseUsd(raw: unknown, fallback: number): number {
  const n = Number(raw);
  return Number.isFinite(n) && n >= 0 ? n : fallback;
}

function parseIntClamped(raw: unknown, fallback: number, lo: number, hi: number): number {
  const n = Number(raw);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(lo, Math.min(hi, Math.floor(n)));
}

function parseBool(raw: unknown, fallback: boolean): boolean {
  if (typeof raw === 'boolean') return raw;
  if (typeof raw === 'string') return ['1', 'true', 'yes', 'on'].includes(raw.trim().toLowerCase());
  if (raw == null) return fallback;
  return Boolean(raw);
}

export function parseTwilioPricing(raw: unknown): TwilioPricingConfig {
  const d = raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : {};
  const outbound = parseUsd(d.outbound_usd_per_minute, DEFAULT_TWILIO_PRICING.outbound_usd_per_minute);
  const inbound = parseUsd(d.inbound_usd_per_minute, DEFAULT_TWILIO_PRICING.inbound_usd_per_minute);
  let custOut = parseUsd(
    d.customer_outbound_usd_per_minute,
    DEFAULT_TWILIO_PRICING.customer_outbound_usd_per_minute,
  );
  let custIn = parseUsd(
    d.customer_inbound_usd_per_minute,
    DEFAULT_TWILIO_PRICING.customer_inbound_usd_per_minute,
  );
  if (custOut <= 0 && outbound > 0) custOut = outbound * 2;
  if (custIn <= 0 && inbound > 0) custIn = inbound * 2;
  return {
    outbound_usd_per_minute: outbound,
    inbound_usd_per_minute: inbound,
    phone_number_usd_per_month: parseUsd(
      d.phone_number_usd_per_month,
      DEFAULT_TWILIO_PRICING.phone_number_usd_per_month,
    ),
    customer_outbound_usd_per_minute: custOut,
    customer_inbound_usd_per_minute: custIn,
    min_billable_sec: 60,
    billing_block_sec: 60,
    charge_customer_on_no_answer: true,
    charge_customer_on_busy_failed: false,
  };
}

export function parseOpenAIPricing(raw: unknown): OpenAIPricingConfig {
  const d = raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : {};
  const wholesale1k = parseUsd(d.cost_per_1k_tokens, DEFAULT_OPENAI_PRICING.cost_per_1k_tokens);
  let customer1k = parseUsd(
    d.customer_usd_per_1k_tokens,
    DEFAULT_OPENAI_PRICING.customer_usd_per_1k_tokens,
  );
  if (customer1k <= 0 && wholesale1k > 0) customer1k = wholesale1k * 2;
  const wholesaleMin = parseUsd(
    d.estimated_usd_per_minute_connected,
    DEFAULT_OPENAI_PRICING.estimated_usd_per_minute_connected,
  );
  let customerMin = parseUsd(
    d.customer_usd_per_minute_connected,
    DEFAULT_OPENAI_PRICING.customer_usd_per_minute_connected,
  );
  if (customerMin <= 0 && wholesaleMin > 0) customerMin = wholesaleMin * 2;
  let cacheCost = Number(d.cache_token_cost);
  if (!Number.isFinite(cacheCost)) cacheCost = DEFAULT_OPENAI_PRICING.cache_token_cost;
  cacheCost = Math.max(1, Math.min(1000, Math.floor(cacheCost)));
  return {
    cost_per_1k_tokens: wholesale1k,
    customer_usd_per_1k_tokens: customer1k,
    estimated_usd_per_minute_connected: wholesaleMin,
    customer_usd_per_minute_connected: customerMin,
    realtime_audio_input_usd_per_1m_tokens: parseUsd(
      d.realtime_audio_input_usd_per_1m_tokens,
      DEFAULT_OPENAI_PRICING.realtime_audio_input_usd_per_1m_tokens,
    ),
    realtime_audio_output_usd_per_1m_tokens: parseUsd(
      d.realtime_audio_output_usd_per_1m_tokens,
      DEFAULT_OPENAI_PRICING.realtime_audio_output_usd_per_1m_tokens,
    ),
    cache_token_cost: cacheCost,
  };
}

export function openaiWholesaleUsdPerMinute(openai: OpenAIPricingConfig): number {
  const inRate = openai.realtime_audio_input_usd_per_1m_tokens;
  const outRate = openai.realtime_audio_output_usd_per_1m_tokens;
  if (inRate > 0 && outRate > 0) {
    const derived =
      (OPENAI_AUDIO_INPUT_TOKENS_PER_MIN / 1_000_000) * inRate +
      (OPENAI_AUDIO_OUTPUT_TOKENS_PER_MIN / 1_000_000) * outRate;
    if (derived > 0) return Math.round(derived * 1_000_000) / 1_000_000;
  }
  return openai.estimated_usd_per_minute_connected;
}

export function openaiCustomerUsdPerToken(openai: OpenAIPricingConfig): number {
  return Math.round((openai.customer_usd_per_1k_tokens / 1000) * 1_000_000) / 1_000_000;
}

export function addonPackPriceFromOpenai(quantity: number, customerUsdPer1k: number): number {
  const qty = Math.max(0, Math.floor(Number(quantity) || 0));
  const rate = Math.max(0, Number(customerUsdPer1k) || 0);
  return Math.round((qty / 1000) * rate * 100) / 100;
}

export function isOpenAiSyncedModule(featureKey: string): boolean {
  return featureKey.startsWith('agent_') || featureKey === 'embed_chat_widget';
}

export function parseSendGridPricing(raw: unknown): SendGridPricingConfig {
  const d = raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : {};
  const wholesale = parseUsd(d.usd_per_email, DEFAULT_SENDGRID_PRICING.usd_per_email);
  let customer = parseUsd(d.customer_usd_per_email, DEFAULT_SENDGRID_PRICING.customer_usd_per_email);
  if (customer <= 0 && wholesale > 0) customer = wholesale * 2;
  return {
    usd_per_email: wholesale,
    customer_usd_per_email: customer,
    monthly_plan_usd: parseUsd(d.monthly_plan_usd, DEFAULT_SENDGRID_PRICING.monthly_plan_usd),
  };
}

export function parseProviderPricing(raw: unknown): ProviderPricingConfig {
  const d = raw && typeof raw === 'object' ? (raw as Record<string, unknown>) : {};
  return {
    twilio: parseTwilioPricing(d.twilio),
    openai: parseOpenAIPricing(d.openai),
    sendgrid: parseSendGridPricing(d.sendgrid),
  };
}

export function twilioRateForFeatureKey(
  twilio: TwilioPricingConfig,
  featureKey: string,
): number {
  return featureKey === 'inbound_calling'
    ? twilio.inbound_usd_per_minute
    : twilio.outbound_usd_per_minute;
}

export function customerRateForFeatureKey(
  twilio: TwilioPricingConfig,
  featureKey: string,
): number {
  return featureKey === 'inbound_calling'
    ? twilio.customer_inbound_usd_per_minute
    : twilio.customer_outbound_usd_per_minute;
}

/** Round USD for display/storage — avoids 0.015 → "0.01" float artifacts. */
export function roundUsd(amount: number, decimals: number): number {
  if (!Number.isFinite(amount)) return 0;
  const factor = 10 ** decimals;
  return Math.round(amount * factor) / factor;
}

export function formatProviderUsdExact(amount: number): string {
  if (!Number.isFinite(amount)) return '$0.0000';
  return `$${roundUsd(amount, 4).toFixed(4)}`;
}

/** Per-minute / per-call unit rates — 4 decimals when under $1. */
export function formatUnitPriceUsd(amount: number): string {
  if (!Number.isFinite(amount)) return '$0.0000';
  const n = roundUsd(amount, 4);
  if (n !== 0 && Math.abs(n) < 1) return `$${n.toFixed(4)}`;
  return `$${roundUsd(amount, 2).toFixed(2)}`;
}

export function twilioMinCostForVoiceRules(
  twilio: TwilioPricingConfig,
  featureKey: string,
): number {
  const rate = twilioRateForFeatureKey(twilio, featureKey);
  const block = Math.max(1, twilio.billing_block_sec);
  const minSec = Math.max(1, twilio.min_billable_sec);
  return rate * (minSec / block);
}

export type MinutesCostEstimate = {
  minutes: number;
  twilio_cost_usd: number;
  openai_cost_usd: number;
  combined_cost_usd: number;
  sell_revenue_usd: number;
  margin_usd: number;
  margin_percent: number;
};

export function estimateTwilioMinutesMargin(
  minutes: number,
  twilioUsdPerMinute: number,
  sellUsdPerMinute: number,
): Pick<MinutesCostEstimate, 'minutes' | 'twilio_cost_usd' | 'sell_revenue_usd' | 'margin_usd' | 'margin_percent'> {
  const m = Math.max(0, Number(minutes) || 0);
  const twilio = Math.round(m * Math.max(0, twilioUsdPerMinute) * 10000) / 10000;
  const sell = Math.round(m * Math.max(0, sellUsdPerMinute) * 10000) / 10000;
  const margin = Math.round((sell - twilio) * 10000) / 10000;
  const marginPct = sell > 0 ? Math.round((margin / sell) * 10000) / 100 : 0;
  return {
    minutes: m,
    twilio_cost_usd: twilio,
    sell_revenue_usd: sell,
    margin_usd: margin,
    margin_percent: marginPct,
  };
}

export type EmailsCostEstimate = {
  emails: number;
  sendgrid_cost_usd: number;
  sendgrid_variable_usd: number;
  sendgrid_plan_usd: number;
  sell_revenue_usd: number;
  margin_usd: number;
  margin_percent: number;
};

export function estimateSendGridEmailsMargin(
  emails: number,
  sendgridUsdPerEmail: number,
  sellUsdPerEmail: number,
  monthlyPlanUsd = 0,
): EmailsCostEstimate {
  const n = Math.max(0, Number(emails) || 0);
  const variable = Math.round(n * Math.max(0, sendgridUsdPerEmail) * 10000) / 10000;
  const plan = Math.round(Math.max(0, monthlyPlanUsd) * 10000) / 10000;
  const sendgrid = Math.round((variable + plan) * 10000) / 10000;
  const sell = Math.round(n * Math.max(0, sellUsdPerEmail) * 10000) / 10000;
  const margin = Math.round((sell - sendgrid) * 10000) / 10000;
  const marginPct = sell > 0 ? Math.round((margin / sell) * 10000) / 100 : 0;
  return {
    emails: n,
    sendgrid_cost_usd: sendgrid,
    sendgrid_variable_usd: variable,
    sendgrid_plan_usd: plan,
    sell_revenue_usd: sell,
    margin_usd: margin,
    margin_percent: marginPct,
  };
}

export function estimateMinutesCost(
  minutes: number,
  twilioUsdPerMinute: number,
  openaiUsdPerMinute: number,
  sellUsdPerMinute: number,
): MinutesCostEstimate {
  const m = Math.max(0, Number(minutes) || 0);
  const twilio = Math.round(m * Math.max(0, twilioUsdPerMinute) * 10000) / 10000;
  const openai = Math.round(m * Math.max(0, openaiUsdPerMinute) * 10000) / 10000;
  const combined = Math.round((twilio + openai) * 10000) / 10000;
  const sell = Math.round(m * Math.max(0, sellUsdPerMinute) * 10000) / 10000;
  const margin = Math.round((sell - combined) * 10000) / 10000;
  const marginPct = sell > 0 ? Math.round((margin / sell) * 10000) / 100 : 0;
  return {
    minutes: m,
    twilio_cost_usd: twilio,
    openai_cost_usd: openai,
    combined_cost_usd: combined,
    sell_revenue_usd: sell,
    margin_usd: margin,
    margin_percent: marginPct,
  };
}

export function markupFromSellPerMinute(
  twilioUsdPerMinute: number,
  sellUsdPerMinute: number,
): number {
  if (twilioUsdPerMinute <= 0) return sellUsdPerMinute > 0 ? 1 : 0;
  return Math.max(0, sellUsdPerMinute / twilioUsdPerMinute);
}

export function formatProviderUsd(amount: number): string {
  if (!Number.isFinite(amount)) return '$0.00';
  const n = roundUsd(amount, 4);
  if (n !== 0 && Math.abs(n) < 1) return `$${n.toFixed(4)}`;
  return `$${roundUsd(amount, 2).toFixed(2)}`;
}
