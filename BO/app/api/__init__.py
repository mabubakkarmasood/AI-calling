from fastapi import APIRouter, Depends
from app.api import auth, tenants, leads, campaigns, calls, documents, voice_webhook, integrations, crm_integrations, billing, cancel_appeal, ws, phone_numbers, lists, notifications, agent_voices, emails, embed, products, whatsapp, inbound, health_scale
from app.utils.subscription_access import require_main_app_access

api_router = APIRouter()
_app_access = [Depends(require_main_app_access)]

api_router.include_router(health_scale.router, prefix="/health", tags=["Health"])
api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(billing.router, prefix="/billing", tags=["Billing"])
api_router.include_router(cancel_appeal.router, prefix="/billing", tags=["Billing"])
api_router.include_router(tenants.router, prefix="/tenants", tags=["Tenants"], dependencies=_app_access)
api_router.include_router(embed.router, prefix="/embed", tags=["Embed"])
api_router.include_router(voice_webhook.router, prefix="/voice", tags=["Voice Webhooks"])
api_router.include_router(agent_voices.router, prefix="/agent-voices", tags=["Agent Voices"], dependencies=_app_access)
api_router.include_router(notifications.router, prefix="/notifications", tags=["Notifications"], dependencies=_app_access)
api_router.include_router(leads.router, prefix="/leads", tags=["Leads"], dependencies=_app_access)
api_router.include_router(lists.router, prefix="/lists", tags=["Lists"], dependencies=_app_access)
api_router.include_router(campaigns.router, prefix="/campaigns", tags=["Campaigns"], dependencies=_app_access)
api_router.include_router(calls.router, prefix="/calls", tags=["Calls"], dependencies=_app_access)
api_router.include_router(documents.router, prefix="/documents", tags=["Documents"], dependencies=_app_access)
api_router.include_router(integrations.router, prefix="/integrations", tags=["Integrations"], dependencies=_app_access)
api_router.include_router(crm_integrations.router, prefix="/integrations/crm", tags=["CRM Integrations"], dependencies=_app_access)
api_router.include_router(phone_numbers.router, prefix="/phone-numbers", tags=["Phone Numbers"], dependencies=_app_access)
api_router.include_router(emails.router, prefix="/emails", tags=["Emails"], dependencies=_app_access)
api_router.include_router(products.router, prefix="/products", tags=["Products"], dependencies=_app_access)
api_router.include_router(whatsapp.router, prefix="/whatsapp", tags=["WhatsApp"], dependencies=_app_access)
api_router.include_router(inbound.router, prefix="/inbound", tags=["Inbound Calls"], dependencies=_app_access)
api_router.include_router(ws.router, tags=["WebSocket"], dependencies=_app_access)
