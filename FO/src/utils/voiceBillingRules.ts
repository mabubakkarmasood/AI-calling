export const DEFAULT_VOICE_MIN_BILLABLE_SEC = 60;
export const DEFAULT_VOICE_BILLING_BLOCK_SEC = 60;
export const DEFAULT_TWILIO_MIN_COST_USD = 0;
export const DEFAULT_CUSTOMER_BLOCK_PRICE_USD = 0;
export const DEFAULT_MARKUP_MULTIPLIER = 1;

export type VoiceBillingRules = {
  min_billable_sec: number;
  billing_block_sec: number;
  /** What Twilio charges for the minimum billable window (e.g. ring/no-answer). */
  twilio_min_cost_usd: number;
  /** Multiplier applied to scaled Twilio block cost → customer block price. */
  markup_multiplier: number;
  /** Derived: customer price per billing block (stored for APIs / Per min sync). */
  customer_block_price_usd: number;
};

function parseUsd(raw: unknown, fallback: number): number {
  const n = Number(raw);
  return Number.isFinite(n) && n >= 0 ? n : fallback;
}

function parseMultiplier(raw: unknown, fallback: number): number {
  const n = Number(raw);
  return Number.isFinite(n) && n >= 0 ? n : fallback;
}

/** Twilio cost for one full billing block, scaled from the minimum window. */
export function computeTwilioBlockCostUsd(
  twilioMinCostUsd: number,
  minBillableSec: number,
  billingBlockSec: number,
): number {
  const min = Math.max(1, Math.floor(minBillableSec) || DEFAULT_VOICE_MIN_BILLABLE_SEC);
  const block = Math.max(1, Math.floor(billingBlockSec) || DEFAULT_VOICE_BILLING_BLOCK_SEC);
  const twilioMin = Math.max(0, twilioMinCostUsd);
  return twilioMin * (block / min);
}

/** Customer price per billing block = Twilio block cost × markup. */
export function computeCustomerBlockPriceUsd(
  twilioMinCostUsd: number,
  minBillableSec: number,
  billingBlockSec: number,
  markupMultiplier: number,
): number {
  const twilioBlock = computeTwilioBlockCostUsd(twilioMinCostUsd, minBillableSec, billingBlockSec);
  return twilioBlock * Math.max(0, markupMultiplier);
}

export function computeMinimumCustomerCharge(
  customerBlockPriceUsd: number,
  minBillableSec: number,
  billingBlockSec: number,
): number {
  const block = Math.max(1, Math.floor(billingBlockSec) || DEFAULT_VOICE_BILLING_BLOCK_SEC);
  const min = Math.max(1, Math.floor(minBillableSec) || DEFAULT_VOICE_MIN_BILLABLE_SEC);
  const price = Math.max(0, customerBlockPriceUsd);
  return price * (min / block);
}

/** Minimum charge when price is derived from Twilio min cost × markup. */
export function computeMinimumCustomerChargeFromTwilio(
  twilioMinCostUsd: number,
  markupMultiplier: number,
): number {
  return Math.max(0, twilioMinCostUsd) * Math.max(0, markupMultiplier);
}

export function inferMarkupMultiplier(
  twilioMinCostUsd: number,
  minBillableSec: number,
  billingBlockSec: number,
  customerBlockPriceUsd: number,
  storedMarkup?: number,
): number {
  if (storedMarkup != null && storedMarkup > 0) {
    return storedMarkup;
  }
  const twilioBlock = computeTwilioBlockCostUsd(twilioMinCostUsd, minBillableSec, billingBlockSec);
  if (twilioBlock > 0 && customerBlockPriceUsd > 0) {
    return customerBlockPriceUsd / twilioBlock;
  }
  return DEFAULT_MARKUP_MULTIPLIER;
}

export function formatVoiceBillingUsd(amount: number): string {
  if (!Number.isFinite(amount)) return '$0.00';
  if (amount > 0 && amount < 0.01) return `$${amount.toFixed(4)}`;
  return `$${amount.toFixed(2)}`;
}

export function formatMarkupMultiplier(value: number): string {
  if (!Number.isFinite(value)) return '1×';
  if (value >= 100) return `${Math.round(value)}×`;
  if (value >= 10) return `${value.toFixed(1)}×`;
  return `${value.toFixed(2)}×`;
}

export function parseVoiceBillingRules(raw: unknown): VoiceBillingRules {
  if (!raw || typeof raw !== 'object') {
    return {
      min_billable_sec: DEFAULT_VOICE_MIN_BILLABLE_SEC,
      billing_block_sec: DEFAULT_VOICE_BILLING_BLOCK_SEC,
      twilio_min_cost_usd: DEFAULT_TWILIO_MIN_COST_USD,
      markup_multiplier: DEFAULT_MARKUP_MULTIPLIER,
      customer_block_price_usd: DEFAULT_CUSTOMER_BLOCK_PRICE_USD,
    };
  }
  const o = raw as Record<string, unknown>;
  const min = Number(o.min_billable_sec);
  const block = Number(o.billing_block_sec);
  const minSec =
    Number.isFinite(min) && min >= 1 ? Math.min(300, Math.floor(min)) : DEFAULT_VOICE_MIN_BILLABLE_SEC;
  const blockSec =
    Number.isFinite(block) && block >= 1
      ? Math.min(3600, Math.floor(block))
      : DEFAULT_VOICE_BILLING_BLOCK_SEC;
  const twilioMin = parseUsd(o.twilio_min_cost_usd, DEFAULT_TWILIO_MIN_COST_USD);
  const storedCustomer = parseUsd(o.customer_block_price_usd, DEFAULT_CUSTOMER_BLOCK_PRICE_USD);
  const storedMarkup = parseMultiplier(o.markup_multiplier, 0);
  const markup = inferMarkupMultiplier(twilioMin, minSec, blockSec, storedCustomer, storedMarkup > 0 ? storedMarkup : undefined);
  const customer =
    storedCustomer > 0
      ? storedCustomer
      : computeCustomerBlockPriceUsd(twilioMin, minSec, blockSec, markup);
  return {
    min_billable_sec: minSec,
    billing_block_sec: blockSec,
    twilio_min_cost_usd: twilioMin,
    markup_multiplier: markup,
    customer_block_price_usd: customer,
  };
}

export function voiceBillingRulesToPayload(
  minBillableSec: number,
  billingBlockSec: number,
  twilioMinCostUsd: number,
  markupMultiplier: number,
): VoiceBillingRules {
  const min_sec = Math.min(300, Math.max(1, Math.floor(minBillableSec) || DEFAULT_VOICE_MIN_BILLABLE_SEC));
  const billing_block_sec = Math.min(
    3600,
    Math.max(1, Math.floor(billingBlockSec) || DEFAULT_VOICE_BILLING_BLOCK_SEC),
  );
  const twilio_min_cost_usd = Math.max(0, Number(twilioMinCostUsd) || 0);
  const markup_multiplier = Math.max(0, Number(markupMultiplier) || 0);
  const customer_block_price_usd = computeCustomerBlockPriceUsd(
    twilio_min_cost_usd,
    min_sec,
    billing_block_sec,
    markup_multiplier,
  );
  return {
    min_billable_sec: min_sec,
    billing_block_sec,
    twilio_min_cost_usd,
    markup_multiplier,
    customer_block_price_usd,
  };
}

export type VoiceBillingSummary = {
  twilioUnitSec: number;
  twilioUnitCostUsd: number;
  twilioBlockSec: number;
  twilioBlockCostUsd: number;
  customerBlockSec: number;
  customerBlockPriceUsd: number;
  /** What we charge the customer for the Twilio minimum window (e.g. 14 sec). */
  customerTwilioUnitChargeUsd: number;
  /** Twilio block cost × markup — recommended sell price for one billing block. */
  recommendedBlockPriceUsd: number;
  /** Final price charged to customer per billing block (60 sec / per min). */
  finalCustomerBlockChargeUsd: number;
  markupMultiplier: number;
  marginOnMinUsd: number;
  marginOnBlockUsd: number;
};

export function buildVoiceBillingSummary(
  twilioMinCostUsd: number,
  minBillableSec: number,
  billingBlockSec: number,
  markupMultiplier: number,
): VoiceBillingSummary {
  const twilioUnitSec = Math.max(1, Math.floor(minBillableSec) || DEFAULT_VOICE_MIN_BILLABLE_SEC);
  const twilioBlockSec = Math.max(1, Math.floor(billingBlockSec) || DEFAULT_VOICE_BILLING_BLOCK_SEC);
  const twilioUnitCostUsd = Math.max(0, twilioMinCostUsd);
  const twilioBlockCostUsd = computeTwilioBlockCostUsd(twilioUnitCostUsd, twilioUnitSec, twilioBlockSec);
  const markup = Math.max(0, markupMultiplier);
  const customerBlockPriceUsd = twilioBlockCostUsd * markup;
  const customerTwilioUnitChargeUsd = twilioUnitCostUsd * markup;
  return {
    twilioUnitSec,
    twilioUnitCostUsd,
    twilioBlockSec,
    twilioBlockCostUsd,
    customerBlockSec: twilioBlockSec,
    customerBlockPriceUsd,
    customerTwilioUnitChargeUsd,
    recommendedBlockPriceUsd: customerBlockPriceUsd,
    finalCustomerBlockChargeUsd: customerBlockPriceUsd,
    markupMultiplier: markup,
    marginOnMinUsd: customerTwilioUnitChargeUsd - twilioUnitCostUsd,
    marginOnBlockUsd: customerBlockPriceUsd - twilioBlockCostUsd,
  };
}

export function isVoiceBillingFeatureKey(featureKey: string): boolean {
  return featureKey === 'outbound_calling' || featureKey === 'inbound_calling';
}
