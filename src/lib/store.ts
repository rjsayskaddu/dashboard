import { create } from "zustand";
import type {
  ConfirmationMatrix,
  DashboardData,
  OHLCV,
  OIProfile,
  PreviousDayLevels,
  TradingAlert,
} from "@/types/trading";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const WS_URL = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000/ws";

interface TradingState {
  // Connection state
  connected: boolean;
  authenticated: boolean;

  // Active symbol
  activeSymbol: string;

  // Market data
  candles5m: OHLCV[];
  matrix: ConfirmationMatrix | null;
  oiProfile: OIProfile | null;
  pdl: PreviousDayLevels | null;

  // Alerts
  alerts: TradingAlert[];
  unreadAlerts: number;

  // WebSocket
  ws: WebSocket | null;

  // Actions
  setActiveSymbol: (symbol: string) => void;
  setCandles: (candles: OHLCV[]) => void;
  setMatrix: (matrix: ConfirmationMatrix) => void;
  setOiProfile: (profile: OIProfile) => void;
  setPdl: (pdl: PreviousDayLevels) => void;
  addAlert: (alert: TradingAlert) => void;
  clearAlerts: () => void;
  connect: () => void;
  disconnect: () => void;
  fetchDashboard: (symbol: string) => Promise<void>;
  fetchAuthStatus: () => Promise<void>;
}

export const useTradingStore = create<TradingState>((set, get) => ({
  connected: false,
  authenticated: false,
  activeSymbol: "NSE:NIFTY50-INDEX",
  candles5m: [],
  matrix: null,
  oiProfile: null,
  pdl: null,
  alerts: [],
  unreadAlerts: 0,
  ws: null,

  setActiveSymbol: (symbol: string) => {
    set({ activeSymbol: symbol });
    // Resubscribe on symbol change
    const ws = get().ws;
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify({ action: "subscribe", symbol }));
    }
    get().fetchDashboard(symbol);
  },

  setCandles: (candles: OHLCV[]) => set({ candles5m: candles }),
  setMatrix: (matrix: ConfirmationMatrix) => set({ matrix }),
  setOiProfile: (profile: OIProfile) => set({ oiProfile: profile }),
  setPdl: (pdl: PreviousDayLevels) => set({ pdl }),

  addAlert: (alert: TradingAlert) =>
    set((state) => ({
      alerts: [alert, ...state.alerts].slice(0, 50),
      unreadAlerts: state.unreadAlerts + 1,
    })),

  clearAlerts: () => set({ unreadAlerts: 0 }),

  connect: () => {
    const existingWs = get().ws;
    if (existingWs && existingWs.readyState === WebSocket.OPEN) return;

    const ws = new WebSocket(WS_URL);

    ws.onopen = () => {
      set({ connected: true, ws });
      // Subscribe to active symbol
      const symbol = get().activeSymbol;
      ws.send(JSON.stringify({ action: "subscribe", symbol }));
    };

    ws.onmessage = (event: MessageEvent) => {
      try {
        const msg = JSON.parse(event.data as string);
        const { type, data } = msg;

        switch (type) {
          case "initial_data": {
            const dashData = data as unknown as DashboardData;
            if (dashData.candles_5m) set({ candles5m: dashData.candles_5m });
            if (dashData.matrix) set({ matrix: dashData.matrix });
            if (dashData.oi_profile) set({ oiProfile: dashData.oi_profile });
            if (dashData.pdl) set({ pdl: dashData.pdl });
            break;
          }
          case "candle_update": {
            const innerData = data as Record<string, unknown>;
            if (
              innerData.event === "resampled" &&
              innerData.timeframe === 5
            ) {
              const newCandles = innerData.candles as OHLCV[];
              set((state) => {
                const existing = [...state.candles5m];
                for (const candle of newCandles) {
                  const idx = existing.findIndex(
                    (c) => c.timestamp === candle.timestamp
                  );
                  if (idx >= 0) {
                    existing[idx] = candle;
                  } else {
                    existing.push(candle);
                  }
                }
                return { candles5m: existing.slice(-200) };
              });
            }
            break;
          }
          case "signal": {
            const signalData = data as Record<string, unknown>;
            if (signalData.event === "matrix_update") {
              set({
                matrix: signalData.data as unknown as ConfirmationMatrix,
              });
            }
            break;
          }
          case "oi_update":
            set({ oiProfile: data as unknown as OIProfile });
            break;
          case "alert": {
            const alert = data as unknown as TradingAlert;
            get().addAlert(alert);
            break;
          }
        }
      } catch {
        // Ignore malformed messages
      }
    };

    ws.onclose = () => {
      set({ connected: false, ws: null });
      // Auto-reconnect after 3 seconds
      setTimeout(() => {
        if (!get().connected) get().connect();
      }, 3000);
    };

    ws.onerror = () => {
      ws.close();
    };

    set({ ws });
  },

  disconnect: () => {
    const ws = get().ws;
    if (ws) {
      ws.close();
      set({ ws: null, connected: false });
    }
  },

  fetchDashboard: async (symbol: string) => {
    try {
      const encoded = symbol.replace(":", "_");
      const resp = await fetch(`${API_BASE}/api/dashboard/${encoded}`);
      if (!resp.ok) return;
      const data = (await resp.json()) as DashboardData;
      if (data.candles_5m) set({ candles5m: data.candles_5m });
      if (data.matrix) set({ matrix: data.matrix });
      if (data.oi_profile) set({ oiProfile: data.oi_profile });
      if (data.pdl) set({ pdl: data.pdl });
    } catch {
      // Backend might not be running
    }
  },

  fetchAuthStatus: async () => {
    try {
      const resp = await fetch(`${API_BASE}/auth/status`);
      if (!resp.ok) return;
      const data = (await resp.json()) as { authenticated: boolean };
      set({ authenticated: data.authenticated });
    } catch {
      // Backend might not be running
    }
  },
}));
