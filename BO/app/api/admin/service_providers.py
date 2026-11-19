"""Admin: external service providers (Twilio, OpenAI, etc.)."""
from typing import List, Optional, Tuple
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.admin_user import AdminUser
from app.models.feature_module_property import FeatureModuleProperty
from app.models.service_provider import ServiceProvider
from app.utils.admin_auth import require_permission

router = APIRouter()

# Canonical list: (slug, name, description, website_url, feature_keys from platform catalog)
SERVICE_PROVIDER_DEFAULTS: List[Tuple[str, str, str, str, List[str]]] = [
    (
        "twilio",
        "Twilio",
        "Voice, SMS, and phone numbers; Programmable Voice for outbound/inbound calls",
        "https://www.twilio.com",
        [
            "dedicated_phone_number",
            "outbound_calling",
            "inbound_calling",
            "ivr_mode",
            "call_recording",
            "campaigns",
            "follow_up_calls",
        ],
    ),
    (
        "openai",
        "OpenAI",
        "Realtime voice, chat completions, and model APIs used by the AI agent",
        "https://openai.com",
        [
            "ai_notes",
            "custom_voice_preset",
            "agent_marketing_pro",
            "agent_cold_caller",
            "agent_warm_outreach",
            "agent_consultant",
            "agent_sales_ace",
            "agent_executive",
            "agent_customer_support",
            "agent_ecommerce_order_taker",
            "embed_chat_widget",
            "embed_chat_widget",
            "chat_projects",
            "custom_agent_prompt",
        ],
    ),
    (
        "elevenlabs",
        "ElevenLabs",
        "Text-to-speech voices for AI phone calls (when VOICE_TTS_PROVIDER=elevenlabs)",
        "https://elevenlabs.io",
        [
            "elevenlabs_tts",
            "outbound_calling",
            "inbound_calling",
        ],
    ),
    (
        "stripe",
        "Stripe",
        "Payments and subscription billing",
        "https://stripe.com",
        [],
    ),
    (
        "google",
        "Google Cloud",
        "Google Sheets, Calendar, and Gmail OAuth integrations",
        "https://cloud.google.com",
        ["google_sheets", "google_calendar", "gmail", "ecommerce_orders"],
    ),
    (
        "meta",
        "Meta (WhatsApp)",
        "WhatsApp Business Platform / Cloud API",
        "https://developers.facebook.com",
        ["whatsapp"],
    ),
    (
        "pinecone",
        "Pinecone",
        "Vector database for knowledge-base retrieval",
        "https://www.pinecone.io",
        ["knowledge_base_calling", "knowledge_base_chat"],
    ),
    (
        "zoho",
        "Zoho",
        "Zoho CRM - OAuth2 sync of leads and contacts",
        "https://www.zoho.com/crm/",
        ["crm_zoho"],
    ),
    (
        "salesforce",
        "Salesforce",
        "Salesforce CRM - OAuth2 sync of leads and contacts",
        "https://www.salesforce.com",
        ["crm_salesforce"],
    ),
    (
        "hubspot",
        "HubSpot",
        "HubSpot CRM - OAuth2 sync of leads and contacts",
        "https://www.hubspot.com",
        ["crm_hubspot"],
    ),
    (
        "brevo",
        "Brevo",
        "Brevo (Sendinblue) - marketing contacts and CRM sync",
        "https://www.brevo.com",
        ["crm_brevo"],
    ),
    (
        "apollo",
        "Apollo.io",
        "Lead database import and enrichment",
        "https://www.apollo.io",
        ["crm_apollo"],
    ),
    (
        "sendgrid",
        "SendGrid",
        "Transactional and bulk email delivery (API)",
        "https://sendgrid.com",
        ["bulk_email"],
    ),
]


class ProviderCreate(BaseModel):
    slug: str
    name: str
    description: Optional[str] = None
    website_url: Optional[str] = None
    features_served: List[str] = Field(default_factory=list)
    sort_order: int = 0
    is_active: bool = True


class ProviderUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    website_url: Optional[str] = None
    features_served: Optional[List[str]] = None
    sort_order: Optional[int] = None
    is_active: Optional[bool] = None


def _out(p: ServiceProvider, props_by_key: Optional[dict] = None) -> dict:
    keys = list(p.features_served or [])
    features_display = []
    if props_by_key is not None:
        for k in keys:
            r = props_by_key.get(k)
            features_display.append(
                {
                    "feature_key": k,
                    "label": r.label if r else k,
                    "category": r.category if r else None,
                    "description": r.description if r else None,
                }
            )
    return {
        "id": str(p.id),
        "slug": p.slug,
        "name": p.name,
        "description": p.description,
        "website_url": p.website_url,
        "features_served": keys,
        "features_display": features_display,
        "sort_order": p.sort_order or 0,
        "is_active": p.is_active,
    }


def _load_props_by_key(db: Session, providers: List[ServiceProvider]) -> dict:
    all_keys = set()
    for p in providers:
        for k in p.features_served or []:
            all_keys.add(k)
    if not all_keys:
        return {}
    rows = db.query(FeatureModuleProperty).filter(FeatureModuleProperty.feature_key.in_(all_keys)).all()
    return {x.feature_key: x for x in rows}


@router.get("")
def list_providers(
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    rows = db.query(ServiceProvider).order_by(ServiceProvider.sort_order, ServiceProvider.name).all()
    props_by_key = _load_props_by_key(db, rows)
    return [_out(p, props_by_key) for p in rows]


@router.post("", status_code=201)
def create_provider(
    data: ProviderCreate,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    slug = data.slug.strip().lower().replace(" ", "-")
    if db.query(ServiceProvider).filter(ServiceProvider.slug == slug).first():
        raise HTTPException(status_code=400, detail="Slug already exists")
    p = ServiceProvider(
        slug=slug,
        name=data.name,
        description=data.description,
        website_url=data.website_url,
        features_served=data.features_served,
        sort_order=data.sort_order,
        is_active=data.is_active,
    )
    db.add(p)
    db.commit()
    db.refresh(p)
    return _out(p, _load_props_by_key(db, [p]))


@router.put("/{provider_id}")
def update_provider(
    provider_id: UUID,
    data: ProviderUpdate,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    p = db.query(ServiceProvider).filter(ServiceProvider.id == provider_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Not found")
    for k, v in data.model_dump(exclude_unset=True).items():
        setattr(p, k, v)
    db.commit()
    db.refresh(p)
    return _out(p, _load_props_by_key(db, [p]))


@router.delete("/{provider_id}")
def delete_provider(
    provider_id: UUID,
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    p = db.query(ServiceProvider).filter(ServiceProvider.id == provider_id).first()
    if not p:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(p)
    db.commit()
    return {"status": "ok"}


@router.post("/seed-defaults", response_model=dict)
def seed_defaults(
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    if db.query(ServiceProvider).count() > 0:
        return {"seeded": False}
    for i, (slug, name, desc, url, feats) in enumerate(SERVICE_PROVIDER_DEFAULTS):
        db.add(
            ServiceProvider(
                slug=slug,
                name=name,
                description=desc,
                website_url=url,
                features_served=feats,
                sort_order=i,
            )
        )
    db.commit()
    return {"seeded": True, "count": len(SERVICE_PROVIDER_DEFAULTS)}


@router.post("/seed-missing", response_model=dict)
def seed_missing_providers(
    admin: AdminUser = Depends(require_permission("tenants")),
    db: Session = Depends(get_db),
):
    """Insert missing provider rows and refresh metadata/features for known slugs (e.g. ElevenLabs)."""
    by_slug = {p.slug: p for p in db.query(ServiceProvider).all()}
    max_sort = db.query(func.max(ServiceProvider.sort_order)).scalar()
    next_order = (max_sort + 1) if max_sort is not None else 0
    added = 0
    updated = 0
    for slug, name, desc, url, feats in SERVICE_PROVIDER_DEFAULTS:
        existing = by_slug.get(slug)
        if existing:
            changed = False
            if (existing.name or "") != name:
                existing.name = name
                changed = True
            if desc and (existing.description or "") != desc:
                existing.description = desc
                changed = True
            if url and (existing.website_url or "") != url:
                existing.website_url = url
                changed = True
            merged = list(dict.fromkeys(list(existing.features_served or []) + list(feats or [])))
            if merged != list(existing.features_served or []):
                existing.features_served = merged
                changed = True
            if changed:
                updated += 1
            continue
        db.add(
            ServiceProvider(
                slug=slug,
                name=name,
                description=desc,
                website_url=url,
                features_served=feats,
                sort_order=next_order,
            )
        )
        next_order += 1
        added += 1
    db.commit()
    return {"added": added, "updated": updated, "total_defaults": len(SERVICE_PROVIDER_DEFAULTS)}
