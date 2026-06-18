import { describe, expect, it, vi } from 'vitest';

vi.mock('./AdminPackages', () => ({
  FEATURES_CATALOG: [
    {
      key: 'outbound_calling',
      label: 'Outbound AI Calling',
      description: 'AI outbound calls',
      category: 'Calling',
    },
    {
      key: 'follow_up_calls',
      label: 'Follow-Up Call Campaigns',
      description: 'Follow-up campaigns',
      category: 'Campaigns',
    },
  ],
  FEATURE_LIMIT_UNITS: { outbound_calling: 'calls' },
}));

import {
  computeUsageLogPackagePoolMoney,
  limitUsedMetrics,
  usageLogMultiplyExplanation,
  utilizationPercent,
  limitBarValues,
  type BuilderLineSnap,
  type CurrentUsageRow,
} from './adminPlanUsageHelpers';

const featureLimits = { outbound_calling: { value: 123, unit: 'minutes' } };
const purchasedLines: BuilderLineSnap[] = [
  {
    feature_key: 'outbound_calling',
    sell_price: 4.92,
    price_unit: 'per_minute',
    data_limit: 123,
    data_limit_unit: 'minutes',
  },
];
const cu: CurrentUsageRow = {
  month: '2026-06',
  calls_used: 1,
  calls_limit: 123,
  calls_remaining: 122,
  documents_used: 0,
  documents_limit: 0,
  documents_remaining: 0,
  tokens_used: 0,
  features: { outbound_calling: 60 },
};
const planCap = { max_calls_per_month: 0, max_documents: 0 };

describe('limitUsedMetrics per-minute voice', () => {
  it('formats 60 sec as 1 min used and ~122 min remaining', () => {
    const m = limitUsedMetrics('outbound_calling', featureLimits, purchasedLines, cu, planCap);
    expect(m.isMinuteVoice).toBe(true);
    expect(m.limitCapacity).toBe(123 * 60);
    expect(m.used).toBe('1 min');
    expect(m.remaining).toBe('122 min');
    expect(m.remainingNum).toBe(123 * 60 - 60);
  });

  it('utilization is ~0.8% not 49%', () => {
    const m = limitUsedMetrics('outbound_calling', featureLimits, purchasedLines, cu, planCap);
    const pct = utilizationPercent(m);
    expect(pct).not.toBeNull();
    expect(pct!).toBeLessThan(2);
    expect(pct!).toBeGreaterThan(0.5);
  });

  it('progress bar uses seconds capacity', () => {
    const m = limitUsedMetrics('outbound_calling', featureLimits, purchasedLines, cu, planCap);
    const bar = limitBarValues(m);
    expect(bar).toEqual({ used: 60, limit: 123 * 60 });
  });
});

describe('computeUsageLogPackagePoolMoney per-minute voice', () => {
  it('prorates pool by seconds not minutes', () => {
    const { byFeature } = computeUsageLogPackagePoolMoney(
      ['outbound_calling'],
      featureLimits,
      purchasedLines,
      cu,
      planCap,
      { outbound_calling: { price_unit: 'per_minute', individual_price_usd: 0.04 } },
    );
    const row = byFeature.outbound_calling;
    expect(row.usedCents).not.toBeNull();
    expect(row.usedCents!).toBeLessThan(20);
    expect(row.remainingCents! + row.usedCents!).toBe(492);
  });
});

describe('usageLogMultiplyExplanation per-minute voice', () => {
  it('shows per-minute rate not seconds × per-min rate', () => {
    const m = limitUsedMetrics('outbound_calling', featureLimits, purchasedLines, cu, planCap);
    const { byFeature } = computeUsageLogPackagePoolMoney(
      ['outbound_calling'],
      featureLimits,
      purchasedLines,
      cu,
      planCap,
      { outbound_calling: { price_unit: 'per_minute', individual_price_usd: 0.04 } },
    );
    const money = byFeature.outbound_calling;
    const label = usageLogMultiplyExplanation(
      m,
      purchasedLines[0],
      'per_minute',
      money.usedCents,
      money.remainingCents,
      { price_unit: 'per_minute', individual_price_usd: 0.04 },
    );
    expect(label).toContain('/min');
    expect(label).not.toMatch(/^60 ×/);
    expect(label).toContain('1 min');
  });
});
