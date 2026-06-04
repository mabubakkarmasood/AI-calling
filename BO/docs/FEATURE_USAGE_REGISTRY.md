# Feature Usage Registry

Single source of truth for **how each catalog feature is measured**, **limited**, and **incremented** for admin usage log and API enforcement.

## Entitlement scope

- Each purchase gets a new `entitlement_id` (in `subscription_plan_snapshot`).
- Active usage counters live on `tenant_entitlement_usage` keyed by `(tenant_id, entitlement_id)`.
- Period: `captured_at` from snapshot → + `billing_period_months` (default 1), each period month = **30 days**.
- **Multi-month packages:** builder limits are **per month** (`monthly_value` in snapshot); term display = `monthly × billing_period_months`. Unused allowance **expires** at each 30-day boundary (`monthly_bucket_state.history` on `tenant_entitlement_usage`).
- **New package purchase** → new entitlement → new empty usage row; prior `usage_log_orders` rows → **suspended** (frozen usage on that entitlement only). **No** carryover of unused quota from the previous package.
- Admin Usage log: **one Active** package per tenant; older orders show **Suspended** and usage from `tenant_entitlement_usage` for that order’s `entitlement_id` (not live ORM re-count).
- Legacy `tenant_usage` (calendar month) is still updated for backward compatibility during transition.

## Reset rules

| Event | Limits | Usage counters |
|-------|--------|----------------|
| New paid package / checkout | From new frozen snapshot | **Reset** (new entitlement row) |
| Mid-cycle admin plan change | New snapshot | Product decision: reset or carry (default: reset on new entitlement) |
| Calendar month rollover | Unchanged | Entitlement row unchanged (3‑month block) |

## Measure types

| Type | Description |
|------|-------------|
| `ORM_CREATE_COUNT` | Count rows created in entitlement period (leads, campaigns, lists) |
| `JSON_COUNTER` | `feature_usage_counts[key]` on entitlement row |
| `VOICE_OUTBOUND` | Outbound call attempts (split from inbound) |
| `VOICE_INBOUND` | Inbound AI answered (non-IVR) |
| `VOICE_IVR` | Inbound calls handled via IVR menu |
| `CALLS_TABLE` | Aggregate from `calls` (minutes, recordings, ai_notes) |
| `DOCUMENTS` | KB document uploads (calling vs chat by key) |
| `TOKENS` | AI tokens (KB / chat) |
| `INTEGRATION_EVENTS` | CRM/Google sync events in period |
| `PRODUCT_COUNT` | Product catalog rows |
| `BOOLEAN` | On/off entitlement only (no numeric meter) |
| `NOT_TRACKED` | In plan but no meter yet (shows 0) |

## Price units (module catalog)

`flat` | `per_call` | `per_minute` | `per_month` | `per_unit` — limit unit comes from builder `data_limit` + `data_limit_unit` or `FEATURE_LIMIT_UNITS`.

## Catalog keys (32)

See `app/services/feature_usage_catalog.py` — must match frontend `FEATURES_CATALOG`.

## API surface

- `FeatureUsageRegistry.measure_usage(tenant, feature_key, ...)`
- `FeatureUsageRegistry.get_limit(tenant, feature_key, ...)`
- `FeatureUsageRegistry.increment(tenant_id, feature_key, delta, **ctx)`
- `FeatureUsageRegistry.check_allowed(tenant_id, feature_key)`
- `FeatureUsageRegistry.usage_for_entitlement(tenant, plan_feature_keys)`

## Parity

`tests/unit/test_feature_usage_registry.py` asserts registry keys === catalog keys.
`tests/unit/test_feature_usage_registry_db.py` covers voice split, backfill, and limit enforcement (requires full backend deps).

## Backfill

After migration, run once:

```bash
python scripts/backfill_entitlement_usage.py
# or dry-run:
python scripts/backfill_entitlement_usage.py --dry-run
```
