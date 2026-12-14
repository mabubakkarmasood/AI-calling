"""Public embed API for customer support chatbot. No auth required."""
import logging
from typing import Optional
from uuid import UUID as PyUUID

from fastapi import APIRouter, HTTPException, Depends, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models.chat_project import ChatProject
from app.models.product import Product
from app.models.tenant import Tenant
from app.services.support_chat_service import load_project_products
from app.services.chat_inbound_handler import process_inbound_chat
from app.services.whatsapp_service import normalize_whatsapp_recipient
from app.services.whatsapp_template_utils import resolve_welcome_template

logger = logging.getLogger(__name__)

router = APIRouter()

# Max products shown in embed WhatsApp tab and sent when visitor shares their number.
EMBED_WHATSAPP_PRODUCT_LIMIT = 5


class EmbedProductItem(BaseModel):
    id: str
    name: str
    description: Optional[str] = None
    image_url: Optional[str] = None
    price: Optional[float] = None
    discount_price: Optional[float] = None
    currency: str = "USD"
    store_url: Optional[str] = None
    color: Optional[str] = None
    color_hex: Optional[str] = None
    size: Optional[str] = None
    cup_size: Optional[str] = None
    checkout_url: Optional[str] = None
    checkout_method: Optional[str] = None
    checkout_fields: Optional[dict[str, str]] = None
    checkout_redirect_url: Optional[str] = None
    buy_now_label: Optional[str] = None


class EmbedChatRequest(BaseModel):
    tenant_id: str
    message: str
    project_id: str
    session_id: Optional[str] = None


class EmbedChatResponse(BaseModel):
    answer: str
    products: list[EmbedProductItem] = []
    session_id: str
    conversation_id: str
    handoff_active: bool = False
    live_agent_form_required: bool = False


class LiveAgentContactSubmit(BaseModel):
    tenant_id: str
    project_id: str
    email: str
    phone: str
    session_id: Optional[str] = None
    conversation_id: Optional[str] = None


class EmbedMessageItem(BaseModel):
    id: str
    sender_type: str
    body: str
    products: list[EmbedProductItem] = []
    created_at: str


class WhatsAppStartRequest(BaseModel):
    tenant_id: str
    phone_number: str
    project_id: Optional[str] = None


def _resolve_embed_products_query(db: Session, tenant_id: PyUUID, chat_project_id: Optional[str]):
    """Return (products query filter tenant_id, optional catalog_id)."""
    if chat_project_id:
        try:
            cpid = PyUUID(chat_project_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid project ID")
        project = (
            db.query(ChatProject)
            .filter(ChatProject.id == cpid, ChatProject.tenant_id == tenant_id)
            .first()
        )
        if not project:
            raise HTTPException(status_code=404, detail="Chat project not found")
        if not project.use_products_enabled or not project.product_project_id:
            return tenant_id, None
        return tenant_id, project.product_project_id
    return tenant_id, None


@router.post("/chat", response_model=EmbedChatResponse)
def embed_chat(
    body: EmbedChatRequest,
    request: Request,
    db=Depends(get_db),
):
    """
    Public endpoint for the embeddable customer support chatbot.
    Uses only the tenant's document knowledge base. No auth required.
    """
    if not body.message or not body.message.strip():
        raise HTTPException(status_code=400, detail="Message is required")

    try:
        tenant_id = PyUUID(body.tenant_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tenant ID")

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if not body.project_id or not body.project_id.strip():
        raise HTTPException(status_code=400, detail="project_id is required")

    try:
        project_uuid = PyUUID(body.project_id.strip())
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid project ID")
    project = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_uuid, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Chat project not found")
    if not project.embed_enabled:
        raise HTTPException(status_code=400, detail="Chat support is disabled for this project.")

    try:
        client_ip = request.headers.get("X-Forwarded-For") or (request.client.host if request.client else None)
        reply, conv, handoff = process_inbound_chat(
            db,
            tenant,
            project,
            body.message.strip(),
            channel="embed",
            session_id=body.session_id,
            customer_label="Website visitor",
            client_ip=client_ip,
        )
        form_required = bool(getattr(reply, "live_agent_form_required", False))
        try:
            from app.services.chat_live_agent_service import contact_form_pending

            form_required = form_required or contact_form_pending(conv)
        except ImportError:
            pass

        return EmbedChatResponse(
            answer=reply.text,
            products=[EmbedProductItem(**p) for p in reply.products],
            session_id=conv.session_id or "",
            conversation_id=str(conv.id),
            handoff_active=handoff or conv.status in ("handoff_pending", "human_active"),
            live_agent_form_required=form_required,
        )

    except ValueError as e:
        logger.warning("Embed chat error: %s", e)
        raise HTTPException(status_code=503, detail="Knowledge base is not available. Please try again later.")
    except Exception as e:
        logger.error("Embed chat failed: %s", e, exc_info=True)
        raise HTTPException(status_code=500, detail="Something went wrong. Please try again.")


@router.get("/conversation/messages")
def embed_poll_messages(
    tenant_id: str,
    project_id: str,
    session_id: str,
    since: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Public poll for new messages (human agent replies during live handoff)."""
    from datetime import datetime
    from app.models.chat_conversation import ChatConversation, ChatMessage

    try:
        tid = PyUUID(tenant_id)
        pid = PyUUID(project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tenant or project ID")

    conv = (
        db.query(ChatConversation)
        .filter(
            ChatConversation.tenant_id == tid,
            ChatConversation.chat_project_id == pid,
            ChatConversation.session_id == session_id,
        )
        .order_by(ChatConversation.updated_at.desc())
        .first()
    )
    if not conv:
        return {"messages": [], "handoff_active": False, "status": "active"}

    q = db.query(ChatMessage).filter(ChatMessage.conversation_id == conv.id)
    if since:
        try:
            since_dt = datetime.fromisoformat(since.replace("Z", "+00:00"))
            q = q.filter(ChatMessage.created_at > since_dt.replace(tzinfo=None))
        except ValueError:
            pass
    messages = q.order_by(ChatMessage.created_at.asc()).all()
    out = []
    for m in messages:
        if m.sender_type != "human":
            continue
        products = []
        if m.products and isinstance(m.products, list):
            products = [EmbedProductItem(**p) if isinstance(p, dict) else p for p in m.products]
        out.append(
            EmbedMessageItem(
                id=str(m.id),
                sender_type=m.sender_type,
                body=m.body,
                products=products,
                created_at=m.created_at.isoformat() if m.created_at else "",
            )
        )
    return {
        "messages": out,
        "handoff_active": conv.status in ("handoff_pending", "human_active"),
        "status": conv.status,
    }


@router.post("/live-agent-contact")
async def embed_live_agent_contact(
    body: LiveAgentContactSubmit,
    db: Session = Depends(get_db),
):
    """Public: submit email + phone after a live agent request (embed or WhatsApp link)."""
    from app.models.chat_conversation import ChatConversation
    from app.services.chat_conversation_service import add_message

    try:
        from app.services.chat_live_agent_service import submit_live_agent_contact
    except ImportError:
        raise HTTPException(
            status_code=503,
            detail="Live agent contact is not available on this server. Deploy chat_live_agent_service.py.",
        )

    try:
        tenant_id = PyUUID(body.tenant_id)
        project_id = PyUUID(body.project_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tenant or project ID")

    tenant = db.query(Tenant).filter(Tenant.id == tenant_id).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    project = (
        db.query(ChatProject)
        .filter(ChatProject.id == project_id, ChatProject.tenant_id == tenant_id)
        .first()
    )
    if not project:
        raise HTTPException(status_code=404, detail="Chat project not found")

    conv = None
    if body.conversation_id:
        try:
            cid = PyUUID(body.conversation_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid conversation ID")
        conv = (
            db.query(ChatConversation)
            .filter(
                ChatConversation.id == cid,
                ChatConversation.tenant_id == tenant_id,
                ChatConversation.chat_project_id == project_id,
            )
            .first()
        )
    if not conv and body.session_id:
        conv = (
            db.query(ChatConversation)
            .filter(
                ChatConversation.tenant_id == tenant_id,
                ChatConversation.chat_project_id == project_id,
                ChatConversation.session_id == body.session_id.strip(),
            )
            .order_by(ChatConversation.updated_at.desc())
            .first()
        )
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    add_message(
        db,
        conv,
        sender_type="customer",
        body=f"Live agent contact: {body.email.strip()} / {body.phone.strip()}",
    )

    reply, handoff_active = await submit_live_agent_contact(
        db,
        tenant,
        project,
        conv,
        email=body.email,
        phone=body.phone,
    )
    add_message(db, conv, sender_type="ai", body=reply.text)

    return {
        "answer": reply.text,
        "conversation_id": str(conv.id),
        "session_id": conv.session_id or "",
        "handoff_active": handoff_active,
        "live_agent_form_required": False,
    }


@router.get("/products/{tenant_id}")
def embed_products(
    tenant_id: str,
    project: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """Public endpoint: list active products for embed (optionally scoped to chat project's catalog)."""
    try:
        tid = PyUUID(tenant_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tenant ID")

    tenant = db.query(Tenant).filter(Tenant.id == tid).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    if not project or not project.strip():
        raise HTTPException(status_code=400, detail="project query parameter is required")

    _, catalog_id = _resolve_embed_products_query(db, tid, project.strip())
    q = db.query(Product).filter(Product.tenant_id == tid, Product.is_active == True)
    if catalog_id:
        q = q.filter(Product.product_project_id == catalog_id)
    else:
        return []

    products = q.order_by(Product.sort_order, Product.created_at.desc()).all()
    if catalog_id:
        return load_project_products(
            db, catalog_id, limit=EMBED_WHATSAPP_PRODUCT_LIMIT, channel="embed"
        )
    return []


@router.post("/whatsapp/start")
async def embed_whatsapp_start(body: WhatsAppStartRequest, db: Session = Depends(get_db)):
    """Visitor enters WhatsApp number; backend sends welcome message with product cards."""
    try:
        tid = PyUUID(body.tenant_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tenant ID")

    tenant = db.query(Tenant).filter(Tenant.id == tid).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")

    chat_project = None
    if body.project_id:
        try:
            cpid = PyUUID(body.project_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid project ID")
        chat_project = (
            db.query(ChatProject)
            .filter(ChatProject.id == cpid, ChatProject.tenant_id == tid)
            .first()
        )
        if not chat_project:
            raise HTTPException(status_code=404, detail="Chat project not found")

    if chat_project:
        if not chat_project.whatsapp_enabled:
            raise HTTPException(status_code=400, detail="WhatsApp is not enabled for this project")
        phone_number_id = chat_project.whatsapp_phone_number_id
        access_token = chat_project.whatsapp_access_token_encrypted
        display_name = chat_project.company_name or tenant.name or "Our Company"
        catalog_id = chat_project.product_project_id if chat_project.use_products_enabled else None
        wa_model = chat_project
    else:
        if not getattr(tenant, "whatsapp_enabled", False):
            raise HTTPException(status_code=400, detail="WhatsApp is not enabled for this tenant")
        phone_number_id = tenant.whatsapp_phone_number_id
        access_token = tenant.whatsapp_access_token_encrypted
        display_name = tenant.name or "Our Company"
        catalog_id = None
        wa_model = tenant

    if not phone_number_id or not access_token:
        raise HTTPException(status_code=400, detail="WhatsApp is not configured")

    from app.services.store_locale import store_country

    country = store_country(tenant)
    phone = normalize_whatsapp_recipient(body.phone_number, country)
    if not phone:
        raise HTTPException(status_code=400, detail="Phone number is required")

    settings = get_settings()
    template_name, template_language = resolve_welcome_template(wa_model, settings)

    try:
        from app.services.whatsapp_service import WhatsAppService

        wa = WhatsAppService(
            phone_number_id=phone_number_id,
            access_token=access_token,
            default_country=country,
        )
        if template_name:
            # hello_world (Meta sample) has no {{1}} body variable
            body_params = None if template_name == "hello_world" else [display_name]
            send_result = await wa.send_template_message(
                to=phone,
                template_name=template_name,
                language_code=template_language,
                body_parameters=body_params,
            )
            wamid = (send_result.get("messages") or [{}])[0].get("id", "")
            logger.info(
                "embed whatsapp template sent to=%s template=%s wamid=%s",
                phone,
                template_name,
                wamid or "?",
            )
            msg_count = 1
        else:
            product_dicts = (
                load_project_products(db, catalog_id, limit=EMBED_WHATSAPP_PRODUCT_LIMIT)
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
            logger.warning("embed whatsapp start usage increment failed: %s", ue)
        return {
            "status": "sent",
            "message": "Welcome template sent to WhatsApp. Ask the visitor to reply to start chatting.",
            "template_used": bool(template_name),
        }
    except Exception as e:
        logger.error("WhatsApp send failed: %s", e, exc_info=True)
        err = str(e)
        if any(code in err for code in ("131047", "132015", "132016", "131026", "131030")):
            detail = (
                "WhatsApp rejected the outbound message. In Live mode the website must use an approved "
                "message template. Set Welcome template name in Chat → WhatsApp settings (must match "
                "an Approved template in Meta WhatsApp Manager)."
            )
        elif "132001" in err or "Template name does not exist" in err:
            detail = (
                "WhatsApp template not found. Check Welcome template name and language in WhatsApp "
                "settings match an Approved template in Meta (case-sensitive)."
            )
        else:
            detail = "Failed to send WhatsApp message. Please try again."
        raise HTTPException(status_code=502, detail=detail)
