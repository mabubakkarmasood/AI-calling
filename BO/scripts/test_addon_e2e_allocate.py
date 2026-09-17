"""E2E: credit add-on tokens then allocate to a chat project."""
from __future__ import annotations

import sys
import uuid

from app.database import SessionLocal
from app.models.chat_project import ChatProject
from app.models.plan import Addon
from app.models.tenant import Tenant
from app.models.tenant_chat_token_pool import TenantChatTokenPool
from app.services.chat_token_billing import apply_addon_checkout_session
from app.services.chat_token_service import ChatTokenService


def main() -> int:
    db = SessionLocal()
    try:
        tenant = db.query(Tenant).filter(Tenant.is_active == True).order_by(Tenant.created_at).first()
        if not tenant:
            print("No tenant")
            return 1

        project = (
            db.query(ChatProject)
            .filter(ChatProject.tenant_id == tenant.id)
            .order_by(ChatProject.created_at)
            .first()
        )
        if not project:
            print("No chat project for tenant")
            return 1

        pack = db.query(Addon).filter(Addon.slug == "chat-tokens-10k").first()
        if not pack:
            print("chat-tokens-10k pack missing")
            return 1

        pool = db.query(TenantChatTokenPool).filter(TenantChatTokenPool.tenant_id == tenant.id).first()
        before_addon = int(pool.addon_balance or 0) if pool else 0
        before_allocated = int(project.tokens_allocated or 0)

        session_id = f"cs_test_e2e_{uuid.uuid4().hex[:12]}"
        apply_addon_checkout_session(
            db,
            tenant,
            {"id": session_id, "amount_total": int(pack.price * 100)},
            {
                "checkout_type": "addon",
                "addon_slug": pack.slug,
                "feature_key": pack.feature_key,
                "credit_amount": str(pack.quantity),
                "token_amount": str(pack.quantity),
                "qty": "1",
            },
        )
        db.refresh(project)
        pool = db.query(TenantChatTokenPool).filter(TenantChatTokenPool.tenant_id == tenant.id).first()
        after_credit = int(pool.addon_balance or 0) if pool else 0
        credited = after_credit - before_addon
        print(f"Credit: +{credited} addon_balance={after_credit}")

        if credited != pack.quantity:
            print(f"FAIL: expected +{pack.quantity}, got +{credited}")
            return 1

        svc = ChatTokenService(db)
        amount = min(500, after_credit)
        svc.allocate(tenant.id, project.id, amount)
        db.refresh(project)
        pool = db.query(TenantChatTokenPool).filter(TenantChatTokenPool.tenant_id == tenant.id).first()
        after_allocate = int(pool.addon_balance or 0) if pool else 0
        allocated_delta = int(project.tokens_allocated or 0) - before_allocated

        print(f"Allocate: {amount} to project {project.company_name}")
        print(f"  project tokens_allocated +{allocated_delta} (now {project.tokens_allocated})")
        print(f"  addon_balance after allocate: {after_allocate}")

        if allocated_delta < amount:
            print("FAIL: project did not receive allocation")
            return 1
        if after_allocate > after_credit:
            print("FAIL: addon_balance increased after allocate")
            return 1

        print("E2E add-on credit + allocate: OK")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
