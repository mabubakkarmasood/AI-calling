"""
WebSocket endpoint for real-time call status updates.
"""
import json
import logging
from typing import Dict, Set
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from jose import JWTError, jwt

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()
router = APIRouter()

# Store active connections per tenant
active_connections: Dict[str, Set[WebSocket]] = {}


class ConnectionManager:
    """Manages WebSocket connections per tenant."""

    async def connect(self, websocket: WebSocket, tenant_id: str):
        await websocket.accept()
        if tenant_id not in active_connections:
            active_connections[tenant_id] = set()
        active_connections[tenant_id].add(websocket)
        logger.info(f"WebSocket connected for tenant {tenant_id}")

    def disconnect(self, websocket: WebSocket, tenant_id: str):
        if tenant_id in active_connections:
            active_connections[tenant_id].discard(websocket)
            if not active_connections[tenant_id]:
                del active_connections[tenant_id]
        logger.info(f"WebSocket disconnected for tenant {tenant_id}")

    async def broadcast_to_tenant(self, tenant_id: str, message: dict):
        """Send a message to all connections for a tenant."""
        if tenant_id in active_connections:
            dead = set()
            for connection in active_connections[tenant_id]:
                try:
                    await connection.send_json(message)
                except Exception:
                    dead.add(connection)
            # Clean up dead connections
            for conn in dead:
                active_connections[tenant_id].discard(conn)


manager = ConnectionManager()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str = ""):
    """WebSocket endpoint for real-time updates."""
    # Authenticate via token
    tenant_id = None
    try:
        if token:
            payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
            tenant_id = payload.get("tenant_id")
    except JWTError:
        await websocket.close(code=4001, reason="Invalid token")
        return

    if not tenant_id:
        await websocket.close(code=4001, reason="Authentication required")
        return

    await manager.connect(websocket, tenant_id)
    try:
        while True:
            # Keep connection alive, listen for pings
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text("pong")
    except WebSocketDisconnect:
        manager.disconnect(websocket, tenant_id)


async def notify_call_update(tenant_id: str, call_data: dict):
    """Notify all connected clients about a call status update."""
    await manager.broadcast_to_tenant(tenant_id, {
        "type": "call_update",
        "data": call_data,
    })


async def notify_campaign_update(tenant_id: str, campaign_data: dict):
    """Notify about campaign status changes."""
    await manager.broadcast_to_tenant(tenant_id, {
        "type": "campaign_update",
        "data": campaign_data,
    })


async def notify_chat_message(tenant_id: str, payload: dict):
    """Notify dashboard about new chat messages or conversation updates."""
    await manager.broadcast_to_tenant(tenant_id, {
        "type": "chat_update",
        "data": payload,
    })
