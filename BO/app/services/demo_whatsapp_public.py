"""Public website demo - WhatsApp (embed-style welcome + full inbound chat)."""
from __future__ import annotations

import logging
import re
from typing import Any
from urllib.parse import quote
from uuid import UUID

import httpx
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.chat_project import ChatProject
from app.models.lead import Lead
from app.models.tenant import Tenant
from app.services.demo_public_config import (
    AGENT_SLUG_TO_PRESET,
    CHAT_ENABLED_AGENT_SLUGS,
    VOICE_DEMO_AGENT_SLUGS,
    chat_project_id_for_agent,
    demo_public_enabled,
    demo_tenant_uuid,
    resolve_chat_project,
)
from app.services.store_locale import store_country
from app.services.support_chat_service import load_project_products
from app.services.whatsapp_service import normalize_whatsapp_recipient
from app.services.whatsapp_template_utils import resolve_welcome_template

EMBED_WHATSAPP_PRODUCT_LIMIT = 5

logger = logging.getLogger(__name__)


def _agent_display_name(agent_slug: str) -> str:
    return " ".join(part.capitalize() for part in agent_slug.split("-"))


def _digits_only(phone: str) -> str:
    return re.sub(r"\D", "", phone or "")


def _fetch_meta_display_number(phone_number_id: str, access_token: str) -> str | None:
    if not phone_number_id or not access_token:
        return None
    try:
        url = f"https://graph.facebook.com/v18.0/{phone_number_id}"
        headers = {"Authorization": f"Bearer {access_token}"}
        with httpx.Client(timeout=12.0) as client:
            resp = client.get(url, headers=headers)
        if resp.status_code != 200:
            logger.warning("Demo WhatsApp Meta lookup failed: %s", resp.status_code)
            return None
        data = resp.json()
        raw = (data.get("display_phone_number") or "").strip()
        digits = _digits_only(raw)
        return digits or None
    except Exception as exc:
        logger.warning("Demo WhatsApp Meta lookup error: %s", exc)
        return None


def _chat_project_for_agent(db: Session, tenant_id: UUID, agent_slug: str) -> ChatProject | None:
    """Demo chat project for an agent slug (chat agents via env map, others via voice preset)."""
    if agent_slug in CHAT_ENABLED_AGENT_SLUGS:
        return resolve_chat_project(db, tenant_id, agent_slug)
    preset = AGENT_SLUG_TO_PRESET.get(agent_slug)
    if not preset:
        return None
    explicit = chat_project_id_for_agent(agent_slug)
    if explicit:
        project = (
            db.query(ChatProject)
            .filter(ChatProject.id == explicit, ChatProject.tenant_id == tenant_id)
            .first()
        )
        if project:
            return project
    return (
        db.query(ChatProject)
        .filter(
            ChatProject.tenant_id == tenant_id,
            ChatProject.agent_voice_preset == preset,
            ChatProject.status == "active",
        )
        .order_by(ChatProject.created_at.asc())
        .first()
    )


def _whatsapp_model_for_agent(
    db: Session,
    tenant: Tenant,
    agent_slug: str,
) -> Tenant | ChatProject | None:
    project = _chat_project_for_agent(db, tenant.id, agent_slug)
    if (
        project
        and project.whatsapp_phone_number_id
        and project.whatsapp_access_token_encrypted
    ):
        return project
    if tenant.whatsapp_phone_number_id and tenant.whatsapp_access_token_encrypted:
        return tenant
    return None


def _resolve_demo_whatsapp_target(
    db: Session,
    tenant: Tenant,
    agent_slug: str,
) -> tuple[Tenant | ChatProject, ChatProject | None, str | None]:
    """Return (wa_model, chat_project, catalog_id)."""
    chat_project: ChatProject | None = _chat_project_for_agent(db, tenant.id, agent_slug)
    if (
        chat_project
        and chat_project.whatsapp_phone_number_id
        and chat_project.whatsapp_access_token_encrypted
    ):
        catalog_uuid = (
            chat_project.product_project_id
            if chat_project.use_products_enabled and chat_project.product_project_id
            else None
        )
        return chat_project, chat_project, str(catalog_uuid) if catalog_uuid else None

    if tenant.whatsapp_phone_number_id and tenant.whatsapp_access_token_encrypted:
        return tenant, chat_project, None

    model = _whatsapp_model_for_agent(db, tenant, agent_slug)
    if model:
        if isinstance(model, ChatProject):
            catalog_id = (
                str(model.product_project_id)
                if model.use_products_enabled and model.product_project_id
                else None
            )
            return model, model, catalog_id
        return model, chat_project, None

    raise ValueError("WhatsApp is not configured for the demo account")


def demo_whatsapp_available(db: Session) -> bool:
    if not demo_public_enabled():
        return False
    try:
        tid = demo_tenant_uuid()
    except ValueError:
        return False
    tenant = db.query(Tenant).filter(Tenant.id == tid).first()
    if not tenant:
        return False
    if tenant.whatsapp_phone_number_id and tenant.whatsapp_access_token_encrypted:
        return True
    return (
        db.query(ChatProject)
        .filter(
            ChatProject.tenant_id == tid,
            ChatProject.whatsapp_phone_number_id.isnot(None),
            ChatProject.whatsapp_access_token_encrypted.isnot(None),
        )
        .first()
        is not None
    )


async def start_demo_whatsapp_conversation(
    db: Session,
    agent_slug: str,
    phone_e164: str,
) -> dict[str, Any]:
    """Same outbound path as embed WhatsApp: template/welcome, then user replies on WhatsApp."""
    if not demo_public_enabled():
        raise ValueError("Demo is disabled")
    if agent_slug not in CHAT_ENABLED_AGENT_SLUGS:
        raise ValueError(
            "WhatsApp demo is only available for Customer Support and Ecommerce Order Taker."
        )

    tid = demo_tenant_uuid()
    tenant = db.query(Tenant).filter(Tenant.id == tid).first()
    if not tenant:
        raise ValueError("Demo tenant not found")

    wa_model, chat_project, catalog_id = _resolve_demo_whatsapp_target(db, tenant, agent_slug)

    if isinstance(wa_model, ChatProject):
        phone_number_id = wa_model.whatsapp_phone_number_id
        access_token = wa_model.whatsapp_access_token_encrypted
        agent_label = _agent_display_name(agent_slug)
        display_name = wa_model.company_name or tenant.name or "Advancall Demo"
        display_name = f"{display_name} ({agent_label})"
    else:
        phone_number_id = tenant.whatsapp_phone_number_id
        access_token = tenant.whatsapp_access_token_encrypted
        display_name = f"{tenant.name or 'Advancall Demo'} ({_agent_display_name(agent_slug)})"

    if not phone_number_id or not access_token:
        raise ValueError("WhatsApp is not configured for the demo account")

    country = store_country(tenant)
    phone = normalize_whatsapp_recipient(phone_e164, country)
    if not phone:
        raise ValueError("Enter a valid WhatsApp number.")

    settings = get_settings()
    template_name, template_language = resolve_welcome_template(wa_model, settings)

    from app.services.whatsapp_service import WhatsAppService

    wa = WhatsAppService(
        phone_number_id=phone_number_id,
        access_token=access_token,
        default_country=country,
    )

    try:
        if template_name:
            body_params = None if template_name == "hello_world" else [display_name]
            send_result = await wa.send_template_message(
                to=phone,
                template_name=template_name,
                language_code=template_language,
                body_parameters=body_params,
            )
            wamid = (send_result.get("messages") or [{}])[0].get("id", "")
            logger.info(
                "demo whatsapp template sent to=%s agent=%s template=%s wamid=%s",
                phone,
                agent_slug,
                template_name,
                wamid or "?",
            )
            msg_count = 1
        else:
            product_dicts = (
                load_project_products(db, UUID(catalog_id), limit=EMBED_WHATSAPP_PRODUCT_LIMIT)
                if catalog_id
                else []
            )
            await wa.send_welcome_message(
                to=phone,
                tenant_name=display_name,
                products=product_dicts,
            )
            msg_count = 1 + len(product_dicts) + (1 if product_dicts else 0)

        try:
            from app.services.usage_service import UsageService

            UsageService(db).increment_feature_usage_json(tid, "whatsapp", msg_count)
        except Exception as ue:
            logger.warning("demo whatsapp usage increment failed: %s", ue)

        lead = (
            db.query(Lead)
            .filter(Lead.tenant_id == tid, Lead.phone == phone_e164)
            .first()
        )
        if not lead:
            lead = Lead(
                tenant_id=tid,
                name="Website demo visitor",
                phone=phone_e164,
                integration_source="website_demo_whatsapp",
                status="new",
                notes=f"WhatsApp demo agent={agent_slug}",
            )
            db.add(lead)
            db.commit()

        return {
            "status": "sent",
            "agent_id": agent_slug,
            "template_used": bool(template_name),
            "message": (
                "Welcome message sent to your WhatsApp. Reply there to chat - "
                "you can send text, product photos, and voice notes like in production."
            ),
        }
    except Exception as e:
        logger.error("Demo WhatsApp send failed: %s", e, exc_info=True)
        err = str(e)
        if any(code in err for code in ("131047", "132015", "132016", "131026", "131030")):
            raise ValueError(
                "WhatsApp rejected the outbound message. Use an approved welcome template "
                "on the demo tenant (same as embed chat WhatsApp settings)."
            ) from e
        if "132001" in err or "Template name does not exist" in err:
            raise ValueError(
                "WhatsApp template not found. Check welcome template name and language on the demo tenant."
            ) from e
        raise ValueError("Could not send WhatsApp message. Please try again later.") from e


def build_demo_whatsapp_link(db: Session, agent_slug: str) -> dict[str, Any]:
    if not demo_public_enabled():
        raise ValueError("Demo is disabled")
    if agent_slug not in CHAT_ENABLED_AGENT_SLUGS:
        raise ValueError(
            "WhatsApp demo is only available for Customer Support and Ecommerce Order Taker."
        )

    settings = get_settings()
    override_digits = _digits_only(settings.DEMO_WHATSAPP_NUMBER)
    display_digits = override_digits
    phone_display = ""

    tid = demo_tenant_uuid()
    tenant = db.query(Tenant).filter(Tenant.id == tid).first()
    if not tenant:
        raise ValueError("Demo tenant not found")

    if not display_digits:
        model = _whatsapp_model_for_agent(db, tenant, agent_slug)
        if not model:
            raise ValueError("WhatsApp is not configured for the demo account")
        display_digits = _fetch_meta_display_number(
            model.whatsapp_phone_number_id or "",
            model.whatsapp_access_token_encrypted or "",
        ) or ""
        if display_digits and len(display_digits) <= 15:
            phone_display = f"+{display_digits}"

    if not display_digits:
        raise ValueError("Could not resolve demo WhatsApp number")

    name = _agent_display_name(agent_slug)
    preset_hint = ""
    preset = AGENT_SLUG_TO_PRESET.get(agent_slug)
    if preset:
        preset_hint = f" (agent:{agent_slug})"

    message = (
        f"Hi Advancall! I am on the website live demo and want to try {name}{preset_hint}."
    )
    url = f"https://wa.me/{display_digits}?text={quote(message)}"
    if not phone_display:
        phone_display = f"+{display_digits}"

    return {
        "url": url,
        "phone_display": phone_display,
        "agent_id": agent_slug,
        "prefill_message": message,
    }
