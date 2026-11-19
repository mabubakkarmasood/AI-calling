"""WhatsApp Business Cloud API service.

Product cards use Meta's interactive CTA URL message (image header + body + one button).
WhatsApp cannot POST to add-to-cart - Buy now always opens a GET URL (cart or checkout page).
Embed chat uses the same catalog settings but can POST when the pattern starts with POST|.
Website embed outbound first contact must use an approved Meta message template (Live mode).
"""
import logging
import re
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

GRAPH_API_VERSION = "v18.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"
_MEDIA_UPLOAD_ERROR = "131053"


def normalize_whatsapp_recipient(phone: str, default_country: str | None = None) -> str:
    """Meta Cloud API expects digits only with country code (no + or spaces).

    Customers type their number the local way, so the store's country decides
    which calling code replaces a leading trunk 0.
    """
    from app.utils.phone_regions import normalize_whatsapp_to

    return normalize_whatsapp_to(phone, default_country)


def _is_whatsapp_image_url(url: str | None) -> bool:
    """Meta must fetch a public HTTPS image; broken links cause error 131053."""
    u = (url or "").strip()
    if not u:
        return False
    lower = u.lower()
    if not lower.startswith("https://"):
        return False
    if any(x in lower for x in ("localhost", "127.0.0.1", "0.0.0.0")):
        return False
    return True


class WhatsAppService:
    def __init__(
        self,
        phone_number_id: str,
        access_token: str,
        default_country: str | None = None,
    ):
        self.phone_number_id = phone_number_id
        self.access_token = access_token
        self.default_country = default_country
        self.messages_url = f"{GRAPH_BASE}/{phone_number_id}/messages"
        self.headers = {
            "Authorization": f"Bearer {access_token}",
            "Content-Type": "application/json",
        }

    async def _send(self, payload: dict) -> dict:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(self.messages_url, json=payload, headers=self.headers)
            if resp.status_code not in (200, 201):
                logger.error(f"WhatsApp API error {resp.status_code}: {resp.text}")
                raise Exception(f"WhatsApp API error: {resp.text}")
            return resp.json()

    @staticmethod
    def _is_media_upload_error(exc: Exception) -> bool:
        text = str(exc)
        return _MEDIA_UPLOAD_ERROR in text or "Media upload error" in text

    async def send_text_message(self, to: str, message: str) -> dict:
        payload = {
            "messaging_product": "whatsapp",
            "to": normalize_whatsapp_recipient(to, self.default_country),
            "type": "text",
            "text": {"body": message},
        }
        return await self._send(payload)

    async def send_typing_indicator(self, message_id: str) -> dict | None:
        """Mark the inbound message read and show typing while we generate."""
        wamid = (message_id or "").strip()
        if not wamid:
            return None
        payload = {
            "messaging_product": "whatsapp",
            "status": "read",
            "message_id": wamid,
            "typing_indicator": {"type": "text"},
        }
        return await self._send(payload)

    async def send_template_message(
        self,
        to: str,
        template_name: str,
        language_code: str = "en",
        body_parameters: list[str] | None = None,
    ) -> dict:
        """Send an approved Meta template (required for business-initiated first contact)."""
        template: dict = {
            "name": template_name,
            "language": {"code": language_code or "en"},
        }
        if body_parameters:
            template["components"] = [
                {
                    "type": "body",
                    "parameters": [{"type": "text", "text": p[:1000]} for p in body_parameters],
                }
            ]
        payload = {
            "messaging_product": "whatsapp",
            "to": normalize_whatsapp_recipient(to, self.default_country),
            "type": "template",
            "template": template,
        }
        return await self._send(payload)

    async def send_product_message(
        self,
        to: str,
        name: str,
        description: str,
        price: Optional[float] = None,
        discount_price: Optional[float] = None,
        currency: str = "USD",
        image_url: Optional[str] = None,
        store_url: Optional[str] = None,
        checkout_url: Optional[str] = None,
        buy_now_label: str = "Buy now",
        color: Optional[str] = None,
        size: Optional[str] = None,
        cup_size: Optional[str] = None,
    ) -> dict:
        """Product card: CTA Buy now opens product store page when checkout_url set."""
        if checkout_url and str(checkout_url).strip():
            return await self.send_buy_now_cta(
                to=to,
                body_text=self._product_body_text(
                    name, description, price, currency, color, size, cup_size,
                    discount_price=discount_price,
                ),
                button_label=buy_now_label or "Buy now",
                checkout_url=str(checkout_url).strip(),
                image_url=image_url,
            )
        body_text = self._product_body_text(
            name, description, price, currency, color, size, cup_size,
            discount_price=discount_price,
        )
        if store_url and str(store_url).strip():
            body_text += f"\n\nLink: {str(store_url).strip()}"

        safe_image = image_url if _is_whatsapp_image_url(image_url) else None
        if safe_image:
            payload = {
                "messaging_product": "whatsapp",
                "to": to,
                "type": "image",
                "image": {
                    "link": safe_image,
                    "caption": body_text,
                },
            }
            try:
                return await self._send(payload)
            except Exception as exc:
                if self._is_media_upload_error(exc):
                    logger.warning("WhatsApp image failed for %s, sending text only", name)
                else:
                    raise

        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": body_text},
        }
        return await self._send(payload)

    @staticmethod
    def _truncate_description(description: str, *, max_lines: int = 2, max_chars: int = 180) -> str:
        """Match embed card: up to two lines of description."""
        raw = (description or "").strip()
        if not raw:
            return ""
        lines = [ln.strip() for ln in raw.splitlines() if ln.strip()]
        text = " ".join(lines[:max_lines]) if lines else raw
        if len(lines) > max_lines or len(text) > max_chars:
            cut = text[:max_chars]
            if " " in cut:
                cut = cut.rsplit(" ", 1)[0]
            text = cut.rstrip(".,;:") + "..."
        return text

    @staticmethod
    def _format_price(price: float, currency: str) -> str:
        code = (currency or "USD").upper().strip()
        try:
            return f"{code} {price:,.2f}"
        except Exception:
            return f"{code} {price:.2f}"

    @staticmethod
    def _has_sale_price(
        price: Optional[float],
        discount_price: Optional[float],
    ) -> bool:
        return (
            discount_price is not None
            and price is not None
            and discount_price > 0
            and discount_price < price
        )

    @staticmethod
    def _format_price_line(
        price: Optional[float],
        currency: str,
        *,
        discount_price: Optional[float] = None,
    ) -> str | None:
        """Embed-style pricing: strikethrough list + bold sale when on discount."""
        if WhatsAppService._has_sale_price(price, discount_price):
            list_label = WhatsAppService._format_price(float(price), currency)
            sale_label = WhatsAppService._format_price(float(discount_price), currency)
            return f"~{list_label}~ *{sale_label}*"
        if price is not None:
            return WhatsAppService._format_price(float(price), currency)
        return None

    @staticmethod
    def _product_body_text(
        name: str,
        description: str,
        price: Optional[float],
        currency: str,
        color: Optional[str] = None,
        size: Optional[str] = None,
        cup_size: Optional[str] = None,
        *,
        discount_price: Optional[float] = None,
    ) -> str:
        """Same fields as embed card: name, 2-line description, price, In Stock."""
        desc = WhatsAppService._truncate_description(description)
        body_text = f"*{name}*"
        variant_parts = [p for p in [(color or "").strip(), (size or "").strip(), (cup_size or "").strip()] if p]
        if variant_parts:
            body_text += f"\n{' | '.join(variant_parts)}"
        if desc:
            body_text += f"\n{desc}"
        price_line = WhatsAppService._format_price_line(
            price, currency, discount_price=discount_price,
        )
        if price_line:
            body_text += f"\n\n{price_line}"
        body_text += "\n\nIn Stock"
        return body_text[:1024]

    async def send_buy_now_cta(
        self,
        to: str,
        body_text: str,
        button_label: str,
        checkout_url: str,
        image_url: Optional[str] = None,
    ) -> dict:
        """WhatsApp interactive CTA URL - opens merchant checkout in in-app browser."""
        interactive: dict = {
            "type": "cta_url",
            "body": {"text": (body_text or "View product")[:1024]},
            "action": {
                "name": "cta_url",
                "parameters": {
                    "display_text": (button_label or "Buy now")[:20],
                    "url": checkout_url[:2000],
                },
            },
        }
        if image_url and str(image_url).strip() and _is_whatsapp_image_url(image_url):
            interactive["header"] = {
                "type": "image",
                "image": {"link": str(image_url).strip()},
            }
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "interactive",
            "interactive": interactive,
        }
        try:
            return await self._send(payload)
        except Exception as exc:
            if interactive.get("header") and self._is_media_upload_error(exc):
                logger.warning("WhatsApp CTA image failed, retrying without image header")
                interactive_no_img = {k: v for k, v in interactive.items() if k != "header"}
                payload["interactive"] = interactive_no_img
                return await self._send(payload)
            raise

    async def send_welcome_message(
        self,
        to: str,
        tenant_name: str,
        products: list,
    ) -> list[dict]:
        results = []
        greeting = f"Hi! Welcome to *{tenant_name}*. Here are our products:"
        results.append(await self.send_text_message(to, greeting))

        for p in products[:5]:
            result = await self.send_product_message(
                to=to,
                name=p.get("name", ""),
                description=p.get("description", ""),
                price=p.get("price"),
                discount_price=p.get("discount_price"),
                currency=p.get("currency", "USD"),
                image_url=p.get("image_url"),
                store_url=p.get("store_url"),
                checkout_url=p.get("checkout_url"),
                buy_now_label=p.get("buy_now_label", "Buy now"),
                color=p.get("color"),
                size=p.get("size"),
                cup_size=p.get("cup_size"),
            )
            results.append(result)

        results.append(await self.send_text_message(
            to,
            "Reply with a product name or any question - we're happy to help!",
        ))
        return results
