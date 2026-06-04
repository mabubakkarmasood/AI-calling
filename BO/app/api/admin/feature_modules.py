"""Admin: feature module properties (per-feature pricing and defaults)."""
from typing import Any, List, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.feature_module_property import FeatureModuleProperty
from app.utils.admin_auth import require_permission

router = APIRouter()

# Mirrors frontend FEATURES_CATALOG for initial seed (category, key, label, description)
_SEED: List[tuple] = [
    ("Calling", "outbound_calling", "Outbound AI Calling", "AI places automated outbound calls to leads using a real voice agent", "per_call"),
    ("Calling", "inbound_calling", "Inbound AI Answering", "AI answers incoming calls on the assigned phone number", "per_minute"),
    ("Calling", "ivr_mode", "IVR Menu (Press 1 / 2 / 3…)", "Interactive voice response routing for inbound calls", "flat"),
    ("Calling", "call_recording", "Call Recording & Transcripts", "Record every call and generate full text transcripts automatically", "per_month"),
    ("Calling", "ai_notes", "AI Call Notes & Summaries", "Auto-generated call summaries with interest level scoring per call", "per_call"),
    ("Campaigns", "campaigns", "Campaign Engine", "Run automated multi-lead calling campaigns with scheduling and rate control", "flat"),
    ("Campaigns", "follow_up_calls", "Follow-Up Call Campaigns", "AI-powered follow-up campaigns for previously contacted leads", "flat"),
    ("Campaigns", "campaign_scheduling", "Campaign Scheduling", "Schedule campaigns by allowed days, time windows, and timezone", "flat"),
    ("Campaigns", "custom_agent_prompt", "Custom Agent Prompt per Campaign", "Override the default AI system prompt on a per-campaign basis", "flat"),
    ("Leads & Lists", "lead_management", "Lead Management", "Full contact management with status tracking, history, and filtering", "per_unit"),
    ("Leads & Lists", "lists", "Lead Lists & Segmentation", "Organize leads into named lists and segments", "flat"),
    ("Leads & Lists", "csv_import", "CSV / File Lead Import", "Bulk import leads from CSV or Excel files", "per_unit"),
    ("Leads & Lists", "lead_followup_page", "Lead Follow-Up Dashboard", "Dedicated follow-up management page for warm leads and email outreach", "flat"),
    ("Knowledge Base", "knowledge_base_calling", "Knowledge Base (Calling)", "Upload documents the AI references live during voice calls", "per_month"),
    ("Knowledge Base", "knowledge_base_chat", "Knowledge Base (Chat Support)", "Separate knowledge base documents for the embed chat widget", "per_month"),
    ("Google Integrations", "google_sheets", "Google Sheets Sync", "Import leads from and export call results to Google Sheets", "flat"),
    ("Google Integrations", "google_calendar", "Google Calendar Booking", "AI books meetings directly on the client's Google Calendar during calls", "flat"),
    ("Google Integrations", "gmail", "Gmail Send Integration", "AI sends meeting confirmation emails automatically via Gmail", "flat"),
    ("CRM Integrations", "crm_zoho", "Zoho CRM", "Two-way sync of leads and contacts with Zoho CRM (OAuth2)", "flat"),
    ("CRM Integrations", "crm_salesforce", "Salesforce CRM", "Two-way sync of leads and contacts with Salesforce (OAuth2)", "flat"),
    ("CRM Integrations", "crm_hubspot", "HubSpot CRM", "Two-way sync of leads and contacts with HubSpot (OAuth2)", "flat"),
    ("CRM Integrations", "crm_brevo", "Brevo (Email Marketing)", "Sync contacts with Brevo for email marketing campaigns", "flat"),
    ("CRM Integrations", "crm_apollo", "Apollo.io Lead Import", "Import and enrich leads from Apollo.io's database", "flat"),
    ("Messaging", "whatsapp", "WhatsApp Business Messaging", "AI sends WhatsApp text and product catalog messages to leads", "per_unit"),
    ("Messaging", "bulk_email", "Bulk Email Campaigns", "Send bulk personalised email campaigns to leads and lists", "per_unit"),
    ("E-commerce", "products_catalog", "Product Catalog", "Product inventory for AI and widgets. Limit is per product in catalog.", "flat"),
    ("E-commerce", "ecommerce_orders", "AI Order Taking", "AI takes orders on calls and logs to Google Sheets. Unlimited orders while enabled.", "flat"),
    ("Customer Support", "embed_chat_widget", "Embeddable Chat Widget", "AI chat bubble embeddable on the client's own website", "flat"),
    ("Customer Support", "customer_support_mode", "Customer Support AI Mode", "AI preset and prompt tuned for inbound customer support interactions", "flat"),
    ("Phone", "dedicated_phone_number", "Dedicated Phone Number", "Auto-provisioned dedicated Twilio phone number assigned on subscription", "flat"),
    ("Advanced", "custom_voice_preset", "Custom AI Voice Preset", "Choose from multiple AI voice personalities, tones, and speaking styles", "flat"),
    ("Advanced", "white_label", "White Label / Custom Branding", "Remove platform branding and use the client's own brand identity", "flat"),
]


class PropertyOut(BaseModel):
    id: str
    feature_key: str
    category: str
    label: str
    description: Optional[str]
    price_unit: str
    base_price_usd: float
    individual_price_usd: float
    data_limit_default: Optional[int]
    data_limit_unit: Optional[str]
    extra_metadata: Optional[dict]
    sort_order: int
    is_active: bool

    class Config:
        from_attributes = True


class PropertyUpdate(BaseModel):
    label: Optional[str] = None
    description: Optional[str] = None
    price_unit: Optional[str] = None
    base_price_usd: Optional[float] = None
    individual_price_usd: Optional[float] = None
    data_limit_default: Optional[int] = None
    data_limit_unit: Optional[str] = None
    extra_metadata: Optional[dict] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


def _row_to_out(p: FeatureModuleProperty) -> dict:
    return PropertyOut(
        id=str(p.id),
        feature_key=p.feature_key,
        category=p.category,
        label=p.label,
        description=p.description,
        price_unit=p.price_unit,
        base_price_usd=p.base_price_usd,
        individual_price_usd=p.individual_price_usd or 0,
        data_limit_default=p.data_limit_default,
        data_limit_unit=p.data_limit_unit,
        extra_metadata=p.extra_metadata,
        sort_order=p.sort_order or 0,
        is_active=p.is_active,
    ).model_dump()


@router.get("/properties", response_model=dict)
def list_properties(
    category: Optional[str] = None,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    q = db.query(FeatureModuleProperty)
    if category:
        q = q.filter(FeatureModuleProperty.category == category)
    rows = q.order_by(FeatureModuleProperty.category, FeatureModuleProperty.sort_order, FeatureModuleProperty.label).all()
    by_cat: dict[str, list] = {}
    for p in rows:
        by_cat.setdefault(p.category, []).append(_row_to_out(p))
    return {"by_category": by_cat, "categories": sorted(by_cat.keys())}


@router.put("/properties/{prop_id}", response_model=dict)
def update_property(
    prop_id: UUID,
    data: PropertyUpdate,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    p = db.query(FeatureModuleProperty).filter(FeatureModuleProperty.id == prop_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Property not found")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    db.refresh(p)
    return _row_to_out(p)


@router.post("/seed", response_model=dict)
def seed_properties(
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    """Insert default rows from catalog if table is empty."""
    if db.query(FeatureModuleProperty).count() > 0:
        return {"seeded": False, "message": "Already seeded"}
    for i, (cat, key, label, desc, unit) in enumerate(_SEED):
        db.add(
            FeatureModuleProperty(
                feature_key=key,
                category=cat,
                label=label,
                description=desc,
                price_unit=unit,
                base_price_usd=0,
                individual_price_usd=0,
                data_limit_default=None,
                data_limit_unit=None,
                sort_order=i,
                is_active=True,
            )
        )
    db.commit()
    return {"seeded": True, "count": len(_SEED)}
