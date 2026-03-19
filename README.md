Backend (backend/):

app/auth/fyers_auth.py - Fyers API v3 OAuth with Redis token management
app/ws/fyers_ws.py - data_ws & order_ws WebSocket connections
app/services/resampler.py - 1m → 3m/14m/23m/75m OHLCV resampling (09:15 anchored)
app/services/indicators.py - EMA (12/23/41/68), RSI, divergence detection via SciPy
app/services/rejection.py - 3-candle rejection engine with OI integration
app/services/redis_bus.py - Pub/sub for decoupled data pipeline
app/services/scheduler.py - 3-5 min refresh cycle with immediate alert trigger
Frontend (src/):

CandlestickChart.tsx - TradingView Lightweight Charts with 5m candles
OIProfileChart.tsx - OI profile as horizontal bars (calls/puts)
ConfirmationMatrix.tsx - 6-timeframe EMA hierarchy with color-coding
AlertPanel.tsx - Alerts with popup notifications
useAlerts.ts - Audio alerts + browser notifications
To run:

# Backend
cd backend && pip install -r requirements.txt
cp .env.example .env  # Fill in Fyers credentials + Redis URL
uvicorn app.main:app --reload

# Frontend
bun dev
