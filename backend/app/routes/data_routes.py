"""REST API routes for dashboard data."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.config import settings
from app.services.indicators import indicator_engine
from app.services.redis_bus import redis_bus
from app.services.rejection import rejection_engine
from app.services.resampler import resampler

router = APIRouter(prefix="/api", tags=["data"])


@router.get("/symbols")
async def get_symbols():
    """List configured trading symbols."""
    return {"symbols": settings.symbol_list}


@router.get("/candles/{symbol}/{timeframe}")
async def get_candles(symbol: str, timeframe: int, limit: int = 200):
    """Get OHLCV candles for a symbol and timeframe."""
    # URL-decode symbol (NSE:NIFTY50-INDEX -> NSE:NIFTY50-INDEX)
    symbol = symbol.replace("_", ":")
    candles = resampler.get_candles(symbol, timeframe)
    if not candles:
        raise HTTPException(status_code=404, detail=f"No data for {symbol} {timeframe}m")
    return {
        "symbol": symbol,
        "timeframe": timeframe,
        "candles": [c.model_dump() for c in candles[-limit:]],
    }


@router.get("/matrix/{symbol}")
async def get_confirmation_matrix(symbol: str):
    """Get the full confirmation matrix for a symbol."""
    symbol = symbol.replace("_", ":")
    matrix = indicator_engine.compute_for_symbol(symbol)
    return matrix.model_dump()


@router.get("/oi/{symbol}")
async def get_oi_profile(symbol: str):
    """Get the OI profile for a symbol."""
    symbol = symbol.replace("_", ":")
    profile = rejection_engine.get_oi_profile(symbol)
    if not profile:
        raise HTTPException(status_code=404, detail=f"No OI data for {symbol}")
    return profile.model_dump()


@router.get("/pdl/{symbol}")
async def get_previous_day_levels(symbol: str):
    """Get previous day high/close/low levels."""
    symbol = symbol.replace("_", ":")
    levels = rejection_engine.get_pdl(symbol)
    if not levels:
        raise HTTPException(status_code=404, detail=f"No PDL data for {symbol}")
    return levels.model_dump()


@router.get("/dashboard/{symbol}")
async def get_dashboard_data(symbol: str):
    """
    Get aggregated dashboard data (cached).

    Returns matrix, OI profile, PDL, and 5m candles in a single payload.
    """
    symbol = symbol.replace("_", ":")

    # Try cached version first
    cached = await redis_bus.cache_get(f"dashboard:{symbol}")
    if cached:
        return cached

    # Compute fresh
    matrix = indicator_engine.compute_for_symbol(symbol)
    oi_profile = rejection_engine.get_oi_profile(symbol)
    pdl = rejection_engine.get_pdl(symbol)
    candles_5m = resampler.get_candles(symbol, 5)

    return {
        "matrix": matrix.model_dump(),
        "oi_profile": oi_profile.model_dump() if oi_profile else None,
        "pdl": pdl.model_dump() if pdl else None,
        "candles_5m": [c.model_dump() for c in candles_5m[-200:]],
    }
