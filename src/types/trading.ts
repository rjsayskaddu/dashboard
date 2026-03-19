/** OHLCV candle data from backend */
export interface OHLCV {
  timestamp: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

/** Previous day levels */
export interface PreviousDayLevels {
  symbol: string;
  pdh: number;
  pdc: number;
  pdl: number;
  date: string;
}

/** OI at a specific price level */
export interface OILevel {
  price: number;
  call_oi: number;
  put_oi: number;
  total_oi: number;
  change_oi: number;
}

/** Complete OI profile */
export interface OIProfile {
  symbol: string;
  levels: OILevel[];
  max_pain: number;
  pcr: number;
  timestamp: number;
}

/** EMA hierarchy color states */
export type EMAHierarchy =
  | "dark_green"
  | "light_green"
  | "yellow"
  | "light_purple"
  | "blue";

/** Mapping of hierarchy to display colors */
export const HIERARCHY_COLORS: Record<EMAHierarchy, string> = {
  dark_green: "#166534",
  light_green: "#4ade80",
  yellow: "#facc15",
  light_purple: "#c084fc",
  blue: "#3b82f6",
};

/** Mapping of hierarchy to labels */
export const HIERARCHY_LABELS: Record<EMAHierarchy, string> = {
  dark_green: "Strong Bullish",
  light_green: "Bullish",
  yellow: "Neutral",
  light_purple: "Bearish",
  blue: "Strong Bearish",
};

/** EMA values for a single timeframe */
export interface EMAValues {
  symbol: string;
  timeframe: number;
  ema_12: number | null;
  ema_23: number | null;
  ema_41: number | null;
  ema_68: number | null;
  last_close: number;
  timestamp: number;
}

/** RSI divergence types */
export type DivergenceType =
  | "regular_bullish"
  | "regular_bearish"
  | "hidden_bullish"
  | "hidden_bearish";

/** RSI divergence detection */
export interface RSIDivergence {
  symbol: string;
  timeframe: number;
  divergence_type: DivergenceType;
  price_at_detection: number;
  rsi_at_detection: number;
  timestamp: number;
  lookback_bars: number;
}

/** Single cell in the confirmation matrix */
export interface ConfirmationCell {
  symbol: string;
  timeframe: number;
  hierarchy: EMAHierarchy;
  ema_values: EMAValues;
  rsi: number;
  divergence: RSIDivergence | null;
}

/** Full confirmation matrix */
export interface ConfirmationMatrix {
  symbol: string;
  cells: ConfirmationCell[];
  timestamp: number;
}

/** Rejection signal */
export interface RejectionSignal {
  symbol: string;
  timeframe: number;
  direction: "bullish" | "bearish";
  trigger_price: number;
  oi_level: number;
  oi_value: number;
  candles: OHLCV[];
  timestamp: number;
  confidence: number;
}

/** Alert levels */
export type AlertLevel = "info" | "warning" | "critical";

/** Trading alert */
export interface TradingAlert {
  id: string;
  symbol: string;
  level: AlertLevel;
  title: string;
  message: string;
  signal_type: string;
  data: Record<string, unknown>;
  timestamp: number;
  requires_sound: boolean;
}

/** WebSocket message from backend */
export interface WSMessage {
  type:
    | "initial_data"
    | "candle_update"
    | "signal"
    | "oi_update"
    | "alert"
    | "update";
  channel?: string;
  symbol?: string;
  data: Record<string, unknown>;
}

/** Dashboard data payload */
export interface DashboardData {
  matrix: ConfirmationMatrix;
  oi_profile: OIProfile | null;
  pdl: PreviousDayLevels | null;
  candles_5m: OHLCV[];
  timestamp?: number;
}

/** Auth status */
export interface AuthStatus {
  authenticated: boolean;
  app_id: string | null;
}
