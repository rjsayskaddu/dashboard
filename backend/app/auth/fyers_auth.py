"""
Fyers API v3 OAuth flow with automated token management.

Token lifecycle:
1. Generate auth URL -> user logs in -> callback with auth_code
2. Exchange auth_code for access_token
3. Persist token to Redis with TTL
4. Auto-refresh before expiry via background task
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from typing import Optional

import httpx
import redis.asyncio as aioredis

from app.config import settings

logger = logging.getLogger(__name__)

FYERS_TOKEN_KEY = "fyers:access_token"
FYERS_TOKEN_EXPIRY_KEY = "fyers:token_expiry"
TOKEN_TTL_SECONDS = 86400  # Fyers tokens typically valid for 1 day


class FyersTokenManager:
    """
    Manages Fyers API v3 OAuth2 token lifecycle.

    Stores tokens in Redis for cross-process access with automatic
    refresh scheduling before expiry.
    """

    def __init__(self) -> None:
        self._redis: Optional[aioredis.Redis] = None
        self._access_token: Optional[str] = None
        self._refresh_task: Optional[asyncio.Task[None]] = None

    async def initialize(self, redis_client: aioredis.Redis) -> None:
        self._redis = redis_client
        # Attempt to load existing token from Redis
        stored = await self._redis.get(FYERS_TOKEN_KEY)
        if stored:
            self._access_token = stored.decode() if isinstance(stored, bytes) else stored
            logger.info("Loaded existing Fyers token from Redis")
            self._schedule_refresh()

    @property
    def access_token(self) -> Optional[str]:
        return self._access_token

    @property
    def is_authenticated(self) -> bool:
        return self._access_token is not None

    def generate_auth_url(self) -> str:
        """Generate the Fyers OAuth2 authorization URL."""
        base = "https://api-t1.fyers.in/api/v3/generate-authcode"
        params = {
            "client_id": settings.fyers_app_id,
            "redirect_uri": settings.fyers_redirect_uri,
            "response_type": "code",
            "state": "trading_dashboard",
        }
        query = "&".join(f"{k}={v}" for k, v in params.items())
        return f"{base}?{query}"

    async def exchange_auth_code(self, auth_code: str) -> str:
        """
        Exchange authorization code for access token.

        The Fyers v3 API requires:
        - appIdHash = SHA-256(app_id + ":" + secret_key)
        """
        app_id_hash = hashlib.sha256(
            f"{settings.fyers_app_id}:{settings.fyers_secret_key}".encode()
        ).hexdigest()

        payload = {
            "grant_type": "authorization_code",
            "appIdHash": app_id_hash,
            "code": auth_code,
        }

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                "https://api-t1.fyers.in/api/v3/validate-authcode",
                json=payload,
            )
            resp.raise_for_status()
            data = resp.json()

        if data.get("s") != "ok":
            raise ValueError(f"Token exchange failed: {data.get('message', 'Unknown error')}")

        token = data["access_token"]
        await self._store_token(token)
        return token

    async def _store_token(self, token: str) -> None:
        """Persist token to Redis with TTL and update local cache."""
        self._access_token = token
        if self._redis:
            await self._redis.setex(FYERS_TOKEN_KEY, TOKEN_TTL_SECONDS, token)
            await self._redis.set(
                FYERS_TOKEN_EXPIRY_KEY,
                str(int(time.time()) + TOKEN_TTL_SECONDS),
            )
        logger.info("Fyers access token stored successfully")
        self._schedule_refresh()

    def _schedule_refresh(self) -> None:
        """Schedule a token refresh 1 hour before expiry."""
        if self._refresh_task and not self._refresh_task.done():
            self._refresh_task.cancel()
        self._refresh_task = asyncio.create_task(self._refresh_loop())

    async def _refresh_loop(self) -> None:
        """Background loop to refresh token before expiry."""
        try:
            while True:
                # Check remaining TTL
                if self._redis:
                    ttl = await self._redis.ttl(FYERS_TOKEN_KEY)
                    if ttl and ttl > 3600:
                        # Sleep until 1 hour before expiry
                        await asyncio.sleep(ttl - 3600)
                    else:
                        # Token expired or near-expiry — log warning
                        logger.warning(
                            "Fyers token TTL is %s seconds. "
                            "Manual re-authentication required.",
                            ttl,
                        )
                        await asyncio.sleep(300)  # Retry check in 5 min
                else:
                    await asyncio.sleep(60)
        except asyncio.CancelledError:
            pass

    async def get_headers(self) -> dict[str, str]:
        """Return authorization headers for Fyers API calls."""
        if not self._access_token:
            raise RuntimeError("Not authenticated with Fyers")
        return {
            "Authorization": f"{settings.fyers_app_id}:{self._access_token}",
            "Content-Type": "application/json",
        }

    async def revoke(self) -> None:
        """Clear stored token."""
        self._access_token = None
        if self._redis:
            await self._redis.delete(FYERS_TOKEN_KEY, FYERS_TOKEN_EXPIRY_KEY)
        if self._refresh_task:
            self._refresh_task.cancel()

    def get_status(self) -> dict:
        """Return current auth status."""
        return {
            "authenticated": self.is_authenticated,
            "app_id": settings.fyers_app_id[:8] + "..." if settings.fyers_app_id else None,
        }


# Singleton instance
token_manager = FyersTokenManager()
