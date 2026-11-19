"""
Create / update the isolated tenant for the marketing site Try Live Demo.

Usage (from backend directory):
  python scripts/seed_website_demo_tenant.py
  python scripts/seed_website_demo_tenant.py --copy-outbound-from <other-tenant-uuid>

Prints DEMO_* env vars to paste into backend .env.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import uuid

_BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_ROOT not in sys.path:
    sys.path.insert(0, _BACKEND_ROOT)

from app.config import get_settings  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.services.demo_owner_sync import sync_demo_owner_user  # noqa: E402
from app.models.campaign import Campaign  # noqa: E402
from app.models.chat_project import ChatProject  # noqa: E402
from app.models.plan import Plan  # noqa: E402
from app.models.tenant import Tenant  # noqa: E402
from app.services.demo_public_config import AGENT_SLUG_TO_PRESET  # noqa: E402

DEMO_TENANT_DOMAIN = "website-demo.advancall"
FALLBACK_LOGIN_EMAIL = "advancall-demo@theadvantech.com"
CHAT_SLUGS = ("customer-support", "ecommerce-order-taker")
CHAT_LABELS = {
    "customer-support": ("Advancall Demo Support", "customer_support", "Support"),
    "ecommerce-order-taker": ("Advancall Demo Store", "ecommerce_order_taker", "Order Taker"),
}
CAMPAIGN_LABELS = {
    "marketing-pro": "Marketing Pro",
    "cold-caller": "Cold Caller",
    "warm-outreach": "Warm Outreach",
    "consultant": "Consultant",
    "sales-ace": "Sales Ace",
    "executive-brief": "Executive Brief",
    "customer-support": "Customer Support",
    "ecommerce-order-taker": "Ecommerce Order Taker",
}
DEMO_CHAT_TOKENS = 50_000_000


def _best_plan_slug(db) -> str:
    plans = db.query(Plan).filter(Plan.is_active == True).all()  # noqa: E712
    if not plans:
        return "free"
    return max(
        plans,
        key=lambda p: (len(p.features or []), float(p.price_monthly or 0)),
    ).slug


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed website Try Live Demo tenant.")
    parser.add_argument(
        "--copy-outbound-from",
        help="Copy outbound_phone_number from another tenant UUID (for local/staging voice tests).",
    )
    parser.add_argument(
        "--login-email",
        default=None,
        help="App login (default: DEMO_OWNER_EMAIL from .env, else advancall-demo@theadvantech.com).",
    )
    parser.add_argument(
        "--password",
        default=None,
        help="Password (default: DEMO_OWNER_PASSWORD from .env, else random printed once).",
    )
    args = parser.parse_args()
    cfg = get_settings()
    login_email = (
        (args.login_email or cfg.DEMO_OWNER_EMAIL or FALLBACK_LOGIN_EMAIL).strip().lower()
    )
    login_pwd = args.password or (cfg.DEMO_OWNER_PASSWORD or "").strip() or secrets.token_urlsafe(12)

    db = SessionLocal()
    try:
        tenant = db.query(Tenant).filter(Tenant.domain == DEMO_TENANT_DOMAIN).first()
        if not tenant:
            tenant = Tenant(
                name="Advancall Website Demo",
                domain=DEMO_TENANT_DOMAIN,
                subscription_plan=_best_plan_slug(db),
                embed_enabled=True,
                company_description="Public marketing site live demo (isolated tenant).",
            )
            db.add(tenant)
            db.flush()
            print(f"[tenant] Created {tenant.name} ({tenant.id})")
        else:
            print(f"[tenant] Using existing {tenant.name} ({tenant.id})")

        if args.copy_outbound_from:
            try:
                src_id = uuid.UUID(args.copy_outbound_from.strip())
            except ValueError:
                print("Invalid --copy-outbound-from UUID", file=sys.stderr)
                sys.exit(1)
            src = db.query(Tenant).filter(Tenant.id == src_id).first()
            if not src or not src.outbound_phone_number:
                print("Source tenant missing or has no outbound_phone_number", file=sys.stderr)
                sys.exit(1)
            tenant.outbound_phone_number = src.outbound_phone_number
            tenant.twilio_phone_number_sid = src.twilio_phone_number_sid
            print(f"[tenant] Copied outbound number from {src_id}")

        # Ensure DEMO_TENANT_ID is set in env before sync (printed below if first run).
        os.environ.setdefault("DEMO_TENANT_ID", str(tenant.id))
        if login_email:
            os.environ["DEMO_OWNER_EMAIL"] = login_email
        if login_pwd:
            os.environ["DEMO_OWNER_PASSWORD"] = login_pwd
        get_settings.cache_clear()
        if sync_demo_owner_user(db):
            print(f"[user] Synced demo login {login_email} (full_platform_access)")
            if not (cfg.DEMO_OWNER_PASSWORD or args.password):
                print(f"[user] Password (set DEMO_OWNER_PASSWORD in .env): {login_pwd}")
        else:
            print(f"[user] Could not sync demo login for {login_email}", file=sys.stderr)

        chat_map: dict[str, str] = {}
        for slug in CHAT_SLUGS:
            label, preset, agent_name = CHAT_LABELS[slug]
            project = (
                db.query(ChatProject)
                .filter(
                    ChatProject.tenant_id == tenant.id,
                    ChatProject.agent_voice_preset == preset,
                )
                .first()
            )
            if not project:
                project = ChatProject(
                    tenant_id=tenant.id,
                    company_name=label,
                    agent_name=agent_name,
                    agent_voice_preset=preset,
                    embed_enabled=True,
                    tokens_allocated=DEMO_CHAT_TOKENS,
                    use_products_enabled=(slug == "ecommerce-order-taker"),
                )
                db.add(project)
                db.flush()
                print(f"[chat] Created project {label} ({project.id})")
            else:
                project.embed_enabled = True
                if int(project.tokens_allocated or 0) < 1_000_000:
                    project.tokens_allocated = DEMO_CHAT_TOKENS
                print(f"[chat] Updated project {label} ({project.id})")
            chat_map[slug] = str(project.id)

        campaign_map: dict[str, str] = {}
        for slug, preset in AGENT_SLUG_TO_PRESET.items():
            title = CAMPAIGN_LABELS.get(slug, slug)
            name = f"Website Demo - {title}"
            campaign = (
                db.query(Campaign)
                .filter(
                    Campaign.tenant_id == tenant.id,
                    Campaign.agent_voice_preset == preset,
                )
                .first()
            )
            if not campaign:
                campaign = Campaign(
                    tenant_id=tenant.id,
                    name=name,
                    description="Public marketing site voice demo",
                    campaign_type="new_leads",
                    status="active",
                    is_active=True,
                    agent_voice_preset=preset,
                )
                db.add(campaign)
                db.flush()
                print(f"[campaign] Created {name} ({campaign.id})")
            else:
                campaign.agent_voice_preset = preset
                campaign.status = "active"
                campaign.is_active = True
                print(f"[campaign] Updated {campaign.name} ({campaign.id})")
            campaign_map[slug] = str(campaign.id)

        db.commit()

        print()
        print("Add to backend .env:")
        print(f"DEMO_PUBLIC_ENABLED=true")
        print(f"DEMO_TENANT_ID={tenant.id}")
        print(f"DEMO_CHAT_PROJECT_IDS={json.dumps(chat_map)}")
        print(f"DEMO_CAMPAIGN_IDS={json.dumps(campaign_map)}")
        print(f"DEMO_OWNER_EMAIL={login_email}")
        print(f"DEMO_OWNER_PASSWORD={login_pwd}")
        print()
        print(f"Log in at FRONTEND_URL with: {login_email}")
        print("Then add KB, chat credits, and outbound phone on tenant 'Advancall Website Demo'.")
        print("Voice calls require tenant.outbound_phone_number and public WEBHOOK_BASE_URL.")
        print("Set DEMO_PUBLIC_ENABLED=true after pasting the vars above and restarting the API.")
        print()
        print("Run: python scripts/seed_demo_catalog.py  (Advancall packages, KB, chat branding)")
    finally:
        db.close()


if __name__ == "__main__":
    main()
