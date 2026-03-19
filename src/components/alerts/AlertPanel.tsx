"use client";

import { useAlerts } from "@/hooks/useAlerts";
import type { TradingAlert } from "@/types/trading";

/**
 * Alert panel component — shows recent trading alerts with popup behavior.
 *
 * Critical alerts trigger:
 *   1. Web Audio API tone (via useAlerts hook)
 *   2. Browser Notification popup
 *   3. Visual highlight in this panel
 */
export default function AlertPanel() {
  const { alerts, unreadAlerts, clearAlerts } = useAlerts();

  return (
    <div className="bg-[#0d0d14] rounded-lg border border-gray-800 p-3">
      <div className="flex items-center justify-between mb-2">
        <div className="flex items-center gap-2">
          <h3 className="text-sm font-medium text-gray-400">Alerts</h3>
          {unreadAlerts > 0 && (
            <span className="px-1.5 py-0.5 text-[10px] font-bold rounded-full bg-red-500 text-white animate-pulse">
              {unreadAlerts}
            </span>
          )}
        </div>
        {unreadAlerts > 0 && (
          <button
            onClick={clearAlerts}
            className="text-[10px] text-gray-500 hover:text-gray-300 transition-colors"
          >
            Mark read
          </button>
        )}
      </div>

      <div className="space-y-1.5 max-h-64 overflow-y-auto">
        {alerts.length === 0 ? (
          <div className="text-xs text-gray-600 py-2">No alerts yet</div>
        ) : (
          alerts.map((alert: TradingAlert) => (
            <AlertItem key={alert.id} alert={alert} />
          ))
        )}
      </div>
    </div>
  );
}

function AlertItem({ alert }: { alert: TradingAlert }) {
  const borderColor =
    alert.level === "critical"
      ? "border-red-500/50"
      : alert.level === "warning"
        ? "border-yellow-500/50"
        : "border-gray-700";

  const bgColor =
    alert.level === "critical"
      ? "bg-red-500/5"
      : alert.level === "warning"
        ? "bg-yellow-500/5"
        : "bg-gray-900/30";

  const time = new Date(alert.timestamp * 1000).toLocaleTimeString("en-IN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });

  return (
    <div
      className={`rounded-md border ${borderColor} ${bgColor} p-2 transition-all`}
    >
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-1.5">
          {alert.level === "critical" && (
            <span className="w-1.5 h-1.5 rounded-full bg-red-500 animate-pulse" />
          )}
          <span className="text-xs font-medium text-gray-300">
            {alert.title}
          </span>
        </div>
        <span className="text-[9px] text-gray-600 shrink-0">{time}</span>
      </div>
      <p className="text-[10px] text-gray-500 mt-0.5 leading-relaxed">
        {alert.message}
      </p>
      <div className="flex items-center gap-2 mt-1">
        <span className="text-[9px] text-gray-600">{alert.signal_type}</span>
        <span className="text-[9px] text-gray-700">{alert.symbol}</span>
      </div>
    </div>
  );
}
