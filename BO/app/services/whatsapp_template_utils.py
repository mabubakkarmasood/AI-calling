"""Resolve WhatsApp welcome template settings (project/tenant, then env fallback)."""

from app.config import Settings

# Meta locale codes only (DB column is varchar(10)).
_LANGUAGE_ALIASES: dict[str, str] = {
    "english": "en",
    "english (us)": "en_US",
    "english us": "en_US",
    "english (uk)": "en_GB",
    "english uk": "en_GB",
}


def normalize_welcome_template_language(raw: str | None) -> str | None:
    text = (raw or "").strip()
    if not text:
        return None
    mapped = _LANGUAGE_ALIASES.get(text.lower())
    if mapped:
        return mapped
    if len(text) > 10:
        raise ValueError(
            "Template language must be a Meta locale code like en_US (max 10 characters), not a display name."
        )
    return text


def resolve_welcome_template(model, settings: Settings) -> tuple[str, str]:
    name = (getattr(model, "whatsapp_welcome_template_name", None) or "").strip()
    lang = (getattr(model, "whatsapp_welcome_template_language", None) or "").strip()
    if not name:
        name = (settings.WHATSAPP_EMBED_WELCOME_TEMPLATE or "").strip()
    if not lang:
        lang = (settings.WHATSAPP_EMBED_WELCOME_TEMPLATE_LANGUAGE or "en_US").strip() or "en_US"
    # Meta's sample hello_world is registered as en_US, not generic "en".
    if name == "hello_world" and lang.lower() in ("en", "english"):
        lang = "en_US"
    return name, lang
