"""
Technical indicators engine.

Computes:
  - 12, 23, 41, 68 period EMAs
  - RSI with configurable period
  - RSI divergence detection (Regular/Hidden) using SciPy peak detection

Divergence types:
  - Regular Bullish: Price makes lower low, RSI makes higher low
  - Regular Bearish: Price makes higher high, RSI makes lower high
  - Hidden Bullish: Price makes higher low, RSI makes lower low
  - Hidden Bearish: Price makes lower high, RSI makes higher high
"""

from __future__ import annotations

import logging
import time
from typing import Optional

import numpy as np
import pandas as pd
from scipy.signal import argrelextrema

from app.config import settings
from app.models.market import (
    ConfirmationCell,
    ConfirmationMatrix,
    DivergenceType,
    EMAHierarchy,
    EMAValues,
    RSIDivergence,
)
from app.services.resampler import resampler

logger = logging.getLogger(__name__)

# Minimum candles required for reliable computation
MIN_CANDLES_FOR_EMA = 80
MIN_CANDLES_FOR_RSI = 30
MIN_CANDLES_FOR_DIVERGENCE = 50


def compute_ema(series: pd.Series, period: int) -> pd.Series:
    """Compute Exponential Moving Average."""
    return series.ewm(span=period, adjust=False).mean()


def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    """Compute RSI using Wilder's smoothing method."""
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = (-delta).where(delta < 0, 0.0)

    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period).mean()

    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    return rsi.fillna(50.0)


def compute_all_emas(df: pd.DataFrame) -> dict[int, pd.Series]:
    """Compute all configured EMAs on a DataFrame with 'close' column."""
    result: dict[int, pd.Series] = {}
    for period in settings.ema_periods:
        result[period] = compute_ema(df["close"], period)
    return result


def detect_divergences(
    price_series: pd.Series,
    rsi_series: pd.Series,
    lookback: int = 60,
    order: int = 5,
) -> list[RSIDivergence]:
    """
    Detect RSI divergences using SciPy peak detection.

    Parameters:
        price_series: Close prices
        rsi_series: RSI values
        lookback: Number of bars to analyze
        order: argrelextrema order (distance between peaks)

    Returns:
        List of detected divergences
    """
    divergences: list[RSIDivergence] = []

    if len(price_series) < lookback:
        return divergences

    # Use recent data
    prices = price_series.values[-lookback:]
    rsi = rsi_series.values[-lookback:]

    # Find local maxima and minima
    price_highs = argrelextrema(prices, np.greater, order=order)[0]
    price_lows = argrelextrema(prices, np.less, order=order)[0]
    rsi_highs = argrelextrema(rsi, np.greater, order=order)[0]
    rsi_lows = argrelextrema(rsi, np.less, order=order)[0]

    # --- Regular Bullish Divergence ---
    # Price: lower low, RSI: higher low
    if len(price_lows) >= 2 and len(rsi_lows) >= 2:
        p1_idx, p2_idx = price_lows[-2], price_lows[-1]
        # Find corresponding RSI lows nearest to price lows
        r1_idx = _nearest_index(rsi_lows, p1_idx)
        r2_idx = _nearest_index(rsi_lows, p2_idx)

        if r1_idx is not None and r2_idx is not None:
            if prices[p2_idx] < prices[p1_idx] and rsi[r2_idx] > rsi[r1_idx]:
                divergences.append(RSIDivergence(
                    symbol="",  # Will be set by caller
                    timeframe=0,
                    divergence_type=DivergenceType.REGULAR_BULLISH,
                    price_at_detection=float(prices[-1]),
                    rsi_at_detection=float(rsi[-1]),
                    timestamp=int(time.time()),
                    lookback_bars=lookback,
                ))

    # --- Regular Bearish Divergence ---
    # Price: higher high, RSI: lower high
    if len(price_highs) >= 2 and len(rsi_highs) >= 2:
        p1_idx, p2_idx = price_highs[-2], price_highs[-1]
        r1_idx = _nearest_index(rsi_highs, p1_idx)
        r2_idx = _nearest_index(rsi_highs, p2_idx)

        if r1_idx is not None and r2_idx is not None:
            if prices[p2_idx] > prices[p1_idx] and rsi[r2_idx] < rsi[r1_idx]:
                divergences.append(RSIDivergence(
                    symbol="",
                    timeframe=0,
                    divergence_type=DivergenceType.REGULAR_BEARISH,
                    price_at_detection=float(prices[-1]),
                    rsi_at_detection=float(rsi[-1]),
                    timestamp=int(time.time()),
                    lookback_bars=lookback,
                ))

    # --- Hidden Bullish Divergence ---
    # Price: higher low, RSI: lower low
    if len(price_lows) >= 2 and len(rsi_lows) >= 2:
        p1_idx, p2_idx = price_lows[-2], price_lows[-1]
        r1_idx = _nearest_index(rsi_lows, p1_idx)
        r2_idx = _nearest_index(rsi_lows, p2_idx)

        if r1_idx is not None and r2_idx is not None:
            if prices[p2_idx] > prices[p1_idx] and rsi[r2_idx] < rsi[r1_idx]:
                divergences.append(RSIDivergence(
                    symbol="",
                    timeframe=0,
                    divergence_type=DivergenceType.HIDDEN_BULLISH,
                    price_at_detection=float(prices[-1]),
                    rsi_at_detection=float(rsi[-1]),
                    timestamp=int(time.time()),
                    lookback_bars=lookback,
                ))

    # --- Hidden Bearish Divergence ---
    # Price: lower high, RSI: higher high
    if len(price_highs) >= 2 and len(rsi_highs) >= 2:
        p1_idx, p2_idx = price_highs[-2], price_highs[-1]
        r1_idx = _nearest_index(rsi_highs, p1_idx)
        r2_idx = _nearest_index(rsi_highs, p2_idx)

        if r1_idx is not None and r2_idx is not None:
            if prices[p2_idx] < prices[p1_idx] and rsi[r2_idx] > rsi[r1_idx]:
                divergences.append(RSIDivergence(
                    symbol="",
                    timeframe=0,
                    divergence_type=DivergenceType.HIDDEN_BEARISH,
                    price_at_detection=float(prices[-1]),
                    rsi_at_detection=float(rsi[-1]),
                    timestamp=int(time.time()),
                    lookback_bars=lookback,
                ))

    return divergences


def _nearest_index(indices: np.ndarray, target: int) -> Optional[int]:
    """Find the nearest index in an array to the target value."""
    if len(indices) == 0:
        return None
    distances = np.abs(indices - target)
    nearest = indices[np.argmin(distances)]
    # Only match if within 3 bars
    if abs(int(nearest) - target) <= 3:
        return int(nearest)
    return None


def classify_ema_hierarchy(ema_values: EMAValues) -> EMAHierarchy:
    """
    Determine the EMA hierarchy state for color coding.

    Strong Bullish (Dark Green): close > 12 > 23 > 41 > 68
    Bullish (Light Green): close > 12 > 23, some EMAs misaligned
    Neutral (Yellow): Mixed alignment
    Bearish (Light Purple): close < 12 < 23, some EMAs misaligned
    Strong Bearish (Blue): close < 12 < 23 < 41 < 68
    """
    c = ema_values.last_close
    e12 = ema_values.ema_12
    e23 = ema_values.ema_23
    e41 = ema_values.ema_41
    e68 = ema_values.ema_68

    if any(v is None for v in [e12, e23, e41, e68]):
        return EMAHierarchy.NEUTRAL

    # Strong bullish: perfectly stacked
    if c > e12 > e23 > e41 > e68:  # type: ignore[operator]
        return EMAHierarchy.STRONG_BULLISH

    # Strong bearish: perfectly stacked down
    if c < e12 < e23 < e41 < e68:  # type: ignore[operator]
        return EMAHierarchy.STRONG_BEARISH

    # Bullish: close above short EMAs
    if c > e12 and c > e23:  # type: ignore[operator]
        return EMAHierarchy.BULLISH

    # Bearish: close below short EMAs
    if c < e12 and c < e23:  # type: ignore[operator]
        return EMAHierarchy.BEARISH

    return EMAHierarchy.NEUTRAL


class IndicatorEngine:
    """
    Orchestrates indicator computation across all symbols and timeframes.
    """

    def compute_for_symbol(self, symbol: str) -> ConfirmationMatrix:
        """Compute full confirmation matrix for a symbol."""
        cells: list[ConfirmationCell] = []
        now = int(time.time())

        for tf in settings.timeframes:
            df = resampler.get_dataframe(symbol, tf)

            if df.empty or len(df) < MIN_CANDLES_FOR_RSI:
                # Not enough data — emit neutral cell
                ema_vals = EMAValues(
                    symbol=symbol,
                    timeframe=tf,
                    last_close=0.0,
                    timestamp=now,
                )
                cells.append(ConfirmationCell(
                    symbol=symbol,
                    timeframe=tf,
                    hierarchy=EMAHierarchy.NEUTRAL,
                    ema_values=ema_vals,
                    rsi=50.0,
                ))
                continue

            # Compute EMAs
            emas = compute_all_emas(df)
            last_close = float(df["close"].iloc[-1])

            ema_vals = EMAValues(
                symbol=symbol,
                timeframe=tf,
                ema_12=float(emas[12].iloc[-1]) if 12 in emas else None,
                ema_23=float(emas[23].iloc[-1]) if 23 in emas else None,
                ema_41=float(emas[41].iloc[-1]) if 41 in emas else None,
                ema_68=float(emas[68].iloc[-1]) if 68 in emas else None,
                last_close=last_close,
                timestamp=now,
            )

            # Compute RSI
            rsi_series = compute_rsi(df["close"], settings.rsi_period)
            current_rsi = float(rsi_series.iloc[-1])

            # Detect divergences
            divergence = None
            if len(df) >= MIN_CANDLES_FOR_DIVERGENCE:
                divs = detect_divergences(df["close"], rsi_series)
                if divs:
                    div = divs[0]
                    div.symbol = symbol
                    div.timeframe = tf
                    divergence = div

            hierarchy = classify_ema_hierarchy(ema_vals)

            cells.append(ConfirmationCell(
                symbol=symbol,
                timeframe=tf,
                hierarchy=hierarchy,
                ema_values=ema_vals,
                rsi=current_rsi,
                divergence=divergence,
            ))

        return ConfirmationMatrix(symbol=symbol, cells=cells, timestamp=now)


# Singleton
indicator_engine = IndicatorEngine()
