export interface User {
  id: string;
  email: string;
  full_name: string;
  role: string;
  tenant_id: string;
  is_active: boolean;
  email_verified?: boolean;
  /** Bypasses package feature gating (nav + routes); use for internal developers */
  full_platform_access?: boolean;
  subscription_plan?: string;
  /** True after admin revoked access via cancellation appeal (until re-subscribe) */
  subscription_access_revoked?: boolean;
  requires_plan_selection?: boolean;
}

export interface Tenant {
  id: string;
  name: string;
  domain: string | null;
  subscription_plan: string;
  subscription_entitlement_id?: string | null;
  subscription_plan_snapshot?: {
    entitlement_id?: string;
    plan_slug?: string;
    plan_name?: string;
    captured_at?: string;
    features?: string[];
    feature_limits?: Record<string, unknown>;
    builder_line_items?: unknown[];
    price_monthly?: number;
  } | null;
  is_active: boolean;
  google_sheet_id: string | null;
  google_sheet_name: string | null;
  google_sheet_calls_id: string | null;
  google_sheet_calls_name: string | null;
  google_sheet_orders_id: string | null;
  google_sheet_orders_name: string | null;
  embed_enabled: boolean | null;
  embed_color: string | null;
  embed_template: string | null;
  embed_agent_name: string | null;
  google_client_id: string | null; // Customer's own Google OAuth Client ID
  company_description: string | null;
  agent_voice_preset: string | null; // marketing_pro, cold_caller, warm_outreach, etc.
  agent_system_prompt: string | null; // Custom support chat / AI instructions
  agent_name: string | null; // Name AI says when calling: "Hi, this is [agent_name] from [company]"
  outbound_phone_number: string | null;
  created_at: string;
}

export interface AgentVoicePreset {
  id: string;
  name: string;
  description: string;
  voice: string;
  avatar: string;
  style_instructions: string;
  show_embed?: boolean;
  /** Package feature module key (e.g. agent_marketing_pro) */
  module_key?: string;
}

export interface PhoneNumberStatus {
  phone_number: string | null;
  status: string; // pending, active, releasing, none
  region: string | null;
  provider: string | null;
  assigned_at: string | null;
  released_at: string | null;
  is_auto_provisioned: boolean; // True if auto-provisioned, False if manual
  // Legacy fields for backward compatibility
  phone_number_sid?: string | null;
  configured?: boolean;
}

export interface Lead {
  id: string;
  tenant_id: string;
  name: string;
  phone: string;
  company_phone: string | null;
  email: string | null;
  company: string | null;
  title: string | null;
  industry: string | null;
  address: string | null;
  integration_source: string | null; // zoho, hubspot, salesforce, brevo, apollo, google_sheets, manual
  status: string;
  notes: string | null;
  metadata_json: Record<string, unknown> | null;
  call_attempts: number;
  last_called_at: string | null;
  meeting_time: string | null;
  timezone: string;
  created_at: string;
  updated_at: string;
}

export interface FollowupLead {
  id: string;
  name: string;
  email: string | null;
  phone: string;
  company: string | null;
  title: string | null;
  status: string;
  call_attempts: number;
  last_called_at: string | null;
  meeting_time: string | null;
  last_call_summary: string | null;
  interest_level: string | null;
  last_call_notes: string | null;
}

export interface Campaign {
  id: string;
  tenant_id: string;
  list_id: string | null;
  name: string;
  description: string | null;
  campaign_type: string;
  status: string;
  lead_filter: Record<string, unknown> | null;
  schedule_config: Record<string, unknown> | null;
  agent_prompt_override: string | null;
  max_calls_per_day: number;
  max_retries: number;
  calls_per_minute: number;
  total_leads: number;
  completed_calls: number;
  successful_calls: number;
  meetings_booked: number;
  is_active: boolean;
  started_at: string | null;
  completed_at: string | null;
  created_at: string;
}

export interface List {
  id: string;
  tenant_id: string;
  name: string;
  description: string | null;
  lead_count: number;
  created_at: string;
  updated_at: string;
}

export interface ListDetail extends List {
  leads: Array<{
    id: string;
    name: string;
    phone: string;
    email: string | null;
    company: string | null;
    status: string;
    integration_source: string | null;
  }>;
}

export interface AINotes {
  key_discussion_points?: string[];
  lead_pain_points?: string[];
  objections_raised?: string[];
  buying_signals?: string[];
  competitor_mentions?: string[];
  action_items?: string[];
  sentiment?: string;
  sentiment_shifts?: string[];
  budget_indicators?: string | null;
  decision_timeline?: string | null;
  decision_makers?: string[];
  recommended_next_steps?: string[];
  meeting_prep_notes?: string | null;
}

export interface Call {
  id: string;
  tenant_id: string;
  campaign_id: string | null;
  lead_id: string | null;
  vapi_call_id: string | null;
  status: string;
  duration: number | null;
  cost: number | null;
  transcript: string | null;
  summary: string | null;
  client_response: string | null;
  interest_level: string | null;
  meeting_time: string | null;
  meeting_notes: string | null;
  recording_url: string | null;
  ai_notes: AINotes | null;
  started_at: string | null;
  ended_at: string | null;
  created_at: string;
}

export interface Document {
  id: string;
  tenant_id: string;
  filename: string;
  original_filename: string;
  file_type: string;
  file_size: number | null;
  status: string;
  knowledge_base_type?: 'calling' | 'chat_support';
  chunk_count: number;
  error_message: string | null;
  created_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: string;
  user: User;
}

export interface LeadStats {
  total: number;
  by_status: Record<string, number>;
}

export interface CallStats {
  total_calls: number;
  completed_calls: number;
  meetings_booked: number;
  avg_duration_seconds: number;
  by_status: Record<string, number>;
  by_interest: Record<string, number>;
}

export interface GoogleIntegrationStatus {
  connected: boolean;
  has_custom_oauth: boolean;
  sheet_id: string | null;
  sheet_name: string | null;
}

export interface CRMStatus {
  zoho: { connected: boolean };
  salesforce: { connected: boolean };
  hubspot: { connected: boolean };
  brevo: { connected: boolean };
  apollo: { connected: boolean };
}

export interface IntegrationAnalyticsSummary {
  [integration: string]: {
    total_events: number;
    total_records: number;
    success_count: number;
    failed_count: number;
  };
}

export interface IntegrationAnalyticsDaily {
  [date: string]: {
    [integration: string]: number;
  };
}

export interface IntegrationActionBreakdown {
  action: string;
  count: number;
  records: number;
}
