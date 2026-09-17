"""Resolve WhatsApp welcome template settings (project/tenant, then env fallback)."""

from app.config import Settings


def resolve_welcome_template(model, settings: Settings) -> tuple[str, str]:
    name = (getattr(model, "whatsapp_welcome_template_name", None) or "").strip()
    lang = (getattr(model, "whatsapp_welcome_template_language", None) or "").strip()
    if not name:
        name = (settings.WHATSAPP_EMBED_WELCOME_TEMPLATE or "").strip()
    if not lang:
        lang = (settings.WHATSAPP_EMBED_WELCOME_TEMPLATE_LANGUAGE or "en").strip() or "en"
    return name, lang
