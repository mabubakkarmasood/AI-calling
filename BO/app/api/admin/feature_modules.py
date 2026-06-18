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
from app.utils.voice_billing_rules import normalize_voice_billing_rules_dict

router = APIRouter()

_DEFAULT_VOICE_BILLING_RULES = {"min_billable_sec": 60, "billing_block_sec": 60}


def _is_agent_feature_key(key: str) -> bool:
    return key.startswith("agent_")


def _agent_token_extra_metadata(
    feature_key: str,
    *,
    price_usd: float = 0,
    data_limit: Optional[int] = 100000,
) -> dict[str, Any]:
    """Per-token-only billing for AI agent modules."""
    return {
        "allowed_price_units": ["per_unit"],
        "default_billing_unit": "per_unit",
        "billing_options": [
            {
                "id": f"{feature_key}:per_unit",
                "unit": "per_unit",
                "label": "Per token",
                "price_usd": price_usd,
                "data_limit": data_limit,
                "data_limit_unit": "tokens",
                "enabled": True,
            }
        ],
    }


def _normalize_agent_row(existing_row: FeatureModuleProperty) -> bool:
    """Force agent modules to per-token pricing only; returns True if row changed."""
    if not _is_agent_feature_key(existing_row.feature_key):
        return False
    changed = False
    if existing_row.price_unit != "per_unit":
        existing_row.price_unit = "per_unit"
        changed = True
    if existing_row.data_limit_unit != "tokens":
        existing_row.data_limit_unit = "tokens"
        changed = True
    if existing_row.data_limit_default is None:
        existing_row.data_limit_default = 100000
        changed = True
    em = existing_row.extra_metadata if isinstance(existing_row.extra_metadata, dict) else {}
    target = _agent_token_extra_metadata(
        existing_row.feature_key,
        price_usd=float(existing_row.base_price_usd or 0),
        data_limit=existing_row.data_limit_default,
    )
    merged = {**em, **target}
    if existing_row.extra_metadata != merged:
        existing_row.extra_metadata = merged
        changed = True
    return changed

# Mirrors frontend FEATURES_CATALOG for initial seed (category, key, label, description)
_SEED: List[tuple] = [
    ("Calling", "outbound_calling", "Outbound AI Calling", "AI places automated outbound calls to leads using a real voice agent", "per_call"),
    ("Calling", "inbound_calling", "Inbound AI Answering", "AI answers incoming calls on the assigned phone number", "per_minute"),
    ("Calling", "ivr_mode", "IVR Menu (Press 1 / 2 / 3…)", "Interactive voice response routing for inbound calls", "flat"),
    ("Calling", "call_recording", "Call Recording & Transcripts", "Record every call and generate full text transcripts automatically", "per_month"),
    ("Calling", "ai_notes", "AI Call Notes & Summaries", "Auto-generated call summaries with interest level scoring per call", "per_call"),
    ("Campaigns", "campaigns", "Campaign Engine", "Run automated multi-lead calling campaigns with scheduling and rate control", "flat"),
    ("Campaigns", "follow_up_calls", "Follow-Up Call Campaigns", "Follow-up outbound calls from the Lead Follow-Up board or follow-up campaigns", "flat"),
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
    ("Phone", "dedicated_phone_number", "Dedicated Phone Number", "Auto-provisioned dedicated Twilio phone number assigned on subscription (monthly Twilio number fee)", "per_month"),
    ("AI Agents", "agent_marketing_pro", "Marketing Pro Agent", "Fast, intelligent B2B marketing voice agent (OpenAI voice: shimmer)", "per_unit"),
    ("AI Agents", "agent_cold_caller", "Cold Caller Agent", "Confident, direct cold-calling voice agent (OpenAI voice: echo)", "per_unit"),
    ("AI Agents", "agent_warm_outreach", "Warm Outreach Agent", "Friendly follow-up and warm-lead voice agent (OpenAI voice: coral)", "per_unit"),
    ("AI Agents", "agent_consultant", "Consultant Agent", "Authoritative consultant voice for complex sales (OpenAI voice: echo)", "per_unit"),
    ("AI Agents", "agent_sales_ace", "Sales Ace Agent", "Energetic, persuasive top-performer voice agent (OpenAI voice: coral)", "per_unit"),
    ("AI Agents", "agent_executive", "Executive Brief Agent", "Polished C-level briefing voice agent (OpenAI voice: sage)", "per_unit"),
    ("AI Agents", "agent_customer_support", "Customer Support Agent", "Patient support voice agent for chat and inbound (OpenAI voice: coral)", "per_unit"),
    ("AI Agents", "agent_ecommerce_order_taker", "Ecommerce Order Taker Agent", "Product-focused order-taking voice agent (OpenAI voice: shimmer)", "per_unit"),
    ("Advanced", "custom_voice_preset", "All AI Agents (Legacy bundle)", "Legacy: grants all voice presets — prefer individual AI Agent modules", "flat"),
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
    payload = data.model_dump(exclude_unset=True)
    if "extra_metadata" in payload and isinstance(payload["extra_metadata"], dict):
        em = dict(payload["extra_metadata"])
        if "voice_billing_rules" in em:
            em["voice_billing_rules"] = normalize_voice_billing_rules_dict(em.get("voice_billing_rules"))
        payload["extra_metadata"] = em
    for k, v in payload.items():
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
        extra = None
        if key in ("outbound_calling", "inbound_calling"):
            extra = {"voice_billing_rules": dict(_DEFAULT_VOICE_BILLING_RULES)}
        limit_unit = "tokens" if _is_agent_feature_key(key) else None
        limit_default = 100000 if _is_agent_feature_key(key) else None
        if _is_agent_feature_key(key):
            extra = _agent_token_extra_metadata(key)
        db.add(
            FeatureModuleProperty(
                feature_key=key,
                category=cat,
                label=label,
                description=desc,
                price_unit=unit,
                base_price_usd=0,
                individual_price_usd=0,
                data_limit_default=limit_default,
                data_limit_unit=limit_unit,
                extra_metadata=extra,
                sort_order=i,
                is_active=True,
            )
        )
    db.commit()
    return {"seeded": True, "count": len(_SEED)}


@router.post("/seed-missing", response_model=dict)
def seed_missing_properties(
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    """Insert catalog rows that are not yet in feature_module_properties; refresh labels on existing rows."""
    rows_by_key = {
        p.feature_key: p
        for p in db.query(FeatureModuleProperty).all()
    }
    added = 0
    updated = 0
    max_sort = db.query(FeatureModuleProperty.sort_order).order_by(FeatureModuleProperty.sort_order.desc()).first()
    sort_base = int(max_sort[0] if max_sort and max_sort[0] is not None else len(_SEED))
    for i, (cat, key, label, desc, unit) in enumerate(_SEED):
        existing_row = rows_by_key.get(key)
        if existing_row:
            changed = False
            if existing_row.label != label:
                existing_row.label = label
                changed = True
            if (existing_row.description or "") != (desc or ""):
                existing_row.description = desc
                changed = True
            if existing_row.category != cat:
                existing_row.category = cat
                changed = True
            if _normalize_agent_row(existing_row):
                changed = True
            if changed:
                updated += 1
            continue
        extra = None
        if key in ("outbound_calling", "inbound_calling"):
            extra = {"voice_billing_rules": dict(_DEFAULT_VOICE_BILLING_RULES)}
        limit_unit = "tokens" if _is_agent_feature_key(key) else None
        limit_default = 100000 if _is_agent_feature_key(key) else None
        if _is_agent_feature_key(key):
            extra = _agent_token_extra_metadata(key)
        db.add(
            FeatureModuleProperty(
                feature_key=key,
                category=cat,
                label=label,
                description=desc,
                price_unit=unit,
                base_price_usd=0,
                individual_price_usd=0,
                data_limit_default=limit_default,
                data_limit_unit=limit_unit,
                extra_metadata=extra,
                sort_order=sort_base + added + 1,
                is_active=True,
            )
        )
        added += 1
    db.commit()
    parts = []
    if added:
        parts.append(f"added {added}")
    if updated:
        parts.append(f"updated {updated}")
    message = ", ".join(parts) if parts else "Catalog is up to date"
    return {"seeded": added > 0 or updated > 0, "added": added, "updated": updated, "message": message}
