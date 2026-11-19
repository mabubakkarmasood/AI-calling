import uuid
from datetime import datetime
from sqlalchemy import Column, String, DateTime, Text, Boolean, ForeignKey, Integer, text
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import relationship
from app.database import Base


class Tenant(Base):
    __tablename__ = "tenants"

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String(255), nullable=False)
    domain = Column(String(255), unique=True, nullable=True)
    subscription_plan = Column(String(50), default="free")
    twilio_phone_number_sid = Column(String(255), nullable=True)  # Twilio Phone Number SID (PNxxxxxx)
    outbound_phone_number = Column(String(50), nullable=True)  # The actual phone number e.g. +1234567890
    # Optional per-tenant Twilio (enterprise: multiple accounts for scale)
    twilio_account_sid = Column(String(255), nullable=True)
    twilio_auth_token_encrypted = Column(Text, nullable=True)
    google_credentials_encrypted = Column(Text, nullable=True)
    google_client_id = Column(String(500), nullable=True)  # Tenant's own Google OAuth Client ID (optional)
    google_client_secret_encrypted = Column(Text, nullable=True)  # Tenant's own Google OAuth Client Secret (encrypted)
    google_sheet_id = Column(String(255), nullable=True)  # Leads import sheet
    google_sheet_name = Column(String(255), default="Leads")
    google_sheet_calls_id = Column(String(255), nullable=True)  # Call outcomes (AI notes, summary, transcript)
    google_sheet_calls_name = Column(String(255), default="Call Outcomes")
    google_sheet_orders_id = Column(String(255), nullable=True)  # Ecommerce orders (product, quantity, price, etc.)
    google_sheet_orders_name = Column(String(255), default="Orders")
    # CRM integrations (each stores encrypted credentials/tokens)
    zoho_credentials_encrypted = Column(Text, nullable=True)
    zoho_client_id = Column(String(500), nullable=True)  # Tenant's own Zoho OAuth Client ID (optional)
    zoho_client_secret_encrypted = Column(Text, nullable=True)  # Tenant's own Zoho OAuth Client Secret (encrypted)
    salesforce_credentials_encrypted = Column(Text, nullable=True)
    salesforce_client_id = Column(String(500), nullable=True)  # Tenant's own Salesforce OAuth Client ID (optional)
    salesforce_client_secret_encrypted = Column(Text, nullable=True)  # Tenant's own Salesforce OAuth Client Secret (encrypted)
    hubspot_credentials_encrypted = Column(Text, nullable=True)
    hubspot_client_id = Column(String(500), nullable=True)  # Tenant's own HubSpot OAuth Client ID (optional)
    hubspot_client_secret_encrypted = Column(Text, nullable=True)  # Tenant's own HubSpot OAuth Client Secret (encrypted)
    brevo_api_key_encrypted = Column(Text, nullable=True)
    apollo_api_key_encrypted = Column(Text, nullable=True)
    # Bulk email: provider + credentials (enterprises use their own SMTP/SendGrid/Brevo)
    email_provider = Column(String(20), nullable=True)  # gmail, smtp, sendgrid, brevo
    sending_email = Column(String(255), nullable=True)  # From address (required for all providers)
    smtp_host = Column(String(255), nullable=True)
    smtp_port = Column(Integer, nullable=True)
    smtp_user = Column(String(255), nullable=True)
    smtp_password_encrypted = Column(Text, nullable=True)
    smtp_security = Column(String(20), nullable=True, default="auto")  # auto, ssl, starttls, none
    sendgrid_api_key_encrypted = Column(Text, nullable=True)
    agent_system_prompt = Column(Text, nullable=True)
    agent_voice_preset = Column(String(50), nullable=True, default="marketing_pro")  # Preset ID from agent_voices
    agent_name = Column(String(100), nullable=True)  # Name AI says when calling: "Hi, this is [agent_name] from [company]"
    # Customer Support embed widget settings
    embed_enabled = Column(Boolean, default=False)  # Toggle chat support on/off (works alongside calling)
    embed_color = Column(String(20), nullable=True)  # e.g. #6366f1
    embed_template = Column(String(50), nullable=True)  # template_1, template_2, etc.
    embed_agent_name = Column(String(100), nullable=True)  # Name shown in embed chat header
    embed_avatar = Column(String(50), nullable=True, default="robot_wave")
    company_description = Column(Text, nullable=True)
    # Signup / billing contact (not Twilio outbound - see outbound_phone_number)
    contact_phone = Column(String(50), nullable=True)
    billing_address_line1 = Column(String(500), nullable=True)
    billing_address_city = Column(String(120), nullable=True)
    billing_address_state = Column(String(120), nullable=True)
    billing_address_postal_code = Column(String(32), nullable=True)
    billing_address_country = Column(String(2), nullable=True)  # ISO 3166-1 alpha-2
    product_display_country = Column(String(2), nullable=True, default="US")  # Catalog price display region
    # Store locale. NULL means "use the deployment default" (DEFAULT_STORE_* settings).
    store_currency = Column(String(3), nullable=True)  # ISO 4217, e.g. PKR, AED, USD
    store_timezone = Column(String(64), nullable=True)  # IANA name, e.g. Asia/Karachi
    store_language = Column(String(16), nullable=True)  # Reply language, e.g. en, ur_roman
    # WhatsApp Business API
    whatsapp_phone_number_id = Column(String(255), nullable=True)
    whatsapp_access_token_encrypted = Column(Text, nullable=True)
    whatsapp_business_account_id = Column(String(255), nullable=True)
    whatsapp_enabled = Column(Boolean, default=False)
    whatsapp_welcome_template_name = Column(String(128), nullable=True)
    whatsapp_welcome_template_language = Column(String(10), nullable=True)
    # Inbound calling config
    inbound_enabled = Column(Boolean, default=False)
    inbound_mode = Column(String(20), default="straight_ai")  # "straight_ai" or "ivr"
    inbound_greeting = Column(Text, nullable=True)  # Custom greeting text for the AI
    inbound_prompt = Column(Text, nullable=True)  # Custom system prompt override for inbound AI
    inbound_ivr_options = Column(JSONB, nullable=True)  # [{"digit":"1","label":"Sales","prompt_type":"sales"},...]
    inbound_after_hours_message = Column(Text, nullable=True)
    inbound_live_transfer_enabled = Column(Boolean, default=False)
    inbound_live_transfer_number = Column(String(50), nullable=True)
    inbound_live_transfer_label = Column(String(120), nullable=True)
    is_active = Column(Boolean, default=True)
    stripe_customer_id = Column(String(255), nullable=True)
    stripe_subscription_id = Column(String(255), nullable=True)
    # Frozen entitlements at purchase time; admin plan edits do not affect existing subscribers
    subscription_entitlement_id = Column(UUID(as_uuid=True), nullable=True, index=True)
    subscription_plan_snapshot = Column(JSONB, nullable=True)
    # One-time add-on credits per feature_key (never expire); chat tokens also use tenant_chat_token_pools.addon_balance
    addon_credits = Column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    # Copy of FeatureModuleProperty rates at last plan apply / last recorded payment (usage log economics)
    feature_module_rates_snapshot = Column(JSONB, nullable=True)
    feature_module_rates_captured_at = Column(DateTime, nullable=True)
    # Auto-provisioned phone number (assigned on subscription)
    auto_provisioned_phone_number_id = Column(
        UUID(as_uuid=True),
        ForeignKey(
            "phone_numbers.id",
            name="fk_tenants_auto_provisioned_phone_number",
            ondelete="SET NULL",
            use_alter=True,
        ),
        nullable=True,
    )
    phone_number_status = Column(String(50), nullable=True, default="pending")  # pending, active, released
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    users = relationship("User", back_populates="tenant", cascade="all, delete-orphan")
    leads = relationship("Lead", back_populates="tenant", cascade="all, delete-orphan")
    campaigns = relationship("Campaign", back_populates="tenant", cascade="all, delete-orphan")
    calls = relationship("Call", back_populates="tenant", cascade="all, delete-orphan")
    documents = relationship("Document", back_populates="tenant", cascade="all, delete-orphan")
    lists = relationship("List", back_populates="tenant", cascade="all, delete-orphan")
    auto_provisioned_phone_number = relationship("PhoneNumber", foreign_keys=[auto_provisioned_phone_number_id], uselist=False)
    products = relationship("Product", back_populates="tenant", cascade="all, delete-orphan")
    chat_projects = relationship("ChatProject", back_populates="tenant", cascade="all, delete-orphan")
    product_projects = relationship("ProductProject", back_populates="tenant", cascade="all, delete-orphan")
