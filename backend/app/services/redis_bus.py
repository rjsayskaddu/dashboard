"""
Redis pub/sub bus — decouples high-frequency data ingestion from frontend delivery.

Architecture:
  [Fyers WS] -> ingest -> Redis PUBLISH -> [FastAPI WS handler] -> Frontend

Channels:
  trading:candles   - Resampled OHLCV data
  trading:signals   - Trading signals (rejection, divergence, EMA cross)
  trading:oi        - Open Interest profile updates
  trading:orders    - Order status updates
  trading:alerts    - Critical alerts requiring immediate push
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Callable, Coroutine, Optional

import redis.asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)

# Type alias for subscription callbacks
SubscriptionCallback = Callable[[str, dict], Coroutine[Any, Any, None]]


class RedisBus:
    """
    Async Redis pub/sub bus for inter-process communication.

    Provides:
    - publish(): Fire-and-forget message publishing
    - subscribe(): Register async callbacks for channels
    - cache_set/get(): Key-value caching for computed data
    """

    def __init__(self) -> None:
        self._pool: Optional[aioredis.Redis] = None
        self._pubsub: Optional[aioredis.client.PubSub] = None
        self._subscribers: dict[str, list[SubscriptionCallback]] = {}
        self._listener_task: Optional[asyncio.Task[None]] = None

    async def connect(self) -> aioredis.Redis:
        """Initialize Redis connection pool."""
        self._pool = aioredis.from_url(
            settings.redis_url,
            decode_responses=True,
            max_connections=20,
        )
        await self._pool.ping()
        logger.info("Redis bus connected: %s", settings.redis_url)
        return self._pool

    @property
    def client(self) -> aioredis.Redis:
        if not self._pool:
            raise RuntimeError("Redis bus not connected")
        return self._pool

    async def publish(self, channel: str, data: dict) -> None:
        """Publish JSON-serialized message to a channel."""
        if not self._pool:
            return
        message = json.dumps(data, default=str)
        await self._pool.publish(channel, message)

    async def subscribe(self, channel: str, callback: SubscriptionCallback) -> None:
        """Register an async callback for a channel."""
        if channel not in self._subscribers:
            self._subscribers[channel] = []
        self._subscribers[channel].append(callback)

        # Start listener if not running
        if self._listener_task is None or self._listener_task.done():
            self._listener_task = asyncio.create_task(self._listen())

    async def _listen(self) -> None:
        """Background listener that dispatches messages to registered callbacks."""
        try:
            if not self._pool:
                return
            self._pubsub = self._pool.pubsub()
            channels = list(self._subscribers.keys())
            if channels:
                await self._pubsub.subscribe(*channels)

            async for message in self._pubsub.listen():
                if message["type"] != "message":
                    continue
                channel = message["channel"]
                try:
                    data = json.loads(message["data"])
                except (json.JSONDecodeError, TypeError):
                    continue

                callbacks = self._subscribers.get(channel, [])
                for cb in callbacks:
                    try:
                        await cb(channel, data)
                    except Exception:
                        logger.exception("Error in subscriber callback for %s", channel)
        except asyncio.CancelledError:
            pass
        except Exception:
            logger.exception("Redis listener error, reconnecting in 5s")
            await asyncio.sleep(5)
            self._listener_task = asyncio.create_task(self._listen())

    async def cache_set(self, key: str, data: dict, ttl: int = 300) -> None:
        """Cache JSON data with TTL (default 5 min)."""
        if self._pool:
            await self._pool.setex(key, ttl, json.dumps(data, default=str))

    async def cache_get(self, key: str) -> Optional[dict]:
        """Retrieve cached JSON data."""
        if not self._pool:
            return None
        raw = await self._pool.get(key)
        if raw:
            return json.loads(raw)
        return None

    async def disconnect(self) -> None:
        """Clean shutdown."""
        if self._listener_task:
            self._listener_task.cancel()
        if self._pubsub:
            await self._pubsub.unsubscribe()
            await self._pubsub.close()
        if self._pool:
            await self._pool.close()
        logger.info("Redis bus disconnected")


# Singleton
redis_bus = RedisBus()
