"""
Non-blocking Fyers WebSocket connections for data_ws and order_ws.

Architecture:
  - data_ws: Real-time 1m OHLCV tick stream
  - order_ws: Order status updates
  - Both publish to Redis channels for decoupled consumption
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Optional

from app.auth.fyers_auth import token_manager
from app.config import settings
from app.services.redis_bus import redis_bus

logger = logging.getLogger(__name__)


class FyersDataWS:
    """
    Manages the Fyers data_ws WebSocket for real-time market data.

    Uses the fyers_apiv3 data_ws interface running in a background thread
    to avoid blocking the asyncio event loop, then bridges ticks into
    the async Redis pub/sub pipeline.
    """

    def __init__(self) -> None:
        self._running = False
        self._task: Optional[asyncio.Task[None]] = None
        self._ws_client: Any = None

    async def start(self, symbols: list[str]) -> None:
        """Start data WebSocket connection in background."""
        if not token_manager.is_authenticated:
            logger.error("Cannot start data_ws: not authenticated")
            return

        self._running = True
        self._task = asyncio.create_task(self._run(symbols))
        logger.info("Fyers data_ws starting for %s", symbols)

    async def _run(self, symbols: list[str]) -> None:
        """
        Run the Fyers data_ws in a thread executor.

        The fyers_apiv3 SDK uses synchronous WebSocket internally,
        so we run it in a thread and bridge callbacks to async via
        loop.call_soon_threadsafe.
        """
        loop = asyncio.get_running_loop()

        def on_tick(tick_data: dict) -> None:
            """Called by fyers SDK on each tick — runs in SDK thread."""
            asyncio.run_coroutine_threadsafe(
                self._handle_tick(tick_data), loop
            )

        def on_error(error: Any) -> None:
            logger.error("data_ws error: %s", error)

        def on_close() -> None:
            logger.warning("data_ws connection closed")
            if self._running:
                asyncio.run_coroutine_threadsafe(self._reconnect(symbols), loop)

        def on_open() -> None:
            logger.info("data_ws connected")

        try:
            from fyers_apiv3.FyersWebsocket import data_ws

            access_token = f"{settings.fyers_app_id}:{token_manager.access_token}"

            self._ws_client = data_ws.FyersDataSocket(
                access_token=access_token,
                log_path="",
                litemode=False,
                write_to_file=False,
                reconnect=True,
                on_ticks=on_tick,
                on_error=on_error,
                on_close=on_close,
                on_open=on_open,
            )

            # Subscribe to symbols — runs blocking in thread
            data_type = "SymbolUpdate"
            self._ws_client.subscribe(symbols=symbols, data_type=data_type)
            await loop.run_in_executor(None, self._ws_client.keep_running)

        except ImportError:
            logger.warning("fyers_apiv3 not installed — running in mock mode")
            await self._mock_tick_stream(symbols)
        except Exception:
            logger.exception("data_ws failed")
            if self._running:
                await asyncio.sleep(5)
                await self._reconnect(symbols)

    async def _mock_tick_stream(self, symbols: list[str]) -> None:
        """Generate mock ticks for development/testing."""
        import random

        base_prices = {s: 20000.0 + random.random() * 5000 for s in symbols}

        while self._running:
            for symbol in symbols:
                price = base_prices[symbol]
                delta = (random.random() - 0.5) * 20
                price += delta
                base_prices[symbol] = price

                tick = {
                    "symbol": symbol,
                    "timestamp": int(time.time()),
                    "open": round(price - abs(delta), 2),
                    "high": round(price + abs(delta) * 1.5, 2),
                    "low": round(price - abs(delta) * 1.5, 2),
                    "close": round(price, 2),
                    "volume": random.randint(1000, 50000),
                    "type": "1m",
                }
                await self._handle_tick(tick)

            await asyncio.sleep(1)  # Simulate 1-second tick rate

    async def _handle_tick(self, tick_data: dict) -> None:
        """Process incoming tick and publish to Redis."""
        try:
            await redis_bus.publish(settings.redis_channel_candles, {
                "event": "tick",
                "data": tick_data,
                "timestamp": int(time.time()),
            })
        except Exception:
            logger.exception("Failed to publish tick to Redis")

    async def _reconnect(self, symbols: list[str]) -> None:
        """Reconnect after disconnect."""
        logger.info("Reconnecting data_ws in 5 seconds...")
        await asyncio.sleep(5)
        if self._running:
            self._task = asyncio.create_task(self._run(symbols))

    async def stop(self) -> None:
        """Stop the WebSocket connection."""
        self._running = False
        if self._ws_client:
            try:
                self._ws_client.unsubscribe()
            except Exception:
                pass
        if self._task:
            self._task.cancel()


class FyersOrderWS:
    """
    Manages the Fyers order_ws WebSocket for real-time order updates.
    """

    def __init__(self) -> None:
        self._running = False
        self._task: Optional[asyncio.Task[None]] = None

    async def start(self) -> None:
        """Start order WebSocket connection."""
        if not token_manager.is_authenticated:
            logger.error("Cannot start order_ws: not authenticated")
            return

        self._running = True
        self._task = asyncio.create_task(self._run())
        logger.info("Fyers order_ws starting")

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()

        def on_order_update(data: dict) -> None:
            asyncio.run_coroutine_threadsafe(
                self._handle_order(data), loop
            )

        def on_error(error: Any) -> None:
            logger.error("order_ws error: %s", error)

        try:
            from fyers_apiv3.FyersWebsocket import order_ws

            access_token = f"{settings.fyers_app_id}:{token_manager.access_token}"

            ws = order_ws.FyersOrderSocket(
                access_token=access_token,
                write_to_file=False,
                log_path="",
                on_order=on_order_update,
                on_error=on_error,
            )
            ws.subscribe(data_type="OnOrders")
            await loop.run_in_executor(None, ws.keep_running)

        except ImportError:
            logger.warning("fyers_apiv3 not installed — order_ws mock mode")
            while self._running:
                await asyncio.sleep(60)
        except Exception:
            logger.exception("order_ws failed")
            if self._running:
                await asyncio.sleep(5)
                await self._run()

    async def _handle_order(self, data: dict) -> None:
        """Publish order update to Redis."""
        await redis_bus.publish(settings.redis_channel_orders, {
            "event": "order_update",
            "data": data,
            "timestamp": int(time.time()),
        })

    async def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()


# Singletons
data_ws = FyersDataWS()
order_ws = FyersOrderWS()
