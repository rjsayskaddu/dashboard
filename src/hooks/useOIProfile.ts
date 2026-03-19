"use client";

import { useMemo } from "react";
import { useTradingStore } from "@/lib/store";
import type { OILevel } from "@/types/trading";

/**
 * Custom hook to compute OI Profile visualization data.
 *
 * Transforms raw OI levels into a format suitable for rendering
 * as horizontal bars on the right side of the price chart.
 *
 * Returns:
 *   - sorted levels (by price ascending)
 *   - normalized bar widths (0-1 scale relative to max OI)
 *   - call/put split for coloring
 */
export interface OIBarData {
  price: number;
  callOI: number;
  putOI: number;
  totalOI: number;
  /** Normalized width 0-1 relative to max OI */
  normalizedTotal: number;
  /** Normalized call portion 0-1 of this bar */
  callRatio: number;
  isMaxPain: boolean;
}

export function useOIProfile(): {
  bars: OIBarData[];
  maxPain: number;
  pcr: number;
  hasData: boolean;
} {
  const oiProfile = useTradingStore((s) => s.oiProfile);

  return useMemo(() => {
    if (!oiProfile || oiProfile.levels.length === 0) {
      return { bars: [], maxPain: 0, pcr: 0, hasData: false };
    }

    const maxOI = Math.max(...oiProfile.levels.map((l) => l.total_oi), 1);

    const bars: OIBarData[] = oiProfile.levels
      .slice()
      .sort((a: OILevel, b: OILevel) => a.price - b.price)
      .map((level: OILevel) => ({
        price: level.price,
        callOI: level.call_oi,
        putOI: level.put_oi,
        totalOI: level.total_oi,
        normalizedTotal: level.total_oi / maxOI,
        callRatio:
          level.total_oi > 0 ? level.call_oi / level.total_oi : 0,
        isMaxPain: level.price === oiProfile.max_pain,
      }));

    return {
      bars,
      maxPain: oiProfile.max_pain,
      pcr: oiProfile.pcr,
      hasData: true,
    };
  }, [oiProfile]);
}
