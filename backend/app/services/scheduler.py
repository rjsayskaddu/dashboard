"""
Async scheduler for periodic computation cycles.

Normal mode: Refresh every 3-5 minutes
  - Recompute indicators for all symbols/timeframes
  - Update OI profiles
  - Scan for rejection patterns

Critical mode: Immediate push when signal detected
  - Triggered by rejection engine or divergence detection
  - Bypasses the normal refresh cycle
"""

from __future__ import annotations

import asyncio
import logging
import time

from app.config import settings
from app.services.indicators import indicator_engine
from app.services.redis_bus import redis_bus
from app.services.rejection import rejection_engine
from app.services.resampler import resampler

logger = logging.getLogger(__name__)


class ComputeScheduler:
    """
    Manages the periodic computation cycle for all trading analytics.

    Publishes computed data to Redis for frontend consumption via WebSocket.
    """

    def __init__(self) -> None:
        self._running = False
        self._task: asyncio.Task[None] | None = None
        self._force_refresh = asyncio.Event()

    async def start(self) -> None:
        """Start the computation scheduler."""
        self._running = True
        self._task = asyncio.create_task(self._run())
        logger.info(
            "Compute scheduler started (interval: %ds)",
            settings.normal_refresh_interval,
        )

    async def _run(self) -> None:
        """Main scheduler loop."""
        while self._running:
            cycle_start = time.time()

            try:
                await self._compute_cycle()
            except Exception:
                logger.exception("Compute cycle failed")

            # Wait for next cycle or forced refresh
            elapsed = time.time() - cycle_start
            remaining = max(0, settings.normal_refresh_interval - elapsed)

            try:
                await asyncio.wait_for(
                    self._force_refresh.wait(),
                    timeout=remaining,
                )
                self._force_refresh.clear()
                logger.info("Forced refresh triggered")
            except asyncio.TimeoutError:
                pass  # Normal cycle timeout

    async def _compute_cycle(self) -> None:
        """Execute one full computation cycle."""
        logger.debug("Starting compute cycle")

        for symbol in settings.symbol_list:
            # 1. Compute confirmation matrix (EMAs, RSI, divergences)
            matrix = indicator_engine.compute_for_symbol(symbol)
            await redis_bus.publish(settings.redis_channel_signals, {
                "event": "matrix_update",
                "data": matrix.model_dump(),
            })

            # 2. Update OI profile
            await rejection_engine.update_oi_profile(symbol)

            # 3. Scan for rejection patterns across timeframes
            for tf in settings.timeframes:
                signals = await rejection_engine.scan_rejections(symbol, tf)
                if signals:
                    for signal in signals:
                        await redis_bus.publish(settings.redis_channel_signals, {
                            "event": "rejection",
                            "data": signal.model_dump(),
                        })
                        # Critical signal — force immediate refresh
                        if signal.confidence >= 0.7:
                            self.trigger_refresh()

            # 4. Check for divergences requiring immediate alert
            for cell in matrix.cells:
                if cell.divergence:
                    await redis_bus.publish(settings.redis_channel_alerts, {
                        "event": "divergence_alert",
                        "symbol": symbol,
                        "timeframe": cell.timeframe,
                        "type": cell.divergence.divergence_type.value,
                        "rsi": cell.rsi,
                        "timestamp": int(time.time()),
                    })

            # 5. Cache aggregated data for REST endpoints
            oi_profile = rejection_engine.get_oi_profile(symbol)
            pdl = rejection_engine.get_pdl(symbol)

            await redis_bus.cache_set(f"dashboard:{symbol}", {
                "matrix": matrix.model_dump(),
                "oi_profile": oi_profile.model_dump() if oi_profile else None,
                "pdl": pdl.model_dump() if pdl else None,
                "candles_5m": [
                    c.model_dump() for c in resampler.get_candles(symbol, 5)[-200:]
                ],
                "timestamp": int(time.time()),
            }, ttl=settings.max_refresh_interval)

        logger.debug("Compute cycle completed")

    def trigger_refresh(self) -> None:
        """Force an immediate refresh cycle (called on critical signals)."""
        self._force_refresh.set()

    async def stop(self) -> None:
        """Stop the scheduler."""
        self._running = False
        self._force_refresh.set()
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass


# Singleton
scheduler = ComputeScheduler()
