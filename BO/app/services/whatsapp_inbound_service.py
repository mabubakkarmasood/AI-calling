"""Process inbound WhatsApp messages and send AI + product replies."""
from __future__ import annotations

import logging
from typing import Optional, Any

from sqlalchemy.orm import Session

from app.models.chat_project import ChatProject
from app.models.tenant import Tenant
from app.services.whatsapp_service import WhatsAppService
from app.services.whatsapp_webhook_parser import extract_inbound_messages, extract_inbound_text_messages

__all__ = [
    "extract_inbound_messages",
    "extract_inbound_text_messages",
    "find_whatsapp_context",
    "process_inbound_message",
]

logger = logging.getLogger(__name__)

_IMAGE_ONLY_PLACEHOLDER = "The customer shared a product photo without a caption."
_AUDIO_FAIL_REPLY = (
    "I couldn't understand that voice note. Please try again or type your message."
)
_MEDIA_DISABLED_REPLY = "This message type isn't enabled for this chat line yet. Please send text."


def find_whatsapp_context(
    db: Session, phone_number_id: str
) -> tuple[Optional[ChatProject], Optional[Tenant], str, str]:
    """Return (project, tenant, phone_number_id, access_token). Project preferred over tenant."""
    project = (
        db.query(ChatProject)
        .filter(
            ChatProject.whatsapp_phone_number_id == phone_number_id,
            ChatProject.whatsapp_enabled == True,
        )
        .first()
    )
    if project:
        token = project.whatsapp_access_token_encrypted
        if project.whatsapp_phone_number_id and token:
            tenant = db.query(Tenant).filter(Tenant.id == project.tenant_id).first()
            return project, tenant, project.whatsapp_phone_number_id, token

    tenant = (
        db.query(Tenant)
        .filter(
            Tenant.whatsapp_phone_number_id == phone_number_id,
            Tenant.whatsapp_enabled == True,
        )
        .first()
    )
    if tenant and tenant.whatsapp_phone_number_id and tenant.whatsapp_access_token_encrypted:
        return None, tenant, tenant.whatsapp_phone_number_id, tenant.whatsapp_access_token_encrypted

    return None, None, "", ""


def _previous_customer_message(
    db: Session,
    *,
    tenant_id,
    project_id,
    customer_phone: str,
) -> str:
    """Last saved customer message in this WhatsApp thread (for voice follow-ups)."""
    from app.models.chat_conversation import ChatConversation, ChatMessage

    conv = (
        db.query(ChatConversation)
        .filter(
            ChatConversation.tenant_id == tenant_id,
            ChatConversation.chat_project_id == project_id,
            ChatConversation.customer_phone == customer_phone,
            ChatConversation.channel == "whatsapp",
        )
        .order_by(ChatConversation.updated_at.desc())
        .first()
    )
    if not conv:
        return ""
    row = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.conversation_id == conv.id,
            ChatMessage.sender_type == "customer",
        )
        .order_by(ChatMessage.created_at.desc())
        .first()
    )
    return (row.body or "").strip() if row else ""


async def _resolve_inbound_body(
    *,
    db: Session,
    project: ChatProject,
    access_token: str,
    media_type: str,
    media_id: str,
    body: str,
    previous_customer_text: str = "",
    store_language: str = "",
) -> tuple[str, str | None, str | None, bool, dict[str, Any] | None]:
    """Returns (message_text, whatsapp_media_context, inbound_media_type, media_catalog_search, media_metadata)."""
    from app.services.whatsapp_media_service import (
        analyze_whatsapp_image,
        audio_transcript_suggests_catalog_search,
        build_whatsapp_audio_search_message,
        build_whatsapp_image_search_message,
        distill_product_name_from_description,
        download_whatsapp_media,
        format_whatsapp_media_context,
        normalize_whatsapp_transcript,
        project_allows_whatsapp_media,
        transcribe_whatsapp_audio,
        vision_image_suggests_catalog_search,
        assemble_image_catalog_search_query,
        refine_image_catalog_search_query,
        _load_catalog_vocab,
        _load_catalog_brands,
    )

    mt = (media_type or "text").strip().lower()
    if mt == "text":
        return body, None, None, False, None

    if not project_allows_whatsapp_media(project, mt):
        raise ValueError("media_disabled")

    catalog_linked = bool(project.use_products_enabled and project.product_project_id)
    catalog_id = project.product_project_id if catalog_linked else None

    if mt == "audio":
        if not media_id:
            raise ValueError("missing_media_id")
        audio_bytes, mime = await download_whatsapp_media(access_token, media_id)
        raw_text = transcribe_whatsapp_audio(
            audio_bytes, mime_type=mime, language=store_language,
        )
        use_catalog_search = audio_transcript_suggests_catalog_search(
            raw_text,
            catalog_linked=catalog_linked,
            previous_customer_text=previous_customer_text,
            db=db,
            catalog_id=catalog_id,
        )
        if use_catalog_search:
            message_text = build_whatsapp_audio_search_message(
                raw_text,
                previous_customer_text=previous_customer_text,
                db=db,
                catalog_id=catalog_id,
            )
            logger.info(
                "WhatsApp audio -> catalog search query project=%s raw=%r search=%r",
                project.id,
                raw_text[:80],
                message_text[:160],
            )
        else:
            message_text = normalize_whatsapp_transcript(raw_text) or raw_text
            logger.info(
                "WhatsApp audio -> support/text path project=%s preview=%r",
                project.id,
                message_text[:120],
            )
        ctx = format_whatsapp_media_context(
            media_type="audio",
            catalog_search_used=use_catalog_search,
        )
        if raw_text and raw_text.strip() != message_text.strip():
            ctx = f"{ctx}\nRaw transcription: {raw_text.strip()}".strip()
        return message_text, ctx, "audio", use_catalog_search, {
            "media_type": "audio",
            "transcript": raw_text.strip()[:2000],
            "search_query_initial": message_text.strip()[:500],
        }

    if mt == "image":
        if not media_id:
            raise ValueError("missing_media_id")
        image_bytes, mime = await download_whatsapp_media(access_token, media_id)
        vision = analyze_whatsapp_image(image_bytes, mime_type=mime, caption=body)
        summary = vision.description
        use_catalog_search = vision_image_suggests_catalog_search(
            body,
            summary,
            catalog_linked=catalog_linked,
            db=db,
            catalog_id=catalog_id,
            vision_kind=vision.kind,
        )
        if use_catalog_search:
            vocab = _load_catalog_vocab(db, catalog_id) if catalog_linked else set()
            brands = _load_catalog_brands(db, catalog_id) if catalog_linked else []
            distilled = ""
            try:
                distilled = distill_product_name_from_description(
                    summary,
                    caption=body,
                    catalog_vocab=vocab,
                    catalog_brands=brands,
                )
            except Exception:
                logger.debug("vision pass-2 product name failed", exc_info=True)
            search_query = (
                distilled
                or assemble_image_catalog_search_query(
                    product_text=(vision.query or "").strip(),
                    catalog_vocab=vocab,
                    catalog_brands=brands,
                    source_text=summary,
                )
                or assemble_image_catalog_search_query(
                    product_text=summary,
                    catalog_vocab=vocab,
                    catalog_brands=brands,
                    source_text=summary,
                )
            )
            from app.services.support_chat_service import _catalog_product_type_vocabulary

            type_vocab = _catalog_product_type_vocabulary(db, catalog_id)
            search_query = refine_image_catalog_search_query(
                search_query,
                vision_query=(vision.query or "").strip(),
                description=summary,
                catalog_vocab=vocab,
                catalog_brands=brands,
                product_type_vocab=type_vocab,
                distilled_query=distilled,
            )
            message_text = build_whatsapp_image_search_message(
                body,
                summary,
                vision_query=search_query,
                catalog_vocab=vocab,
                catalog_brands=brands,
            )
            logger.info(
                "WhatsApp image -> catalog search project=%s kind=%s distilled=%r search=%r",
                project.id,
                vision.kind or "unknown",
                distilled[:80] if distilled else "",
                message_text[:160],
            )
            media_metadata = {
                "media_type": "image",
                "vision_summary": summary.strip()[:2000],
                "vision_kind": vision.kind or "",
                "vision_query": (vision.query or "").strip()[:500],
                "distilled_query": (distilled or "").strip()[:500],
                "search_query_initial": message_text.strip()[:500],
            }
        else:
            # No caption: the vision description is the customer's message, which
            # routes far better than a fixed placeholder sentence.
            message_text = body.strip() or summary.strip() or _IMAGE_ONLY_PLACEHOLDER
            logger.info(
                "WhatsApp image -> describe/support (no catalog search) project=%s kind=%s",
                project.id,
                vision.kind or "unknown",
            )
            media_metadata = {
                "media_type": "image",
                "vision_summary": summary.strip()[:2000],
                "vision_kind": vision.kind or "",
                "catalog_search_used": False,
            }
        ctx = format_whatsapp_media_context(
            media_type="image",
            vision_summary=summary,
            catalog_search_used=use_catalog_search,
        )
        return message_text, ctx, "image", use_catalog_search, media_metadata

    return body, None, None, False, None


async def process_inbound_message(
    db: Session,
    phone_number_id: str,
    sender: str,
    body: str,
    *,
    message_id: str = "",
    media_type: str = "text",
    media_id: str = "",
) -> None:
    from app.services.chat_contact_service import find_project_for_whatsapp_line, upsert_whatsapp_contact

    project_hint = find_project_for_whatsapp_line(db, phone_number_id)
    preview = body[:500] if body else f"[{media_type}]"
    if project_hint:
        upsert_whatsapp_contact(
            db,
            project_hint.tenant_id,
            project_hint.id,
            sender,
            preview=preview,
        )
        db.commit()

    project, tenant, pnid, token = find_whatsapp_context(db, phone_number_id)
    if not tenant or not token:
        logger.warning("WhatsApp inbound: no config for phone_number_id=%s", phone_number_id)
        return

    from app.services.store_locale import store_country, store_language

    country = store_country(tenant)
    language = store_language(tenant)

    if not project:
        wa = WhatsAppService(
            phone_number_id=pnid, access_token=token, default_country=country,
        )
        await wa.send_text_message(
            sender,
            "This WhatsApp line requires a chat project configuration. Please contact support.",
        )
        return

    from app.services.whatsapp_block_service import is_blocked as phone_is_blocked

    if phone_is_blocked(db, tenant.id, project.id, sender):
        logger.info(
            "WhatsApp inbound ignored: blocked sender=%s project=%s",
            sender,
            project.id,
        )
        return

    wa = WhatsAppService(
        phone_number_id=pnid, access_token=token, default_country=country,
    )
    try:
        await wa.send_typing_indicator(message_id)
    except Exception:
        logger.debug("WhatsApp typing indicator failed", exc_info=True)

    whatsapp_media_context: str | None = None
    inbound_media_type: str | None = None
    media_catalog_search = False
    inbound_media_metadata: dict | None = None
    prev_customer = _previous_customer_message(
        db,
        tenant_id=tenant.id,
        project_id=project.id,
        customer_phone=sender,
    )
    try:
        body, whatsapp_media_context, inbound_media_type, media_catalog_search, inbound_media_metadata = await _resolve_inbound_body(
            db=db,
            project=project,
            access_token=token,
            media_type=media_type,
            media_id=media_id,
            body=body,
            previous_customer_text=prev_customer,
            store_language=language,
        )
    except ValueError as ve:
        reason = str(ve)
        if reason == "media_disabled":
            await wa.send_text_message(sender, _MEDIA_DISABLED_REPLY)
        elif "transcription" in reason.lower() or reason == "Empty transcription":
            await wa.send_text_message(sender, _AUDIO_FAIL_REPLY)
        else:
            await wa.send_text_message(sender, _AUDIO_FAIL_REPLY)
        return
    except Exception:
        logger.exception("WhatsApp media processing failed type=%s", media_type)
        await wa.send_text_message(sender, _AUDIO_FAIL_REPLY if media_type == "audio" else "Could not process that message. Please try again.")
        return

    if not (body or "").strip():
        await wa.send_text_message(sender, "Please send a message I can help with.")
        return

    try:
        from app.services.chat_inbound_handler import process_inbound_chat_async

        reply, conv, _handoff = await process_inbound_chat_async(
            db,
            tenant,
            project,
            body,
            channel="whatsapp",
            customer_phone=sender,
            customer_label=f"WhatsApp {sender}",
            whatsapp_media_context=whatsapp_media_context,
            inbound_media_type=inbound_media_type,
            image_catalog_search=media_catalog_search,
            inbound_media_metadata=inbound_media_metadata,
        )
    except ValueError:
        await wa.send_text_message(
            sender,
            "Our knowledge base is temporarily unavailable. Please try again in a moment.",
        )
        return
    except Exception:
        logger.exception("WhatsApp inbound chat processing failed sender=%s project=%s", sender, project.id)
        await wa.send_text_message(
            sender,
            "Something went wrong on our side. Please try again or contact us directly.",
        )
        return

    outbound_count = 0

    try:
        await wa.send_text_message(sender, reply.text)
        outbound_count += 1

        for p in reply.products:
            try:
                await wa.send_product_message(
                    to=sender,
                    name=p.get("name", ""),
                    description=p.get("description") or "",
                    price=p.get("price"),
                    discount_price=p.get("discount_price"),
                    currency=p.get("currency", "USD"),
                    image_url=p.get("image_url"),
                    store_url=p.get("store_url"),
                    checkout_url=p.get("checkout_url"),
                    buy_now_label=p.get("buy_now_label", "Buy now"),
                    color=p.get("color"),
                    size=p.get("size"),
                    cup_size=p.get("cup_size"),
                )
                outbound_count += 1
            except Exception as pe:
                logger.error(
                    "WhatsApp product card failed for %s: %s",
                    p.get("name", "product"),
                    pe,
                    exc_info=True,
                )
                try:
                    await wa.send_product_message(
                        to=sender,
                        name=p.get("name", ""),
                        description=p.get("description") or "",
                        price=p.get("price"),
                        discount_price=p.get("discount_price"),
                        currency=p.get("currency", "USD"),
                        image_url=None,
                        store_url=p.get("store_url"),
                        checkout_url=p.get("checkout_url"),
                        buy_now_label=p.get("buy_now_label", "Buy now"),
                        color=p.get("color"),
                        size=p.get("size"),
                        cup_size=p.get("cup_size"),
                    )
                    outbound_count += 1
                except Exception as pe2:
                    logger.error("WhatsApp product fallback also failed: %s", pe2)

        try:
            from app.services.usage_service import UsageService

            UsageService(db).increment_feature_usage_json(tenant.id, "whatsapp", outbound_count)
        except Exception as ue:
            logger.warning("whatsapp inbound usage increment failed: %s", ue)

        try:
            from app.api.ws import notify_chat_message

            await notify_chat_message(
                str(tenant.id),
                {
                    "project_id": str(project.id),
                    "conversation_id": str(conv.id),
                    "type": "conversation_update",
                },
            )
        except Exception as we:
            logger.warning("ws notify failed: %s", we)

        logger.info(
            "WhatsApp inbound replied to %s project=%s media=%s messages=%s",
            sender,
            str(project.id),
            inbound_media_type or "text",
            outbound_count,
        )
    except Exception as e:
        logger.error("WhatsApp inbound send failed: %s", e, exc_info=True)
