"""Public embed API for customer support chatbot. No auth required."""
import logging
from typing import Optional
from uuid import UUID as PyUUID

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.product import Product
from app.models.tenant import Tenant
from app.services.product_import import strip_html_text

logger = logging.getLogger(__name__)

router = APIRouter()


class EmbedChatRequest(BaseModel):
    tenant_id: str
    message: str


class EmbedChatResponse(BaseModel):
    answer: str


class WhatsAppStartRequest(BaseModel):
    tenant_id: str
    phone_number: str


@router.post("/chat", response_model=EmbedChatResponse)
def embed_chat(
    body: EmbedChatRequest,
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

    if not getattr(tenant, "embed_enabled", False):
        raise HTTPException(
            status_code=400,
            detail="Chat support is disabled. Enable it in Customer Support to use the embed.",
        )

    try:
        from app.services.knowledge_base import KnowledgeBaseService
        from openai import OpenAI
        from app.config import get_settings

        settings = get_settings()
        kb = KnowledgeBaseService()
        results = kb.query(str(tenant_id), body.message.strip(), top_k=5, knowledge_base_type="chat_support")

        if not results:
            answer = (
                "I don't have that information in our documentation. "
                "Please contact us directly for assistance."
            )
        else:
            context = "\n\n".join(r.content for r in results)
            client = OpenAI(api_key=settings.OPENAI_API_KEY)
            custom_support_prompt = getattr(tenant, "agent_system_prompt", None)
            if custom_support_prompt and str(custom_support_prompt).strip():
                system_content = str(custom_support_prompt).strip()
            else:
                system_content = f"""You are a helpful customer support agent for {tenant.name or 'the company'}.
Answer ONLY using the following knowledge base content. Be concise and helpful.
If the content doesn't contain the answer, say "I don't have that information in our docs. Please contact us directly."
Never make up information."""
            response = client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {
                        "role": "system",
                        "content": system_content,
                    },
                    {"role": "user", "content": f"Knowledge base:\n{context}\n\nCustomer question: {body.message.strip()}"},
                ],
                max_tokens=500,
            )
            answer = response.choices[0].message.content or "I couldn't generate a response. Please try again."
            try:
                tokens_used = (response.usage.total_tokens or 0) if response.usage else 0
                if tokens_used > 0:
                    from app.services.usage_service import UsageService
                    UsageService(db).increment_tokens(tenant_id, tokens_used, feature_key="embed_chat_widget")
            except Exception as _te:
                logger.warning("embed chat: failed to increment token usage: %s", _te)

        return EmbedChatResponse(answer=answer)

    except ValueError as e:
        logger.warning(f"Embed chat error: {e}")
        raise HTTPException(status_code=503, detail="Knowledge base is not available. Please try again later.")
    except Exception as e:
        logger.error(f"Embed chat failed: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Something went wrong. Please try again.")


@router.get("/products/{tenant_id}")
def embed_products(tenant_id: str, db: Session = Depends(get_db)):
    """Public endpoint: list active products for a tenant's embed widget."""
    try:
        tid = PyUUID(tenant_id)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid tenant ID")

    tenant = db.query(Tenant).filter(Tenant.id == tid).first()
    if not tenant:
        raise HTTPException(status_code=404, detail="Tenant not found")
    if not getattr(tenant, "embed_enabled", False):
        raise HTTPException(status_code=400, detail="Embed is disabled for this tenant")

    products = (
        db.query(Product)
        .filter(Product.tenant_id == tid, Product.is_active == True)
        .order_by(Product.sort_order, Product.created_at.desc())
        .all()
    )
    result = []
    for p in products:
        price = float(p.price) if p.price else None
        currency = (p.currency or "USD").upper().strip()
        result.append(
            {
                "id": str(p.id),
                "name": p.name,
                "description": strip_html_text(p.description) if p.description else None,
                "image_url": p.image_url,
                "price": price,
                "currency": currency,
                "category": p.category,
            }
        )
    return result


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
    if not getattr(tenant, "whatsapp_enabled", False):
        raise HTTPException(status_code=400, detail="WhatsApp is not enabled for this tenant")
    if not tenant.whatsapp_phone_number_id or not tenant.whatsapp_access_token_encrypted:
        raise HTTPException(status_code=400, detail="WhatsApp is not configured for this tenant")

    phone = body.phone_number.strip().replace(" ", "").replace("-", "")
    if not phone:
        raise HTTPException(status_code=400, detail="Phone number is required")

    products = (
        db.query(Product)
        .filter(Product.tenant_id == tid, Product.is_active == True)
        .order_by(Product.sort_order)
        .limit(10)
        .all()
    )
    product_dicts = []
    for p in products:
        price = float(p.price) if p.price else None
        currency = (p.currency or "USD").upper().strip()
        product_dicts.append(
            {
                "name": p.name,
                "description": strip_html_text(p.description) if p.description else None,
                "image_url": p.image_url,
                "price": price,
                "currency": currency,
            }
        )

    try:
        from app.services.whatsapp_service import WhatsAppService
        wa = WhatsAppService(
            phone_number_id=tenant.whatsapp_phone_number_id,
            access_token=tenant.whatsapp_access_token_encrypted,
        )
        await wa.send_welcome_message(
            to=phone,
            tenant_name=tenant.name or "Our Company",
            products=product_dicts,
        )
        return {"status": "sent", "message": "Welcome message sent to WhatsApp"}
    except Exception as e:
        logger.error(f"WhatsApp send failed: {e}", exc_info=True)
        raise HTTPException(status_code=502, detail="Failed to send WhatsApp message. Please try again.")
