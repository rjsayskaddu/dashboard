"use client";

import { useEffect, useRef, useCallback } from "react";
import {
  createChart,
  CandlestickSeries,
  HistogramSeries,
  ColorType,
  LineStyle,
  type IChartApi,
  type ISeriesApi,
  type CandlestickData,
  type HistogramData,
  type Time,
} from "lightweight-charts";
import { useTradingStore } from "@/lib/store";
import type { OHLCV } from "@/types/trading";

export default function CandlestickChart() {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<"Candlestick", Time> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram", Time> | null>(null);

  const candles = useTradingStore((s) => s.candles5m);
  const pdl = useTradingStore((s) => s.pdl);
  const activeSymbol = useTradingStore((s) => s.activeSymbol);

  useEffect(() => {
    if (!containerRef.current) return;

    const chart = createChart(containerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "#0a0a0f" },
        textColor: "#9ca3af",
      },
      grid: {
        vertLines: { color: "#1f2937" },
        horzLines: { color: "#1f2937" },
      },
      crosshair: {
        mode: 0,
      },
      rightPriceScale: {
        borderColor: "#1f2937",
        scaleMargins: { top: 0.1, bottom: 0.2 },
      },
      timeScale: {
        borderColor: "#1f2937",
        timeVisible: true,
        secondsVisible: false,
      },
      width: containerRef.current.clientWidth,
      height: containerRef.current.clientHeight,
    });

    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#22c55e",
      downColor: "#ef4444",
      borderUpColor: "#22c55e",
      borderDownColor: "#ef4444",
      wickUpColor: "#22c55e",
      wickDownColor: "#ef4444",
    });

    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "volume",
    });

    chart.priceScale("volume").applyOptions({
      scaleMargins: { top: 0.8, bottom: 0 },
    });

    chartRef.current = chart;
    candleSeriesRef.current = candleSeries;
    volumeSeriesRef.current = volumeSeries;

    const resizeObserver = new ResizeObserver((entries) => {
      for (const entry of entries) {
        const { width, height } = entry.contentRect;
        chart.applyOptions({ width, height });
      }
    });
    resizeObserver.observe(containerRef.current);

    return () => {
      resizeObserver.disconnect();
      chart.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
      volumeSeriesRef.current = null;
    };
  }, []);

  const toChartData = useCallback((data: OHLCV[]): CandlestickData<Time>[] => {
    return data.map((c) => ({
      time: c.timestamp as Time,
      open: c.open,
      high: c.high,
      low: c.low,
      close: c.close,
    }));
  }, []);

  const toVolumeData = useCallback((data: OHLCV[]): HistogramData<Time>[] => {
    return data.map((c) => ({
      time: c.timestamp as Time,
      value: c.volume,
      color: c.close >= c.open ? "rgba(34, 197, 94, 0.3)" : "rgba(239, 68, 68, 0.3)",
    }));
  }, []);

  useEffect(() => {
    if (!candleSeriesRef.current || !volumeSeriesRef.current || candles.length === 0) return;
    candleSeriesRef.current.setData(toChartData(candles));
    volumeSeriesRef.current.setData(toVolumeData(candles));
  }, [candles, toChartData, toVolumeData]);

  useEffect(() => {
    if (!candleSeriesRef.current || !pdl) return;
    const series = candleSeriesRef.current;
    
    series.createPriceLine({
      price: pdl.pdh,
      color: "#f97316",
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: true,
      title: "PDH",
    });
    series.createPriceLine({
      price: pdl.pdc,
      color: "#a78bfa",
      lineWidth: 1,
      lineStyle: LineStyle.Dotted,
      axisLabelVisible: true,
      title: "PDC",
    });
    series.createPriceLine({
      price: pdl.pdl,
      color: "#38bdf8",
      lineWidth: 1,
      lineStyle: LineStyle.Dashed,
      axisLabelVisible: true,
      title: "PDL",
    });
  }, [pdl]);

  return (
    <div className="relative flex-1">
      <div className="absolute top-2 left-3 z-10 flex items-center gap-3">
        <span className="text-sm font-mono text-gray-400">{activeSymbol}</span>
        <span className="text-xs text-gray-500">5m</span>
        {pdl && (
          <div className="flex gap-2 text-xs">
            <span className="text-orange-400">PDH {pdl.pdh.toFixed(2)}</span>
            <span className="text-purple-400">PDC {pdl.pdc.toFixed(2)}</span>
            <span className="text-sky-400">PDL {pdl.pdl.toFixed(2)}</span>
          </div>
        )}
      </div>
      <div ref={containerRef} className="w-full h-full min-h-[400px]" />
    </div>
  );
}
