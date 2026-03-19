"""
FastAPI Trading Dashboard Server.

Architecture:
  ┌──────────────┐     ┌───────────┐     ┌───────────────┐
  │  Fyers API   │────▶│  Redis    │────▶│  Frontend WS  │
  │  data_ws     │     │  Pub/Sub  │     │  Clients      │
  │  order_ws    │     └───────────┘     └───────────────┘
  └──────────────┘          │
                            ▼
                    ┌───────────────┐
                    │  Compute      │
                    │  Scheduler    │
                    │  (3-5 min)    │
                    └───────────────┘
                            │
                    ┌───────┴───────┐
                    │               │
              ┌─────▼─────┐  ┌─────▼─────┐
              │ Indicators │  │ Rejection │
              │ Engine     │  │ Engine    │
              └───────────┘  └───────────┘

Startup sequence:
  1. Connect Redis
  2. Initialize Fyers token manager
  3. Start data_ws / order_ws
  4. Start compute scheduler
  5. Register tick handler
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.auth.fyers_auth import token_manager
from app.config import settings
from app.routes.auth_routes import router as auth_router
from app.routes.data_routes import router as data_router
from app.services.redis_bus import redis_bus
from app.services.resampler import resampler
from app.services.scheduler import scheduler
from app.ws.client_ws import ws_manager
from app.ws.fyers_ws import data_ws, order_ws

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan — startup and shutdown."""
    logger.info("Starting Trading Dashboard Backend")

    # 1. Connect Redis
    redis_client = await redis_bus.connect()

    # 2. Initialize token manager (loads cached token if available)
    await token_manager.initialize(redis_client)

    # 3. Register tick handler: data_ws ticks -> resampler
    async def on_tick_message(channel: str, data: dict) -> None:
        if data.get("event") == "tick":
            await resampler.on_tick(data["data"])

    await redis_bus.subscribe(settings.redis_channel_candles, on_tick_message)

    # 4. Start WebSocket connections if authenticated
    if token_manager.is_authenticated:
        await data_ws.start(settings.symbol_list)
        await order_ws.start()
        # Fetch initial PDL data
        from app.services.rejection import rejection_engine
        for symbol in settings.symbol_list:
            await rejection_engine.fetch_previous_day_levels(symbol)
    else:
        logger.warning("Not authenticated — visit /auth/login to authenticate with Fyers")

    # 5. Start compute scheduler
    await scheduler.start()

    logger.info("Backend started successfully")
    yield

    # Shutdown
    logger.info("Shutting down...")
    await scheduler.stop()
    await data_ws.stop()
    await order_ws.stop()
    await redis_bus.disconnect()
    logger.info("Shutdown complete")


app = FastAPI(
    title="Trading Dashboard API",
    description="Low-latency trading analytics dashboard",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS for Next.js frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount routes
app.include_router(auth_router)
app.include_router(data_router)


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    """WebSocket endpoint for real-time frontend updates."""
    ws_id = await ws_manager.connect(websocket)
    try:
        while True:
            message = await websocket.receive_text()
            await ws_manager.handle_message(ws_id, message)
    except WebSocketDisconnect:
        ws_manager.disconnect(ws_id)
    except Exception:
        ws_manager.disconnect(ws_id)


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {
        "status": "ok",
        "authenticated": token_manager.is_authenticated,
        "ws_clients": ws_manager.connection_count,
        "symbols": settings.symbol_list,
    }
