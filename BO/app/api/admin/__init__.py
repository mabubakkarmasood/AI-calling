"""Admin panel API - all modules."""
from fastapi import APIRouter
from app.api.admin.auth import router as auth_router
from app.api.admin.dashboard import router as dashboard_router
from app.api.admin.tenants import router as tenants_router
from app.api.admin.users import router as users_router
from app.api.admin.billing import router as billing_router
from app.api.admin.cancellation_appeals import router as cancellation_appeals_router
from app.api.admin.plans import router as plans_router
from app.api.admin.addons import router as addons_router
from app.api.admin.promos import router as promos_router
from app.api.admin.package_promotions import router as package_promotions_router
from app.api.admin.calls import router as calls_router
from app.api.admin.campaigns import router as campaigns_router
from app.api.admin.integrations import router as integrations_router
from app.api.admin.knowledge_base import router as kb_router
from app.api.admin.ai_control import router as ai_router
from app.api.admin.system import router as system_router
from app.api.admin.admins import router as admins_router
from app.api.admin.logs import router as logs_router
from app.api.admin.email_monitor import router as email_router
from app.api.admin.api_costs import router as api_costs_router
from app.api.admin.feature_modules import router as feature_modules_router
from app.api.admin.service_providers import router as service_providers_router
from app.api.admin.billing_periods import router as billing_periods_router
from app.api.admin.payments import router as payments_router
from app.api.admin.chat_panel import router as chat_panel_router
from app.api.admin.chat_analysis import router as chat_analysis_admin_router
from app.api.admin.orchestrator import router as orchestrator_admin_router
from app.api.admin.website_contact import router as website_contact_router

router = APIRouter()

router.include_router(auth_router, prefix="/auth", tags=["Admin Auth"])
router.include_router(dashboard_router, prefix="/dashboard", tags=["Admin Dashboard"])
router.include_router(tenants_router, prefix="/tenants", tags=["Admin Tenants"])
router.include_router(users_router, prefix="/users", tags=["Admin Users"])
router.include_router(billing_router, prefix="/billing", tags=["Admin Billing"])
router.include_router(cancellation_appeals_router, prefix="/billing", tags=["Admin Billing"])
router.include_router(plans_router, prefix="/plans", tags=["Admin Plans"])
router.include_router(addons_router, prefix="/addons", tags=["Admin Addons"])
router.include_router(promos_router, prefix="/promos", tags=["Admin Promos"])
router.include_router(package_promotions_router, prefix="/package-promotions", tags=["Admin Package Promotions"])
router.include_router(calls_router, prefix="/calls", tags=["Admin Calls"])
router.include_router(campaigns_router, prefix="/campaigns", tags=["Admin Campaigns"])
router.include_router(integrations_router, prefix="/integrations", tags=["Admin Integrations"])
router.include_router(kb_router, prefix="/knowledge-base", tags=["Admin Knowledge Base"])
router.include_router(ai_router, prefix="/ai", tags=["Admin AI"])
router.include_router(system_router, prefix="/system", tags=["Admin System"])
router.include_router(admins_router, prefix="/admins", tags=["Admin Management"])
router.include_router(logs_router, prefix="/logs", tags=["Admin Logs"])
router.include_router(email_router, prefix="/email", tags=["Admin Email"])
router.include_router(api_costs_router, prefix="/api-costs", tags=["Admin API Costs"])
router.include_router(feature_modules_router, prefix="/feature-modules", tags=["Admin Feature Modules"])
router.include_router(service_providers_router, prefix="/service-providers", tags=["Admin Service Providers"])
router.include_router(billing_periods_router, prefix="/billing-periods", tags=["Admin Billing Periods"])
router.include_router(payments_router, prefix="/payments", tags=["Admin Payments"])
router.include_router(chat_panel_router, prefix="/panel/chat", tags=["Admin Chat Panel"])
router.include_router(chat_analysis_admin_router, prefix="/panel/chat", tags=["Admin Chat Analysis"])
router.include_router(orchestrator_admin_router, prefix="/orchestrator", tags=["Admin Orchestrator"])
router.include_router(website_contact_router, prefix="/website/contact", tags=["Admin Website Contact"])
