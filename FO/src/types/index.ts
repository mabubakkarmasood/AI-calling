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
  embed_avatar: string | null;
  embed_agent_name: string | null;
  google_client_id: string | null; // Customer's own Google OAuth Client ID
  company_description: string | null;
  agent_voice_preset: string | null; // marketing_pro, cold_caller, warm_outreach, etc.
  agent_system_prompt: string | null; // Custom support chat / AI instructions
  agent_name: string | null; // Name AI says when calling: "Hi, this is [agent_name] from [company]"
  outbound_phone_number: string | null;
  created_at: string;
}

export interface ChatProject {
  id: string;
  tenant_id: string;
  company_name: string;
  company_description: string | null;
  company_domain: string | null;
  agent_name: string;
  status: string;
  embed_enabled: boolean;
  embed_color: string | null;
  embed_template: string | null;
  embed_avatar: string | null;
  agent_system_prompt: string | null;
  agent_voice_preset: string | null;
  product_project_id: string | null;
  use_products_enabled: boolean;
  linked_catalog_name: string | null;
  whatsapp_enabled: boolean;
  whatsapp_configured: boolean;
  document_count: number;
  staff_unread_count?: number;
  pending_handoffs?: number;
  tokens_allocated?: number;
  tokens_used?: number;
  tokens_remaining?: number;
  is_token_stopped?: boolean;
  live_agent_available?: boolean;
  created_at: string;
  updated_at: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  sender_type: string;
  body: string;
  products?: Record<string, unknown>[] | null;
  created_at: string;
}

export interface ChatConversation {
  id: string;
  chat_project_id: string;
  channel: string;
  customer_phone: string | null;
  session_id: string | null;
  customer_label: string | null;
  status: string;
  staff_unread_count: number;
  last_message_at: string | null;
  last_message_preview: string | null;
  pending_handoff: boolean;
  is_customer_blocked?: boolean;
  created_at: string;
}

export interface ChatConversationDetail extends ChatConversation {
  messages: ChatMessage[];
}

export interface ChatProjectContact {
  id: string;
  phone_e164: string;
  label: string | null;
  first_seen_at: string;
  last_seen_at: string;
  message_count: number;
  last_message_preview: string | null;
}

export interface ChatWebsiteVisitor {
  id: string;
  session_id: string | null;
  conversation_id: string;
  label: string;
  last_seen_at: string | null;
  last_message_preview: string | null;
}

export interface ChatProjectStats {
  messages_today: number;
  cache_hits_today: number;
  cache_hit_rate: number;
  total_conversations: number;
  pending_handoffs: number;
  staff_unread_total: number;
}

export interface ChatTokenSummary {
  subscription_limit: number;
  subscription_used: number;
  subscription_remaining: number;
  subscription_resets_at: string | null;
  addon_balance: number;
  addon_pool_locked?: boolean;
  total_available: number;
  total_allocated: number;
  total_used: number;
  total_remaining_in_projects: number;
  unallocated: number;
  projects: {
    project_id: string;
    company_name: string;
    tokens_allocated: number;
    tokens_used: number;
    tokens_remaining: number;
    is_stopped: boolean;
  }[];
}

export interface ChatTokenUsageReport {
  period_days: number;
  since: string;
  totals: {
    input_tokens: number;
    output_tokens: number;
    cache_tokens: number;
    total_tokens: number;
  };
  projects: {
    project_id: string;
    company_name: string;
    input_tokens: number;
    output_tokens: number;
    cache_tokens: number;
    total_tokens: number;
    message_count: number;
  }[];
}

export interface ChatTokenReallocation {
  id: string;
  action: string;
  from_project_id: string | null;
  to_project_id: string | null;
  from_label?: string;
  to_label?: string;
  amount: number;
  note: string | null;
  created_at: string | null;
}

export interface ChatTokenUsageEntry {
  id: string;
  created_at: string | null;
  input_tokens: number;
  output_tokens: number;
  cache_tokens: number;
  total_tokens: number;
  source: string;
  channel: string | null;
}

export interface ChatProjectTokenLedger {
  project_id: string;
  company_name: string;
  period_days: number;
  usage_totals: {
    input_tokens: number;
    output_tokens: number;
    cache_tokens: number;
    total_tokens: number;
  };
  usage_entries: ChatTokenUsageEntry[];
  reallocations: ChatTokenReallocation[];
}

export interface ProductProject {
  id: string;
  tenant_id: string;
  name: string;
  description: string | null;
  store_domain: string | null;
  status: string;
  ai_order_taking_enabled: boolean;
  show_store_links: boolean;
  google_sheet_orders_id: string | null;
  google_sheet_orders_name: string | null;
  checkout_base_url: string | null;
  checkout_url_pattern: string;
  buy_now_button_label: string;
  whatsapp_buy_now_enabled: boolean;
  product_count: number;
  document_count: number;
  created_at: string;
  updated_at: string;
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
  tts_provider?: 'openai' | 'elevenlabs';
  elevenlabs_voice_id?: string | null;
  voice_display?: string;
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
  campaign_id?: string | null;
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

export interface CampaignActiveCallRow {
  call_id: string;
  status: string;
  lead_id?: string | null;
  lead_name?: string | null;
  lead_phone?: string | null;
  started_at?: string | null;
  created_at?: string | null;
}

export interface CampaignLeadActivityRow {
  lead_id: string;
  name: string;
  phone: string;
  lead_status: string;
  call_attempts: number;
  last_called_at?: string | null;
  latest_call_id?: string | null;
  latest_call_status?: string | null;
  latest_call_at?: string | null;
  is_live: boolean;
  skip_reason?: string | null;
  notes?: string | null;
}

export interface CampaignActivity {
  campaign_id: string;
  campaign_status: string;
  total_leads: number;
  leads_assigned?: number;
  leads_callable?: number;
  leads_skipped_dial?: number;
  lead_status_breakdown?: Record<string, number>;
  completed_calls: number;
  active_calls: CampaignActiveCallRow[];
  leads: CampaignLeadActivityRow[];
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
  agent_voice_preset: string | null;
  knowledge_document_id: string | null;
  product_project_id: string | null;
  catalog_knowledge_document_id: string | null;
  max_calls_per_day: number;
  max_retries: number;
  calls_per_minute: number;
  total_leads: number;
  leads_assigned?: number;
  leads_callable?: number;
  leads_skipped_dial?: number;
  lead_status_breakdown?: Record<string, number>;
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
  account_name?: string | null;
  account_email?: string | null;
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

export interface DashboardAppointmentItem {
  id: string;
  chat_project_id?: string | null;
  project_name: string;
  guest_name: string | null;
  guest_email: string | null;
  guest_phone: string | null;
  start_at: string | null;
  status: string;
  channel: string;
  direction?: string | null;
}

export interface WorkspaceAppointment {
  id: string;
  source: 'campaign' | 'chat' | 'calling';
  guest_name?: string | null;
  guest_email?: string | null;
  guest_phone?: string | null;
  guest_company?: string | null;
  start_at?: string | null;
  status: string;
  notes?: string | null;
  campaign_id?: string | null;
  campaign_name?: string | null;
  chat_project_id?: string | null;
  project_name?: string | null;
  call_id?: string | null;
  direction?: string | null;
  channel?: string | null;
}

export interface DashboardChatActivityItem {
  conversation_id: string;
  chat_project_id: string;
  project_name: string;
  status: string;
  channel: string;
  customer_label: string | null;
  customer_phone: string | null;
  last_message_preview: string | null;
  handoff_requested_at: string | null;
  last_message_at: string | null;
  pending_handoff: boolean;
}
