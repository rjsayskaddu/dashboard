"use client";

import { useTradingStore } from "@/lib/store";
import {
  HIERARCHY_COLORS,
  HIERARCHY_LABELS,
  type ConfirmationCell,
  type EMAHierarchy,
} from "@/types/trading";

const TIMEFRAME_LABELS: Record<number, string> = {
  1: "1m",
  3: "3m",
  5: "5m",
  14: "14m",
  23: "23m",
  75: "75m",
};

/**
 * Confirmation Matrix component.
 *
 * Displays the EMA hierarchy across 6 timeframes with specific color-coding:
 *   Dark Green  — Strong Bullish (all EMAs stacked)
 *   Light Green — Bullish
 *   Yellow      — Neutral / Transitioning
 *   Light Purple — Bearish
 *   Blue        — Strong Bearish
 *
 * Each cell also shows RSI and divergence indicators.
 */
export default function ConfirmationMatrix() {
  const matrix = useTradingStore((s) => s.matrix);

  if (!matrix || matrix.cells.length === 0) {
    return (
      <div className="bg-[#0d0d14] rounded-lg border border-gray-800 p-4">
        <h3 className="text-sm font-medium text-gray-400 mb-2">
          Confirmation Matrix
        </h3>
        <div className="text-xs text-gray-600">
          Waiting for data...
        </div>
      </div>
    );
  }

  return (
    <div className="bg-[#0d0d14] rounded-lg border border-gray-800 p-3">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-medium text-gray-400">
          Confirmation Matrix
        </h3>
        <span className="text-[10px] text-gray-600">
          {matrix.symbol}
        </span>
      </div>

      {/* Header row */}
      <div className="grid grid-cols-6 gap-1 mb-1">
        {matrix.cells.map((cell: ConfirmationCell) => (
          <div
            key={cell.timeframe}
            className="text-center text-[10px] text-gray-500 font-mono"
          >
            {TIMEFRAME_LABELS[cell.timeframe] ?? `${cell.timeframe}m`}
          </div>
        ))}
      </div>

      {/* EMA Hierarchy row */}
      <div className="grid grid-cols-6 gap-1 mb-2">
        {matrix.cells.map((cell: ConfirmationCell) => (
          <MatrixCell key={cell.timeframe} cell={cell} />
        ))}
      </div>

      {/* RSI row */}
      <div className="grid grid-cols-6 gap-1 mb-1">
        {matrix.cells.map((cell: ConfirmationCell) => (
          <div
            key={`rsi-${cell.timeframe}`}
            className="text-center text-[10px] font-mono"
          >
            <span
              className={
                cell.rsi >= 70
                  ? "text-red-400"
                  : cell.rsi <= 30
                    ? "text-green-400"
                    : "text-gray-400"
              }
            >
              {cell.rsi.toFixed(1)}
            </span>
          </div>
        ))}
      </div>

      {/* Divergence indicators */}
      <div className="grid grid-cols-6 gap-1">
        {matrix.cells.map((cell: ConfirmationCell) => (
          <div
            key={`div-${cell.timeframe}`}
            className="text-center text-[10px]"
          >
            {cell.divergence ? (
              <DivergenceBadge type={cell.divergence.divergence_type} />
            ) : (
              <span className="text-gray-800">--</span>
            )}
          </div>
        ))}
      </div>

      {/* Legend */}
      <div className="flex flex-wrap gap-2 mt-3 pt-2 border-t border-gray-800">
        {(
          Object.entries(HIERARCHY_COLORS) as [EMAHierarchy, string][]
        ).map(([key, color]) => (
          <div key={key} className="flex items-center gap-1">
            <span
              className="w-2.5 h-2.5 rounded-sm"
              style={{ backgroundColor: color }}
            />
            <span className="text-[9px] text-gray-500">
              {HIERARCHY_LABELS[key]}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

function MatrixCell({ cell }: { cell: ConfirmationCell }) {
  const color = HIERARCHY_COLORS[cell.hierarchy];
  const label = HIERARCHY_LABELS[cell.hierarchy];

  return (
    <div
      className="relative rounded-md p-1.5 text-center cursor-default transition-all hover:brightness-110"
      style={{ backgroundColor: `${color}20`, borderColor: color }}
      title={`${TIMEFRAME_LABELS[cell.timeframe] ?? cell.timeframe + "m"}: ${label}\nClose: ${cell.ema_values.last_close.toFixed(2)}\nEMA12: ${cell.ema_values.ema_12?.toFixed(2) ?? "N/A"}\nEMA23: ${cell.ema_values.ema_23?.toFixed(2) ?? "N/A"}\nEMA41: ${cell.ema_values.ema_41?.toFixed(2) ?? "N/A"}\nEMA68: ${cell.ema_values.ema_68?.toFixed(2) ?? "N/A"}`}
    >
      <div
        className="w-full h-6 rounded-sm"
        style={{ backgroundColor: color }}
      />
      {cell.divergence && (
        <div className="absolute -top-1 -right-1 w-2 h-2 rounded-full bg-yellow-400 animate-pulse" />
      )}
    </div>
  );
}

function DivergenceBadge({ type }: { type: string }) {
  const isBullish = type.includes("bullish");
  const isHidden = type.includes("hidden");

  return (
    <span
      className={`inline-block px-1 py-0.5 rounded text-[8px] font-bold ${
        isBullish
          ? "bg-green-900/40 text-green-400"
          : "bg-red-900/40 text-red-400"
      }`}
    >
      {isHidden ? "H" : "R"}
      {isBullish ? "B" : "B"}
    </span>
  );
}
