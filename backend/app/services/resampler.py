"""
Async OHLCV resampling service.

Resamples raw 1-minute candles into 3m, 5m, 14m, 23m, and 75m timeframes,
anchored to the 09:15 IST market open.

Anchoring logic:
  - All timeframe boundaries start from 09:15 (epoch for that day)
  - A 3m candle covers 09:15-09:18, 09:18-09:21, etc.
  - A 75m candle covers 09:15-10:30, 10:30-11:45, etc.
  - This ensures candles align to trading session boundaries, not midnight.
"""

from __future__ import annotations

import logging
import time
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from typing import Optional

import numpy as np
import pandas as pd

from app.config import settings
from app.models.market import OHLCV, TimeframeData
from app.services.redis_bus import redis_bus

logger = logging.getLogger(__name__)

# IST offset
IST = timezone(timedelta(hours=5, minutes=30))


def _market_open_epoch(dt: Optional[datetime] = None) -> int:
    """Get epoch seconds for 09:15 IST on the given date."""
    if dt is None:
        dt = datetime.now(IST)
    market_open = dt.replace(
        hour=settings.market_open_hour,
        minute=settings.market_open_minute,
        second=0,
        microsecond=0,
    )
    return int(market_open.timestamp())


def _align_timestamp(epoch: int, tf_minutes: int, anchor: int) -> int:
    """
    Align a timestamp to a timeframe boundary anchored to market open.

    Returns the start of the candle period that contains `epoch`.
    """
    offset = epoch - anchor
    period_seconds = tf_minutes * 60
    aligned_offset = (offset // period_seconds) * period_seconds
    return anchor + aligned_offset


class OHLCVResampler:
    """
    Accumulates 1m ticks and resamples into multiple timeframes.

    Data flow:
      1. on_tick() called for each 1m candle
      2. Candle stored in internal buffer keyed by symbol
      3. Resampling triggered for all configured timeframes
      4. Completed candles published to Redis
    """

    def __init__(self) -> None:
        # symbol -> list of 1m OHLCV candles (buffer)
        self._buffers: dict[str, list[OHLCV]] = defaultdict(list)
        # symbol -> timeframe -> list of resampled candles
        self._resampled: dict[str, dict[int, list[OHLCV]]] = defaultdict(
            lambda: defaultdict(list)
        )
        self._anchor: int = _market_open_epoch()

    def reset_anchor(self) -> None:
        """Reset anchor for new trading day."""
        self._anchor = _market_open_epoch()
        self._buffers.clear()
        self._resampled.clear()
        logger.info("Resampler anchor reset to %s", self._anchor)

    async def on_tick(self, tick: dict) -> None:
        """
        Process a raw 1m tick from the data WebSocket.

        Expected tick format:
        {
            "symbol": "NSE:NIFTY50-INDEX",
            "timestamp": 1700000000,
            "open": 20100.0,
            "high": 20150.0,
            "low": 20080.0,
            "close": 20120.0,
            "volume": 15000
        }
        """
        symbol = tick.get("symbol", "")
        candle = OHLCV(
            timestamp=tick["timestamp"],
            open=tick["open"],
            high=tick["high"],
            low=tick["low"],
            close=tick["close"],
            volume=tick.get("volume", 0),
        )

        self._buffers[symbol].append(candle)

        # Trim buffer to last 500 candles (~ 8 hours of 1m data)
        if len(self._buffers[symbol]) > 500:
            self._buffers[symbol] = self._buffers[symbol][-500:]

        # Resample all timeframes
        for tf in settings.timeframes:
            if tf == 1:
                continue  # Raw 1m already buffered
            resampled = self._resample(symbol, tf)
            if resampled:
                self._resampled[symbol][tf] = resampled
                await self._publish_candles(symbol, tf, resampled)

    def _resample(self, symbol: str, tf_minutes: int) -> list[OHLCV]:
        """
        Resample 1m candles into the target timeframe.

        Uses the anchor-aligned bucketing approach for deterministic
        candle boundaries regardless of when data starts flowing.
        """
        raw = self._buffers.get(symbol, [])
        if not raw:
            return []

        # Group candles by aligned period
        buckets: dict[int, list[OHLCV]] = defaultdict(list)
        for candle in raw:
            bucket_start = _align_timestamp(candle.timestamp, tf_minutes, self._anchor)
            buckets[bucket_start].append(candle)

        # Build resampled candles
        result: list[OHLCV] = []
        for ts in sorted(buckets.keys()):
            group = buckets[ts]
            if not group:
                continue
            result.append(OHLCV(
                timestamp=ts,
                open=group[0].open,
                high=max(c.high for c in group),
                low=min(c.low for c in group),
                close=group[-1].close,
                volume=sum(c.volume for c in group),
            ))

        return result

    async def _publish_candles(
        self, symbol: str, tf: int, candles: list[OHLCV]
    ) -> None:
        """Publish resampled candles to Redis."""
        # Only publish the last 2 candles (current forming + last completed)
        recent = candles[-2:] if len(candles) >= 2 else candles
        await redis_bus.publish(settings.redis_channel_candles, {
            "event": "resampled",
            "symbol": symbol,
            "timeframe": tf,
            "candles": [c.model_dump() for c in recent],
            "timestamp": int(time.time()),
        })

    def get_candles(self, symbol: str, tf: int) -> list[OHLCV]:
        """Get all resampled candles for a symbol/timeframe."""
        if tf == 1:
            return self._buffers.get(symbol, [])
        return self._resampled.get(symbol, {}).get(tf, [])

    def get_dataframe(self, symbol: str, tf: int) -> pd.DataFrame:
        """Return candles as a pandas DataFrame for indicator calculations."""
        candles = self.get_candles(symbol, tf)
        if not candles:
            return pd.DataFrame(columns=["timestamp", "open", "high", "low", "close", "volume"])

        data = [c.model_dump() for c in candles]
        df = pd.DataFrame(data)
        df["datetime"] = pd.to_datetime(df["timestamp"], unit="s", utc=True)
        df.set_index("datetime", inplace=True)
        return df


# Singleton
resampler = OHLCVResampler()
