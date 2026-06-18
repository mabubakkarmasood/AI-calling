import type { CurrentUsageRow } from '../pages/admin/adminPlanUsageHelpers';
import type { BuilderLineSnap } from '../pages/admin/adminPlanUsageHelpers';

export interface TenantBillingOrderRow {
  id: string;
  order_no: string;
  client_name: string;
  payment_status: string;
  package_name: string;
  package_status: string | null;
  occurred_at: string | null;
  amount_usd: number | null;
}

export interface TenantOrderDetailResponse {
  client?: { display_name?: string };
  order: {
    id?: string;
    order_no?: string;
    package_name?: string;
    occurred_at?: string | null;
    amount_usd?: number | null;
    payment_status?: string;
    package_status?: string;
    ended_at?: string | null;
  };
  pricing_at_purchase?: Record<string, unknown>;
  plan?: {
    features?: string[];
    feature_limits?: Record<string, { value: number; unit: string }>;
    max_calls_per_month?: number;
    max_documents?: number;
    builder_line_items?: BuilderLineSnap[];
  };
  purchased?: {
    builder_line_items?: BuilderLineSnap[];
    feature_limits?: Record<string, { value: number; unit: string }>;
  };
  current_usage: CurrentUsageRow;
}
