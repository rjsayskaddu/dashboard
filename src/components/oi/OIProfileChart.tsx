"use client";

import { useOIProfile, type OIBarData } from "@/hooks/useOIProfile";

/**
 * OI Profile — horizontal bar chart rendered on the right side of the main price axis.
 *
 * Shows call OI (green) and put OI (red) stacked horizontally at each price level.
 * Max Pain level is highlighted.
 */
export default function OIProfileChart() {
  const { bars, maxPain, pcr, hasData } = useOIProfile();

  if (!hasData) {
    return (
      <div className="w-48 flex items-center justify-center text-xs text-gray-500">
        No OI data
      </div>
    );
  }

  const maxWidth = 140; // px

  return (
    <div className="w-52 flex flex-col bg-[#0d0d14] border-l border-gray-800">
      {/* Header */}
      <div className="px-2 py-1.5 border-b border-gray-800">
        <div className="flex items-center justify-between text-xs">
          <span className="text-gray-400 font-medium">OI Profile</span>
          <span className="text-gray-500">PCR: {pcr.toFixed(2)}</span>
        </div>
        <div className="flex items-center gap-3 mt-1 text-[10px]">
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-sm bg-emerald-500/60" />
            <span className="text-gray-500">Call</span>
          </span>
          <span className="flex items-center gap-1">
            <span className="w-2 h-2 rounded-sm bg-rose-500/60" />
            <span className="text-gray-500">Put</span>
          </span>
        </div>
      </div>

      {/* Bars */}
      <div className="flex-1 overflow-y-auto py-1">
        {bars.map((bar: OIBarData) => (
          <div
            key={bar.price}
            className={`flex items-center gap-1 px-1.5 py-0.5 ${
              bar.isMaxPain ? "bg-yellow-500/10" : ""
            }`}
          >
            {/* Price label */}
            <span
              className={`w-14 text-right text-[10px] font-mono shrink-0 ${
                bar.isMaxPain ? "text-yellow-400 font-bold" : "text-gray-500"
              }`}
            >
              {bar.price.toFixed(0)}
            </span>

            {/* Stacked bar */}
            <div className="flex-1 flex h-3 rounded-sm overflow-hidden bg-gray-900">
              {/* Call OI (green) */}
              <div
                className="h-full bg-emerald-500/50 transition-all duration-300"
                style={{
                  width: `${bar.normalizedTotal * bar.callRatio * maxWidth}px`,
                }}
              />
              {/* Put OI (red) */}
              <div
                className="h-full bg-rose-500/50 transition-all duration-300"
                style={{
                  width: `${bar.normalizedTotal * (1 - bar.callRatio) * maxWidth}px`,
                }}
              />
            </div>
          </div>
        ))}
      </div>

      {/* Footer: Max Pain */}
      <div className="px-2 py-1 border-t border-gray-800 text-[10px]">
        <span className="text-yellow-400">
          Max Pain: {maxPain.toFixed(0)}
        </span>
      </div>
    </div>
  );
}
