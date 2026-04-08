"""WhatsApp Business Cloud API service."""
import logging
from typing import Optional

import httpx

logger = logging.getLogger(__name__)

GRAPH_API_VERSION = "v18.0"
GRAPH_BASE = f"https://graph.facebook.com/{GRAPH_API_VERSION}"


class WhatsAppService:
    def __init__(self, phone_number_id: str, access_token: str):
        self.phone_number_id = phone_number_id
        self.access_token = access_token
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

    async def send_text_message(self, to: str, message: str) -> dict:
        payload = {
            "messaging_product": "whatsapp",
            "to": to,
            "type": "text",
            "text": {"body": message},
        }
        return await self._send(payload)

    async def send_product_message(
        self,
        to: str,
        name: str,
        description: str,
        price: Optional[float] = None,
        currency: str = "USD",
        image_url: Optional[str] = None,
    ) -> dict:
        body_text = f"*{name}*\n{description or ''}"
        if price is not None:
            body_text += f"\n\nPrice: {currency} {price:.2f}"

        if image_url:
            payload = {
                "messaging_product": "whatsapp",
                "to": to,
                "type": "image",
                "image": {
                    "link": image_url,
                    "caption": body_text,
                },
            }
        else:
            payload = {
                "messaging_product": "whatsapp",
                "to": to,
                "type": "text",
                "text": {"body": body_text},
            }
        return await self._send(payload)

    async def send_welcome_message(
        self,
        to: str,
        tenant_name: str,
        products: list,
    ) -> list[dict]:
        results = []
        greeting = f"👋 Hi! Welcome to *{tenant_name}*. Here are our products:"
        results.append(await self.send_text_message(to, greeting))

        for p in products[:10]:
            result = await self.send_product_message(
                to=to,
                name=p.get("name", ""),
                description=p.get("description", ""),
                price=p.get("price"),
                currency=p.get("currency", "USD"),
                image_url=p.get("image_url"),
            )
            results.append(result)

        results.append(await self.send_text_message(
            to,
            "Reply with a product name or any question — we're happy to help! 🙂",
        ))
        return results
