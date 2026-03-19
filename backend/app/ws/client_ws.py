"""
WebSocket handler for frontend clients.

Subscribes to Redis pub/sub channels and forwards messages to connected
browser clients. This is the bridge between the high-frequency backend
pipeline and the React frontend.

Protocol:
  Client connects -> subscribes to symbol(s)
  Server pushes: candle updates, matrix updates, alerts
  Client can send: { "action": "subscribe", "symbol": "NSE:NIFTY50-INDEX" }
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Optional

from fastapi import WebSocket, WebSocketDisconnect

from app.config import settings
from app.services.redis_bus import redis_bus

logger = logging.getLogger(__name__)


class ConnectionManager:
    """
    Manages WebSocket connections from frontend clients.

    Each client subscribes to specific symbols and receives
    filtered updates via Redis pub/sub.
    """

    def __init__(self) -> None:
        # ws_id -> WebSocket
        self._connections: dict[str, WebSocket] = {}
        # ws_id -> set of subscribed symbols
        self._subscriptions: dict[str, set[str]] = {}
        self._counter = 0
        self._redis_subscribed = False

    async def connect(self, websocket: WebSocket) -> str:
        """Accept a new WebSocket connection and return its ID."""
        await websocket.accept()
        self._counter += 1
        ws_id = f"client_{self._counter}"
        self._connections[ws_id] = websocket
        self._subscriptions[ws_id] = set()

        # Set up Redis subscription on first client
        if not self._redis_subscribed:
            await self._subscribe_redis()
            self._redis_subscribed = True

        logger.info("Client %s connected (%d total)", ws_id, len(self._connections))
        return ws_id

    def disconnect(self, ws_id: str) -> None:
        """Remove a disconnected client."""
        self._connections.pop(ws_id, None)
        self._subscriptions.pop(ws_id, None)
        logger.info("Client %s disconnected (%d remaining)", ws_id, len(self._connections))

    async def handle_message(self, ws_id: str, message: str) -> None:
        """Handle incoming message from client."""
        try:
            data = json.loads(message)
            action = data.get("action")

            if action == "subscribe":
                symbol = data.get("symbol", "")
                if symbol:
                    self._subscriptions.setdefault(ws_id, set()).add(symbol)
                    logger.info("Client %s subscribed to %s", ws_id, symbol)

                    # Send initial data
                    cached = await redis_bus.cache_get(f"dashboard:{symbol}")
                    if cached:
                        ws = self._connections.get(ws_id)
                        if ws:
                            await ws.send_json({
                                "type": "initial_data",
                                "symbol": symbol,
                                "data": cached,
                            })

            elif action == "unsubscribe":
                symbol = data.get("symbol", "")
                subs = self._subscriptions.get(ws_id, set())
                subs.discard(symbol)

        except (json.JSONDecodeError, KeyError):
            logger.warning("Invalid message from %s: %s", ws_id, message[:100])

    async def _subscribe_redis(self) -> None:
        """Subscribe to all trading Redis channels."""
        channels = [
            settings.redis_channel_candles,
            settings.redis_channel_signals,
            settings.redis_channel_oi,
            settings.redis_channel_alerts,
        ]
        for channel in channels:
            await redis_bus.subscribe(channel, self._on_redis_message)

    async def _on_redis_message(self, channel: str, data: dict) -> None:
        """Forward Redis messages to relevant WebSocket clients."""
        symbol = data.get("symbol", data.get("data", {}).get("symbol", ""))

        # Determine message type for frontend
        if channel == settings.redis_channel_alerts:
            msg_type = "alert"
        elif channel == settings.redis_channel_signals:
            msg_type = "signal"
        elif channel == settings.redis_channel_oi:
            msg_type = "oi_update"
        elif channel == settings.redis_channel_candles:
            msg_type = "candle_update"
        else:
            msg_type = "update"

        payload = json.dumps({
            "type": msg_type,
            "channel": channel,
            "data": data,
        })

        # Broadcast to relevant clients
        disconnected: list[str] = []
        for ws_id, ws in self._connections.items():
            subs = self._subscriptions.get(ws_id, set())
            # Send if client subscribed to this symbol or if it's a broadcast alert
            if symbol in subs or channel == settings.redis_channel_alerts or not symbol:
                try:
                    await ws.send_text(payload)
                except Exception:
                    disconnected.append(ws_id)

        for ws_id in disconnected:
            self.disconnect(ws_id)

    @property
    def connection_count(self) -> int:
        return len(self._connections)


# Singleton
ws_manager = ConnectionManager()
