"""Pydantic models for market data structures."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel


class OHLCV(BaseModel):
    """Single OHLCV candle."""

    timestamp: int  # epoch seconds
    open: float
    high: float
    low: float
    close: float
    volume: int


class TimeframeData(BaseModel):
    """OHLCV data for a specific timeframe."""

    symbol: str
    timeframe: int  # minutes
    candles: list[OHLCV]


class EMAValues(BaseModel):
    """EMA values across all configured periods for a single timeframe."""

    symbol: str
    timeframe: int
    ema_12: Optional[float] = None
    ema_23: Optional[float] = None
    ema_41: Optional[float] = None
    ema_68: Optional[float] = None
    last_close: float
    timestamp: int


class DivergenceType(str, Enum):
    REGULAR_BULLISH = "regular_bullish"
    REGULAR_BEARISH = "regular_bearish"
    HIDDEN_BULLISH = "hidden_bullish"
    HIDDEN_BEARISH = "hidden_bearish"


class RSIDivergence(BaseModel):
    """Detected RSI divergence."""

    symbol: str
    timeframe: int
    divergence_type: DivergenceType
    price_at_detection: float
    rsi_at_detection: float
    timestamp: int
    lookback_bars: int = 0


class OILevel(BaseModel):
    """Open interest at a specific strike/price level."""

    price: float
    call_oi: int
    put_oi: int
    total_oi: int
    change_oi: int


class OIProfile(BaseModel):
    """Complete OI profile for a symbol."""

    symbol: str
    levels: list[OILevel]
    max_pain: float
    pcr: float  # Put-Call Ratio
    timestamp: int


class RejectionSignal(BaseModel):
    """3-candle rejection signal near high OI level."""

    symbol: str
    timeframe: int
    direction: str  # "bullish" | "bearish"
    trigger_price: float
    oi_level: float
    oi_value: int
    candles: list[OHLCV]
    timestamp: int
    confidence: float  # 0.0 - 1.0


class PreviousDayLevels(BaseModel):
    """Previous day high, close, low."""

    symbol: str
    pdh: float
    pdc: float
    pdl: float
    date: str


class EMAHierarchy(str, Enum):
    """Color coding for EMA alignment state."""

    STRONG_BULLISH = "dark_green"  # All EMAs stacked bullish
    BULLISH = "light_green"  # Mostly bullish alignment
    NEUTRAL = "yellow"  # Mixed / transitioning
    BEARISH = "light_purple"  # Mostly bearish alignment
    STRONG_BEARISH = "blue"  # All EMAs stacked bearish


class ConfirmationCell(BaseModel):
    """Single cell in the confirmation matrix."""

    symbol: str
    timeframe: int
    hierarchy: EMAHierarchy
    ema_values: EMAValues
    rsi: float
    divergence: Optional[RSIDivergence] = None


class ConfirmationMatrix(BaseModel):
    """Full confirmation matrix across timeframes."""

    symbol: str
    cells: list[ConfirmationCell]
    timestamp: int


class AlertLevel(str, Enum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


class TradingAlert(BaseModel):
    """Alert to push to frontend."""

    id: str
    symbol: str
    level: AlertLevel
    title: str
    message: str
    signal_type: str  # "rejection", "divergence", "ema_cross", "oi_breach"
    data: dict = {}
    timestamp: int
    requires_sound: bool = False
