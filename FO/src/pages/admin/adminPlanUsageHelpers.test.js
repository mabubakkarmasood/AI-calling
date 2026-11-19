"use strict";
Object.defineProperty(exports, "__esModule", { value: true });
var vitest_1 = require("vitest");
vitest_1.vi.mock('./AdminPackages', function () { return ({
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
}); });
var adminPlanUsageHelpers_1 = require("./adminPlanUsageHelpers");
var featureLimits = { outbound_calling: { value: 123, unit: 'minutes' } };
var purchasedLines = [
    {
        feature_key: 'outbound_calling',
        sell_price: 4.92,
        price_unit: 'per_minute',
        data_limit: 123,
        data_limit_unit: 'minutes',
    },
];
var cu = {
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
var planCap = { max_calls_per_month: 0, max_documents: 0 };
(0, vitest_1.describe)('limitUsedMetrics per-minute voice', function () {
    (0, vitest_1.it)('formats 60 sec as 1 min used and ~122 min remaining', function () {
        var m = (0, adminPlanUsageHelpers_1.limitUsedMetrics)('outbound_calling', featureLimits, purchasedLines, cu, planCap);
        (0, vitest_1.expect)(m.isMinuteVoice).toBe(true);
        (0, vitest_1.expect)(m.limitCapacity).toBe(123 * 60);
        (0, vitest_1.expect)(m.used).toBe('1 min');
        (0, vitest_1.expect)(m.remaining).toBe('122 min');
        (0, vitest_1.expect)(m.remainingNum).toBe(123 * 60 - 60);
    });
    (0, vitest_1.it)('utilization is ~0.8% not 49%', function () {
        var m = (0, adminPlanUsageHelpers_1.limitUsedMetrics)('outbound_calling', featureLimits, purchasedLines, cu, planCap);
        var pct = (0, adminPlanUsageHelpers_1.utilizationPercent)(m);
        (0, vitest_1.expect)(pct).not.toBeNull();
        (0, vitest_1.expect)(pct).toBeLessThan(2);
        (0, vitest_1.expect)(pct).toBeGreaterThan(0.5);
    });
    (0, vitest_1.it)('progress bar uses seconds capacity', function () {
        var m = (0, adminPlanUsageHelpers_1.limitUsedMetrics)('outbound_calling', featureLimits, purchasedLines, cu, planCap);
        var bar = (0, adminPlanUsageHelpers_1.limitBarValues)(m);
        (0, vitest_1.expect)(bar).toEqual({ used: 60, limit: 123 * 60 });
    });
});
(0, vitest_1.describe)('computeUsageLogPackagePoolMoney per-minute voice', function () {
    (0, vitest_1.it)('prorates pool by seconds not minutes', function () {
        var byFeature = (0, adminPlanUsageHelpers_1.computeUsageLogPackagePoolMoney)(['outbound_calling'], featureLimits, purchasedLines, cu, planCap, { outbound_calling: { price_unit: 'per_minute', individual_price_usd: 0.04 } }).byFeature;
        var row = byFeature.outbound_calling;
        (0, vitest_1.expect)(row.usedCents).not.toBeNull();
        (0, vitest_1.expect)(row.usedCents).toBeLessThan(20);
        (0, vitest_1.expect)(row.remainingCents + row.usedCents).toBe(492);
    });
});
(0, vitest_1.describe)('usageLogMultiplyExplanation per-minute voice', function () {
    (0, vitest_1.it)('shows per-minute rate not seconds × per-min rate', function () {
        var m = (0, adminPlanUsageHelpers_1.limitUsedMetrics)('outbound_calling', featureLimits, purchasedLines, cu, planCap);
        var byFeature = (0, adminPlanUsageHelpers_1.computeUsageLogPackagePoolMoney)(['outbound_calling'], featureLimits, purchasedLines, cu, planCap, { outbound_calling: { price_unit: 'per_minute', individual_price_usd: 0.04 } }).byFeature;
        var money = byFeature.outbound_calling;
        var label = (0, adminPlanUsageHelpers_1.usageLogMultiplyExplanation)(m, purchasedLines[0], 'per_minute', money.usedCents, money.remainingCents, { price_unit: 'per_minute', individual_price_usd: 0.04 });
        (0, vitest_1.expect)(label).toContain('/min');
        (0, vitest_1.expect)(label).not.toMatch(/^60 ×/);
        (0, vitest_1.expect)(label).toContain('1 min');
    });
});
