# Active Context: Trading Dashboard

## Current State

**Project Status**: ✅ Full-stack trading dashboard operational

A low-latency trading dashboard with Python FastAPI backend and React frontend featuring real-time market data, technical indicators, and OI analysis.

## Recently Completed

- [x] Python FastAPI backend with Fyers API v3 OAuth
- [x] WebSocket connections (data_ws, order_ws) with Redis pub/sub
- [x] OHLCV resampling (1m → 3m, 14m, 23m, 75m anchored to 09:15)
- [x] EMA computation (12, 23, 41, 68) and RSI divergence detection
- [x] 3-candle rejection engine with OI level integration
- [x] TradingView Lightweight Charts with 5m candlesticks
- [x] PDH/PDC/PDL horizontal price lines
- [x] OI Profile horizontal bar chart
- [x] Confirmation Matrix (6 timeframes, color-coded EMAs)
- [x] Auditory alerts and popup notifications

## Architecture

```
backend/                    # FastAPI server
├── app/
│   ├── auth/             # Fyers OAuth + token management
│   ├── ws/               # data_ws, order_ws, client_ws
│   ├── services/         # resampler, indicators, rejection, scheduler
│   ├── models/           # Pydantic data models
│   └── routes/           # REST + WebSocket endpoints
└── requirements.txt

src/                       # Next.js 16 frontend
├── components/
│   ├── chart/            # CandlestickChart (Lightweight Charts)
│   ├── matrix/           # ConfirmationMatrix
│   ├── oi/               # OIProfileChart
│   └── alerts/           # AlertPanel
├── hooks/                # useOIProfile, useAlerts
├── lib/                  # Zustand store
└── types/                # TypeScript definitions
```

## Key Technologies

| Layer | Technology |
|-------|------------|
| Backend | FastAPI, Redis, Fyers API v3, SciPy |
| Frontend | Next.js 16, React 19, Lightweight Charts 5, Zustand |
| Indicators | EMA (12/23/41/68), RSI, Divergence detection |

## Session History

| Date | Changes |
|------|---------|
| Initial | Template created with base setup |
| Now | Full trading dashboard implemented |
