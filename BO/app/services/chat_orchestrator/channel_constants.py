"""Channel and preset isolation constants (shared by chat + voice orchestrators)."""

VOICE_ONLY_PRESETS = frozenset({
    "marketing_pro",
    "cold_caller",
    "warm_outreach",
    "consultant",
    "sales_ace",
    "executive",
})

CHAT_ONLY_PRESETS = frozenset({"customer_support", "ecommerce_order_taker"})

VOICE_CHANNELS = frozenset({"outbound_voice", "inbound_voice"})
CHAT_CHANNELS = frozenset({"embed", "whatsapp"})


def preset_allowed_on_channel(preset_id: str, channel: str) -> bool:
    pid = (preset_id or "").strip()
    ch = (channel or "").strip()
    if ch in CHAT_CHANNELS:
        return pid not in VOICE_ONLY_PRESETS
    if ch in VOICE_CHANNELS:
        return pid not in CHAT_ONLY_PRESETS
    return True
