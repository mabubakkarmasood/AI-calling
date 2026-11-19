"""Shared Advancall marketing + KB copy for the public website demo tenant."""
from __future__ import annotations

from decimal import Decimal

ADVANCALL_COMPANY_NAME = "Advancall"
ADVANCALL_STORE_DOMAIN = "https://www.advancall.com"
ADVANCALL_CHECKOUT_BASE = "https://www.advancall.com/register"

ADVANCALL_COMPANY_DESCRIPTION = """
Advancall is an enterprise AI calling and chat platform. We sell subscription packages
that include outbound and inbound AI voice agents, WhatsApp commerce, embeddable web chat,
campaign automation, CRM integrations (HubSpot, Zoho, Salesforce, Brevo), and usage-based
add-ons for minutes, tokens, and catalog SKUs.

The public website live demo uses the same chat stack as customer embed widgets: Customer
Support for policies and help, Ecommerce Order Taker for package discovery and checkout links.
Voice demos use eight specialized AI agents (Marketing Pro, Cold Caller, etc.) on the Call tab.
""".strip()

# Mirrors website pricing (frontend/src/website/data/homeContent.ts) - update both if pricing changes.
PACKAGE_PRODUCTS: list[dict] = [
    {
        "store_product_id": "advancall-starter",
        "name": "Advancall Starter",
        "brand": "Advancall",
        "description": (
            "For small teams launching their first AI voice workflows. Includes 1,000 AI minutes per month, "
            "2 concurrent voice agents, WhatsApp catalog chat, basic campaign automation, and email support."
        ),
        "image_url": "https://images.unsplash.com/photo-1551434678-e076c223a692?w=800&q=80",
        "store_url": "https://www.advancall.com/register?plan=starter",
        "price": Decimal("99.00"),
        "discount_price": Decimal("79.00"),
        "currency": "USD",
        "category": "Subscription",
        "audience": "unisex",
        "color": "Indigo",
        "color_hex": "#6366f1",
        "size": "Monthly",
        "cup_size": None,
        "meta_keywords": "starter,package,subscription,voice,whatsapp,smb",
        "sort_order": 1,
        "image_vision_metadata": {"labels": ["saas", "subscription", "starter"], "dominant_color": "#6366f1"},
    },
    {
        "store_product_id": "advancall-growth",
        "name": "Advancall Growth",
        "brand": "Advancall",
        "description": (
            "For scaling sales and support teams with high call volume. Includes 10,000 AI minutes per month, "
            "10 concurrent voice agents, WhatsApp image search, CRM sync (Zoho, HubSpot), and priority support."
        ),
        "image_url": "https://images.unsplash.com/photo-1460925895917-afdab827c52f?w=800&q=80",
        "store_url": "https://www.advancall.com/register?plan=growth",
        "price": Decimal("299.00"),
        "discount_price": Decimal("239.00"),
        "currency": "USD",
        "category": "Subscription",
        "audience": "unisex",
        "color": "Blue",
        "color_hex": "#2563eb",
        "size": "Monthly",
        "cup_size": None,
        "meta_keywords": "growth,package,crm,hubspot,zoho,scale",
        "sort_order": 2,
        "image_vision_metadata": {"labels": ["analytics", "growth", "crm"], "dominant_color": "#2563eb"},
    },
    {
        "store_product_id": "advancall-enterprise",
        "name": "Advancall Enterprise",
        "brand": "Advancall",
        "description": (
            "For contact centers, resellers, and mission-critical deployments. Unlimited concurrent agents, "
            "dedicated infrastructure options, Salesforce and custom integrations, SSO, audit logs, custom retention, "
            "and 24/7 SLA with onboarding."
        ),
        "image_url": "https://images.unsplash.com/photo-1556761175-b413da4baf72?w=800&q=80",
        "store_url": "https://www.advancall.com/contact",
        "price": None,
        "discount_price": None,
        "currency": "USD",
        "category": "Subscription",
        "audience": "unisex",
        "color": "Slate",
        "color_hex": "#0f172a",
        "size": "Custom",
        "cup_size": None,
        "meta_keywords": "enterprise,salesforce,sso,sla,custom",
        "sort_order": 3,
        "image_vision_metadata": {"labels": ["enterprise", "team", "security"], "dominant_color": "#0f172a"},
    },
    {
        "store_product_id": "addon-ai-minutes-5k",
        "name": "5,000 AI Minutes Add-on",
        "brand": "Advancall",
        "description": (
            "Top-up pack for outbound and inbound AI voice minutes. Applies to any active Advancall subscription."
        ),
        "image_url": "https://images.unsplash.com/photo-1579621970563-ebec7560ff3e?w=800&q=80",
        "store_url": "https://www.advancall.com/register",
        "price": Decimal("149.00"),
        "discount_price": None,
        "currency": "USD",
        "category": "Add-on",
        "audience": "unisex",
        "color": "Green",
        "color_hex": "#22c55e",
        "size": "5000 min",
        "cup_size": None,
        "meta_keywords": "addon,minutes,voice,top-up",
        "sort_order": 4,
        "image_vision_metadata": {"labels": ["phone", "billing"], "dominant_color": "#22c55e"},
    },
    {
        "store_product_id": "addon-chat-tokens-1m",
        "name": "1M Chat Tokens Add-on",
        "brand": "Advancall",
        "description": (
            "Extra embed and WhatsApp chat tokens for Customer Support and Ecommerce agents. "
            "Ideal for high-traffic marketing sites."
        ),
        "image_url": "https://images.unsplash.com/photo-1526374965328-7f61d4dc18c5?w=800&q=80",
        "store_url": "https://www.advancall.com/register",
        "price": Decimal("89.00"),
        "discount_price": Decimal("69.00"),
        "currency": "USD",
        "category": "Add-on",
        "audience": "unisex",
        "color": "Teal",
        "color_hex": "#14b8a6",
        "size": "1M tokens",
        "cup_size": None,
        "meta_keywords": "chat,tokens,embed,whatsapp,support",
        "sort_order": 5,
        "image_vision_metadata": {"labels": ["chat", "tokens"], "dominant_color": "#14b8a6"},
    },
]

SUPPORT_KB_TEXT = """
# Advancall - Customer Support Knowledge Base (Website Demo)

## What we sell
Advancall sells AI voice and chat automation for businesses: subscription packages (Starter, Growth, Enterprise),
usage add-ons (AI minutes, chat tokens), and eight specialized voice AI agents for sales and support workflows.

## Packages (summary)
- **Starter ($99/mo, $79/mo billed yearly):** 1,000 AI minutes/month, 2 concurrent voice agents, WhatsApp catalog chat, basic campaigns, email support.
- **Growth ($299/mo, $239/mo yearly):** 10,000 AI minutes/month, 10 concurrent agents, WhatsApp image search, HubSpot & Zoho CRM sync, priority support.
- **Enterprise (custom pricing):** Unlimited concurrent agents, Salesforce & custom integrations, SSO, audit logs, custom retention, 24/7 SLA and onboarding.

## Free trial & signup
Create an account at https://www.advancall.com/register to explore core features. Enterprise buyers should contact sales via the website contact page.

## Channels we support
Phone (Twilio voice), WhatsApp Business API, embeddable website chat, and email campaigns - all from one tenant dashboard.

## Common support topics
- **Billing:** Manage plans and add-ons under Billing in the app. Stripe handles secure checkout.
- **Phone numbers:** Outbound numbers can be auto-provisioned on eligible subscriptions or configured in Settings.
- **Integrations:** Connect HubSpot, Zoho, Salesforce, or Brevo from Integrations in the workspace.
- **Knowledge base:** Upload PDF/DOCX/TXT to train Customer Support and calling agents per project.
- **WhatsApp:** Requires Meta Business verification and approved templates for outbound welcome messages.

## Refunds & cancellations
Subscription changes take effect per your billing period. Contact support through the app or website contact form for billing disputes; enterprise SLAs define response times.

## Security & privacy
Tenant isolation, encrypted integration credentials, role-based access, and audit logs. Enterprise plans support custom data retention.

## Parent company
Advancall is offered by The Advantech (https://www.theadvantech.com/).

## Website live demo
The marketing site /demo page uses this same support agent for chat - no separate chatbot product is required for the public website.
""".strip()

ECOMMERCE_KB_TEXT = """
# Advancall Packages & Add-ons (Catalog Knowledge)

Use this catalog when shoppers ask what Advancall sells, pricing, plans, or "what do you offer".

## Products in catalog
1. **Advancall Starter** - entry subscription for first AI voice workflows (see Starter features in support KB).
2. **Advancall Growth** - high-volume sales & support teams; includes CRM sync.
3. **Advancall Enterprise** - custom pricing; contact sales.
4. **5,000 AI Minutes Add-on** - voice minute top-up.
5. **1M Chat Tokens Add-on** - embed/WhatsApp chat capacity top-up.

## Shopping intents
- "what do you sell" -> recommend Starter for small teams, Growth for scale, Enterprise for custom needs; mention add-ons for extra minutes/tokens.
- "pricing" -> quote Starter $99/mo and Growth $299/mo; Enterprise is custom.
- "compare plans" -> contrast minute limits, concurrent agents, and CRM features.
- "buy" / "sign up" -> share store_url / register link on the product card.

## Checkout
Direct users to https://www.advancall.com/register or the product Buy now link. This demo catalog mirrors public pricing on the marketing site.

## Not sold here
Advancall does not sell physical goods on the demo site - only software subscriptions and add-ons.
""".strip()
