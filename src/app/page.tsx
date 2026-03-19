"use client";

import { useEffect, useState } from "react";
import { useTradingStore } from "@/lib/store";
import CandlestickChart from "@/components/chart/CandlestickChart";
import OIProfileChart from "@/components/oi/OIProfileChart";
import ConfirmationMatrix from "@/components/matrix/ConfirmationMatrix";
import AlertPanel from "@/components/alerts/AlertPanel";

const SYMBOLS = [
  { value: "NSE:NIFTY50-INDEX", label: "Nifty 50" },
  { value: "NSE:BANKNIFTY-INDEX", label: "Bank Nifty" },
];

export default function Home() {
  const connected = useTradingStore((s) => s.connected);
  const authenticated = useTradingStore((s) => s.authenticated);
  const activeSymbol = useTradingStore((s) => s.activeSymbol);
  const setActiveSymbol = useTradingStore((s) => s.setActiveSymbol);
  const connect = useTradingStore((s) => s.connect);
  const fetchAuthStatus = useTradingStore((s) => s.fetchAuthStatus);
  const fetchDashboard = useTradingStore((s) => s.fetchDashboard);

  useEffect(() => {
    connect();
    fetchAuthStatus();
    fetchDashboard(activeSymbol);
  }, [connect, fetchAuthStatus, fetchDashboard, activeSymbol]);

  const handleSymbolChange = (e: React.ChangeEvent<HTMLSelectElement>) => {
    setActiveSymbol(e.target.value);
  };

  return (
    <main className="min-h-screen bg-neutral-950 text-gray-300">
      <div className="flex flex-col h-screen">
        {/* Header */}
        <header className="flex items-center justify-between px-4 py-2 border-b border-gray-800 bg-neutral-900/50">
          <div className="flex items-center gap-4">
            <h1 className="text-lg font-semibold tracking-tight">
              <span className="text-emerald-400">Trade</span>
              <span className="text-gray-500">Flow</span>
            </h1>
            
            <select
              value={activeSymbol}
              onChange={handleSymbolChange}
              className="px-3 py-1.5 text-sm bg-neutral-800 border border-gray-700 rounded-md focus:outline-none focus:border-emerald-500"
            >
              {SYMBOLS.map((s) => (
                <option key={s.value} value={s.value}>
                  {s.label}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-center gap-4 text-xs">
            <div className="flex items-center gap-2">
              <span
                className={`w-2 h-2 rounded-full ${
                  connected ? "bg-emerald-500 animate-pulse" : "bg-gray-600"
                }`}
              />
              <span className="text-gray-500">
                {connected ? "Live" : "Disconnected"}
              </span>
            </div>
            <div className="flex items-center gap-2">
              <span
                className={`w-2 h-2 rounded-full ${
                  authenticated ? "bg-blue-500" : "bg-yellow-500"
                }`}
              />
              <span className="text-gray-500">
                {authenticated ? "Fyers OK" : "Fyers Auth"}
              </span>
            </div>
          </div>
        </header>

        {/* Main Content */}
        <div className="flex flex-1 overflow-hidden">
          {/* Chart + OI Profile */}
          <div className="flex flex-1">
            <CandlestickChart />
            <OIProfileChart />
          </div>

          {/* Sidebar */}
          <aside className="w-72 flex flex-col gap-3 p-3 border-l border-gray-800 bg-neutral-900/30 overflow-y-auto">
            <ConfirmationMatrix />
            <AlertPanel />
          </aside>
        </div>
      </div>
    </main>
  );
}
