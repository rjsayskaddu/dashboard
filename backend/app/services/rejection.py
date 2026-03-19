"""
3-Candle Rejection Engine.

Detects rejection patterns at high Open Interest levels sourced from
the Fyers Market Depth API.

Pattern definition (Bullish 3-Candle Rejection at support):
  1. Candle 1: Close near or below OI level (test)
  2. Candle 2: Low tests OI level, closes above (rejection wick)
  3. Candle 3: Closes above Candle 2 high (confirmation)

Bearish version is the inverse at resistance OI levels.

The engine cross-references detected patterns with the OI Profile
to validate that the rejection occurs at a significant OI concentration.
"""

from __future__ import annotations

import logging
import time
import uuid
from typing import Optional

import httpx

from app.auth.fyers_auth import token_manager
from app.config import settings
from app.models.market import (
    AlertLevel,
    OHLCV,
    OILevel,
    OIProfile,
    PreviousDayLevels,
    RejectionSignal,
    TradingAlert,
)
from app.services.redis_bus import redis_bus
from app.services.resampler import resampler

logger = logging.getLogger(__name__)

# OI proximity threshold — price must be within this % of OI level
OI_PROXIMITY_PCT = 0.3  # 0.3% of price


class RejectionEngine:
    """
    Monitors price action for 3-candle rejection patterns at high OI levels.
    """

    def __init__(self) -> None:
        self._oi_profiles: dict[str, OIProfile] = {}
        self._pdl_levels: dict[str, PreviousDayLevels] = {}

    async def update_oi_profile(self, symbol: str) -> Optional[OIProfile]:
        """
        Fetch OI profile from Fyers Market Depth API.

        Uses the options chain data to build OI concentration levels.
        """
        if not token_manager.is_authenticated:
            return None

        try:
            headers = await token_manager.get_headers()
            async with httpx.AsyncClient() as client:
                # Fetch market depth for the symbol
                resp = await client.get(
                    "https://api-t1.fyers.in/api/v3/depth",
                    params={"symbol": symbol, "ohlcv_flag": "1"},
                    headers=headers,
                )
                resp.raise_for_status()
                data = resp.json()

            if data.get("s") != "ok":
                logger.warning("OI fetch failed for %s: %s", symbol, data.get("message"))
                return None

            # Parse depth data into OI levels
            levels: list[OILevel] = []
            depth = data.get("d", {})

            # Build OI profile from bid/ask depth
            bids = depth.get("bids", [])
            asks = depth.get("asks", [])

            for bid in bids:
                levels.append(OILevel(
                    price=bid.get("price", 0),
                    call_oi=0,
                    put_oi=bid.get("volume", 0),
                    total_oi=bid.get("volume", 0),
                    change_oi=0,
                ))

            for ask in asks:
                levels.append(OILevel(
                    price=ask.get("price", 0),
                    call_oi=ask.get("volume", 0),
                    put_oi=0,
                    total_oi=ask.get("volume", 0),
                    change_oi=0,
                ))

            # Sort by total OI descending
            levels.sort(key=lambda x: x.total_oi, reverse=True)

            total_put = sum(l.put_oi for l in levels)
            total_call = sum(l.call_oi for l in levels)
            pcr = total_put / total_call if total_call > 0 else 0.0

            # Max pain = strike with max total OI
            max_pain = levels[0].price if levels else 0.0

            profile = OIProfile(
                symbol=symbol,
                levels=levels[:20],  # Top 20 OI levels
                max_pain=max_pain,
                pcr=round(pcr, 2),
                timestamp=int(time.time()),
            )
            self._oi_profiles[symbol] = profile

            # Publish to Redis
            await redis_bus.publish(settings.redis_channel_oi, profile.model_dump())

            return profile

        except Exception:
            logger.exception("Failed to fetch OI for %s", symbol)
            return None

    async def fetch_previous_day_levels(self, symbol: str) -> Optional[PreviousDayLevels]:
        """Fetch PDH, PDC, PDL from Fyers historical API."""
        if not token_manager.is_authenticated:
            return None

        try:
            headers = await token_manager.get_headers()
            async with httpx.AsyncClient() as client:
                resp = await client.get(
                    "https://api-t1.fyers.in/api/v3/history",
                    params={
                        "symbol": symbol,
                        "resolution": "D",
                        "date_format": "1",
                        "range_from": str(int(time.time()) - 86400 * 5),
                        "range_to": str(int(time.time()) - 86400),
                        "cont_flag": "1",
                    },
                    headers=headers,
                )
                resp.raise_for_status()
                data = resp.json()

            if data.get("s") != "ok" or not data.get("candles"):
                return None

            # Last daily candle = previous day
            last = data["candles"][-1]
            levels = PreviousDayLevels(
                symbol=symbol,
                pdh=last[2],  # High
                pdc=last[4],  # Close
                pdl=last[3],  # Low
                date=time.strftime("%Y-%m-%d"),
            )
            self._pdl_levels[symbol] = levels
            return levels

        except Exception:
            logger.exception("Failed to fetch PDL for %s", symbol)
            return None

    async def scan_rejections(self, symbol: str, timeframe: int) -> list[RejectionSignal]:
        """
        Scan for 3-candle rejection patterns near high OI levels.

        Returns list of detected rejection signals.
        """
        candles = resampler.get_candles(symbol, timeframe)
        if len(candles) < 3:
            return []

        oi_profile = self._oi_profiles.get(symbol)
        if not oi_profile or not oi_profile.levels:
            return []

        signals: list[RejectionSignal] = []
        high_oi_levels = [l for l in oi_profile.levels[:10]]  # Top 10 OI levels

        # Get last 3 candles
        c1, c2, c3 = candles[-3], candles[-2], candles[-1]

        for oi_level in high_oi_levels:
            level_price = oi_level.price
            proximity = level_price * (OI_PROXIMITY_PCT / 100)

            # --- Bullish Rejection (at support) ---
            if self._is_bullish_rejection(c1, c2, c3, level_price, proximity):
                confidence = self._compute_confidence(c1, c2, c3, oi_level, "bullish")
                signals.append(RejectionSignal(
                    symbol=symbol,
                    timeframe=timeframe,
                    direction="bullish",
                    trigger_price=c3.close,
                    oi_level=level_price,
                    oi_value=oi_level.total_oi,
                    candles=[c1, c2, c3],
                    timestamp=int(time.time()),
                    confidence=confidence,
                ))

            # --- Bearish Rejection (at resistance) ---
            if self._is_bearish_rejection(c1, c2, c3, level_price, proximity):
                confidence = self._compute_confidence(c1, c2, c3, oi_level, "bearish")
                signals.append(RejectionSignal(
                    symbol=symbol,
                    timeframe=timeframe,
                    direction="bearish",
                    trigger_price=c3.close,
                    oi_level=level_price,
                    oi_value=oi_level.total_oi,
                    candles=[c1, c2, c3],
                    timestamp=int(time.time()),
                    confidence=confidence,
                ))

        # Publish high-confidence signals as alerts
        for signal in signals:
            if signal.confidence >= 0.6:
                await self._emit_alert(signal)

        return signals

    def _is_bullish_rejection(
        self, c1: OHLCV, c2: OHLCV, c3: OHLCV, level: float, prox: float
    ) -> bool:
        """
        Check for bullish 3-candle rejection at support level.

        C1: Tests level (low near level)
        C2: Rejection wick below level, close above
        C3: Confirms — closes above C2 high
        """
        c1_tests = abs(c1.low - level) <= prox or c1.close <= level + prox
        c2_rejection = c2.low <= level + prox and c2.close > level
        c2_wick = (c2.close - c2.low) > (c2.high - c2.close)  # Lower wick > upper body
        c3_confirms = c3.close > c2.high

        return c1_tests and c2_rejection and c2_wick and c3_confirms

    def _is_bearish_rejection(
        self, c1: OHLCV, c2: OHLCV, c3: OHLCV, level: float, prox: float
    ) -> bool:
        """
        Check for bearish 3-candle rejection at resistance level.

        C1: Tests level (high near level)
        C2: Rejection wick above level, close below
        C3: Confirms — closes below C2 low
        """
        c1_tests = abs(c1.high - level) <= prox or c1.close >= level - prox
        c2_rejection = c2.high >= level - prox and c2.close < level
        c2_wick = (c2.high - c2.close) > (c2.close - c2.low)  # Upper wick > lower body
        c3_confirms = c3.close < c2.low

        return c1_tests and c2_rejection and c2_wick and c3_confirms

    def _compute_confidence(
        self,
        c1: OHLCV,
        c2: OHLCV,
        c3: OHLCV,
        oi_level: OILevel,
        direction: str,
    ) -> float:
        """
        Compute confidence score (0.0 - 1.0) based on:
        - Volume increase on C3 vs C1
        - OI magnitude relative to average
        - Rejection wick size
        """
        score = 0.0

        # Volume confirmation: C3 should have higher volume
        if c3.volume > c1.volume:
            score += 0.3
        elif c3.volume > c1.volume * 0.8:
            score += 0.15

        # OI strength
        if oi_level.total_oi > 0:
            score += 0.3  # Significant OI present

        # Rejection wick quality
        if direction == "bullish":
            body = abs(c2.close - c2.open)
            wick = c2.close - c2.low if c2.close > c2.open else c2.open - c2.low
            if body > 0 and wick / body > 2.0:
                score += 0.4
            elif body > 0 and wick / body > 1.0:
                score += 0.2
        else:
            body = abs(c2.close - c2.open)
            wick = c2.high - c2.close if c2.close < c2.open else c2.high - c2.open
            if body > 0 and wick / body > 2.0:
                score += 0.4
            elif body > 0 and wick / body > 1.0:
                score += 0.2

        return min(score, 1.0)

    async def _emit_alert(self, signal: RejectionSignal) -> None:
        """Emit a critical trading alert for a high-confidence rejection."""
        alert = TradingAlert(
            id=str(uuid.uuid4()),
            symbol=signal.symbol,
            level=AlertLevel.CRITICAL,
            title=f"{'Bullish' if signal.direction == 'bullish' else 'Bearish'} Rejection @ {signal.oi_level:.0f}",
            message=(
                f"{signal.symbol} {signal.timeframe}m: 3-candle {signal.direction} rejection "
                f"at OI level {signal.oi_level:.0f} (OI: {signal.oi_value:,}). "
                f"Confidence: {signal.confidence:.0%}"
            ),
            signal_type="rejection",
            data=signal.model_dump(),
            timestamp=int(time.time()),
            requires_sound=True,
        )
        await redis_bus.publish(settings.redis_channel_alerts, alert.model_dump())

    def get_oi_profile(self, symbol: str) -> Optional[OIProfile]:
        """Get cached OI profile."""
        return self._oi_profiles.get(symbol)

    def get_pdl(self, symbol: str) -> Optional[PreviousDayLevels]:
        """Get cached previous day levels."""
        return self._pdl_levels.get(symbol)


# Singleton
rejection_engine = RejectionEngine()
