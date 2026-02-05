import asyncio
import json
from datetime import datetime

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.storage import storage

router = APIRouter(tags=["websocket"])


class ConnectionManager:
    """Manages WebSocket connections per asset."""

    def __init__(self):
        self.active_connections: dict[str, list[WebSocket]] = {}

    async def connect(self, websocket: WebSocket, asset: str) -> None:
        await websocket.accept()
        if asset not in self.active_connections:
            self.active_connections[asset] = []
        self.active_connections[asset].append(websocket)

    def disconnect(self, websocket: WebSocket, asset: str) -> None:
        if asset in self.active_connections:
            if websocket in self.active_connections[asset]:
                self.active_connections[asset].remove(websocket)
            if not self.active_connections[asset]:
                del self.active_connections[asset]

    async def broadcast(self, asset: str, message: dict) -> None:
        if asset not in self.active_connections:
            return

        disconnected = []
        for websocket in self.active_connections[asset]:
            try:
                await websocket.send_json(message)
            except Exception:
                disconnected.append(websocket)

        for ws in disconnected:
            self.disconnect(ws, asset)

    def get_connection_count(self, asset: str) -> int:
        return len(self.active_connections.get(asset, []))


manager = ConnectionManager()


def on_price_added(asset: str) -> None:
    """Callback for storage to notify WebSocket clients of new data."""
    record = storage.get_latest(asset)
    if record is None:
        return

    message = {
        "type": "price_update",
        "asset": record.asset,
        "price": record.price,
        "timestamp": record.timestamp.isoformat(),
        "source": record.source,
    }

    loop = asyncio.get_event_loop()
    if loop.is_running():
        asyncio.create_task(manager.broadcast(asset, message))


storage.register_callback(on_price_added)


@router.websocket("/ws/prices/{asset}")
async def websocket_prices(websocket: WebSocket, asset: str):
    """
    WebSocket endpoint for real-time price streaming.

    Sends price updates for the specified asset as they arrive.
    Message format:
    {
        "type": "price_update",
        "asset": "bitcoin",
        "price": 67432.50,
        "timestamp": "2024-01-15T10:30:00Z",
        "source": "exchange_a"
    }
    """
    asset = asset.lower().strip()
    await manager.connect(websocket, asset)

    latest = storage.get_latest(asset)
    if latest:
        await websocket.send_json({
            "type": "initial",
            "asset": latest.asset,
            "price": latest.price,
            "timestamp": latest.timestamp.isoformat(),
            "source": latest.source,
        })

    try:
        while True:
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
                if message.get("type") == "ping":
                    await websocket.send_json({"type": "pong"})
            except json.JSONDecodeError:
                await websocket.send_json({"type": "error", "message": "Invalid JSON"})
    except WebSocketDisconnect:
        manager.disconnect(websocket, asset)
