"""Application configuration loaded from environment variables."""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Fyers API credentials
    fyers_app_id: str = ""
    fyers_secret_key: str = ""
    fyers_redirect_uri: str = "http://localhost:8000/auth/callback"
    fyers_pin: str = ""

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # Symbols to track (comma-separated)
    symbols: str = "NSE:NIFTY50-INDEX,NSE:BANKNIFTY-INDEX"

    # Market session (IST)
    market_open_hour: int = 9
    market_open_minute: int = 15
    market_close_hour: int = 15
    market_close_minute: int = 30

    # Resampling timeframes in minutes
    timeframes: list[int] = [1, 3, 5, 14, 23, 75]

    # EMA periods
    ema_periods: list[int] = [12, 23, 41, 68]

    # RSI settings
    rsi_period: int = 14
    rsi_overbought: float = 70.0
    rsi_oversold: float = 30.0

    # Refresh cycle (seconds) — 3-5 minutes unless critical signal
    normal_refresh_interval: int = 180  # 3 minutes
    max_refresh_interval: int = 300  # 5 minutes

    # Redis channel names
    redis_channel_candles: str = "trading:candles"
    redis_channel_signals: str = "trading:signals"
    redis_channel_oi: str = "trading:oi"
    redis_channel_orders: str = "trading:orders"
    redis_channel_alerts: str = "trading:alerts"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @property
    def symbol_list(self) -> list[str]:
        return [s.strip() for s in self.symbols.split(",")]


settings = Settings()
