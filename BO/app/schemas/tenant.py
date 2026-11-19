from pydantic import BaseModel
from typing import Any, Dict, List, Optional
from uuid import UUID
from datetime import datetime


class TenantResponse(BaseModel):
    id: UUID
    name: str
    domain: Optional[str] = None
    subscription_plan: str
    is_active: bool
    google_sheet_id: Optional[str] = None
    google_sheet_name: Optional[str] = None
    google_sheet_calls_id: Optional[str] = None
    google_sheet_calls_name: Optional[str] = None
    google_sheet_orders_id: Optional[str] = None
    google_sheet_orders_name: Optional[str] = None
    embed_enabled: Optional[bool] = None
    embed_color: Optional[str] = None
    embed_template: Optional[str] = None
    embed_agent_name: Optional[str] = None
    embed_avatar: Optional[str] = None
    company_description: Optional[str] = None
    contact_phone: Optional[str] = None
    billing_address_line1: Optional[str] = None
    billing_address_city: Optional[str] = None
    billing_address_state: Optional[str] = None
    billing_address_postal_code: Optional[str] = None
    billing_address_country: Optional[str] = None
    product_display_country: Optional[str] = None
    store_currency: Optional[str] = None
    store_timezone: Optional[str] = None
    store_language: Optional[str] = None
    agent_voice_preset: Optional[str] = None
    agent_system_prompt: Optional[str] = None
    agent_name: Optional[str] = None
    email_provider: Optional[str] = None  # gmail, smtp, sendgrid, brevo
    sending_email: Optional[str] = None  # Email address to send bulk emails from
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_user: Optional[str] = None
    smtp_security: Optional[str] = None  # auto, ssl, starttls, none
    smtp_password_configured: bool = False
    sendgrid_api_key_configured: bool = False
    outbound_phone_number: Optional[str] = None
    phone_number_status: Optional[str] = None  # pending, active, releasing, none
    created_at: datetime
    subscription_entitlement_id: Optional[UUID] = None
    subscription_plan_snapshot: Optional[Dict[str, Any]] = None
    feature_module_rates_snapshot: Optional[Dict[str, Any]] = None
    feature_module_rates_captured_at: Optional[datetime] = None

    class Config:
        from_attributes = True


class TenantUpdate(BaseModel):
    name: Optional[str] = None
    domain: Optional[str] = None
    company_description: Optional[str] = None
    contact_phone: Optional[str] = None
    billing_address_line1: Optional[str] = None
    billing_address_city: Optional[str] = None
    billing_address_state: Optional[str] = None
    billing_address_postal_code: Optional[str] = None
    billing_address_country: Optional[str] = None
    product_display_country: Optional[str] = None
    store_currency: Optional[str] = None
    store_timezone: Optional[str] = None
    store_language: Optional[str] = None
    google_sheet_id: Optional[str] = None
    google_sheet_name: Optional[str] = None
    google_sheet_calls_id: Optional[str] = None
    google_sheet_calls_name: Optional[str] = None
    google_sheet_orders_id: Optional[str] = None
    google_sheet_orders_name: Optional[str] = None
    embed_enabled: Optional[bool] = None
    embed_color: Optional[str] = None
    embed_template: Optional[str] = None
    embed_agent_name: Optional[str] = None
    embed_avatar: Optional[str] = None
    google_client_id: Optional[str] = None  # Customer's own Google OAuth Client ID
    google_client_secret: Optional[str] = None  # Customer's own Google OAuth Client Secret
    zoho_client_id: Optional[str] = None  # Customer's own Zoho OAuth Client ID
    zoho_client_secret: Optional[str] = None  # Customer's own Zoho OAuth Client Secret
    salesforce_client_id: Optional[str] = None  # Customer's own Salesforce OAuth Client ID
    salesforce_client_secret: Optional[str] = None  # Customer's own Salesforce OAuth Client Secret
    hubspot_client_id: Optional[str] = None  # Customer's own HubSpot OAuth Client ID
    hubspot_client_secret: Optional[str] = None  # Customer's own HubSpot OAuth Client Secret
    agent_system_prompt: Optional[str] = None
    agent_voice_preset: Optional[str] = None  # Preset ID: marketing_pro, cold_caller, warm_outreach, etc.
    agent_name: Optional[str] = None  # Name AI says when calling: "Hi, this is [agent_name] from [company]"
    email_provider: Optional[str] = None  # gmail, smtp, sendgrid, brevo
    sending_email: Optional[str] = None  # Email address to send bulk emails from
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_user: Optional[str] = None
    smtp_security: Optional[str] = None
    smtp_password: Optional[str] = None
    sendgrid_api_key: Optional[str] = None
