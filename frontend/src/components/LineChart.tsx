"use client";

import { useEffect, useRef } from "react";
import type { IChartApi, ISeriesApi, UTCTimestamp } from "lightweight-charts";
import type { PricePoint } from "@/lib/types";

export interface LineChartProps {
  data: PricePoint[];
  color?: string;
  /** Area fill under the line. */
  area?: boolean;
  className?: string;
}

/**
 * Thin wrapper over TradingView Lightweight Charts (canvas).
 * The library is loaded inside useEffect so the static export never touches `window` at build time.
 */
export default function LineChart({ data, color = "#209dd7", area = true, className = "" }: LineChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Area"> | ISeriesApi<"Line"> | null>(null);
  const dataRef = useRef<PricePoint[]>(data);
  dataRef.current = data;

  useEffect(() => {
    let disposed = false;
    (async () => {
      const lib = await import("lightweight-charts");
      if (disposed || !containerRef.current) return;
      const chart = lib.createChart(containerRef.current, {
        autoSize: true,
        layout: {
          background: { type: lib.ColorType.Solid, color: "transparent" },
          textColor: "#7d8896",
          fontSize: 11,
        },
        grid: {
          vertLines: { color: "rgba(42, 51, 64, 0.5)" },
          horzLines: { color: "rgba(42, 51, 64, 0.5)" },
        },
        rightPriceScale: { borderColor: "#2a3340" },
        timeScale: { borderColor: "#2a3340", timeVisible: true, secondsVisible: true },
        crosshair: { mode: lib.CrosshairMode.Normal },
      });
      const series = area
        ? chart.addAreaSeries({
            lineColor: color,
            topColor: `${color}55`,
            bottomColor: `${color}05`,
            lineWidth: 2,
          })
        : chart.addLineSeries({ color, lineWidth: 2 });
      series.setData(toSeries(dataRef.current));
      chart.timeScale().fitContent();
      chartRef.current = chart;
      seriesRef.current = series;
    })();

    return () => {
      disposed = true;
      chartRef.current?.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, [color, area]);

  useEffect(() => {
    if (!seriesRef.current) return;
    seriesRef.current.setData(toSeries(data));
  }, [data]);

  return <div ref={containerRef} className={`h-full w-full ${className}`} />;
}

function toSeries(points: PricePoint[]) {
  return points.map((p) => ({ time: p.time as UTCTimestamp, value: p.value }));
}
