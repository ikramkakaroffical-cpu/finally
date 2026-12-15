"use client";

import LineChart from "./LineChart";
import { changeClass, formatPercent, formatPrice } from "@/lib/format";
import { sessionChangePercent } from "@/lib/portfolio";
import type { PricePoint } from "@/lib/types";

export interface MainChartProps {
  ticker: string | null;
  price: number | null;
  sessionOpen: number | null;
  history: PricePoint[];
}

export default function MainChart({ ticker, price, sessionOpen, history }: MainChartProps) {
  const change = sessionChangePercent(price, sessionOpen);
  return (
    <section className="panel h-full" data-testid="main-chart">
      <div className="panel-title">
        <span>
          Chart{" "}
          <span data-testid="main-chart-ticker" className="ml-1 font-mono text-sm normal-case tracking-normal text-accent">
            {ticker ?? "—"}
          </span>
        </span>
        <span className="flex gap-3 font-mono normal-case tracking-normal">
          <span className="text-terminal-text">{formatPrice(price)}</span>
          <span className={changeClass(change)}>{formatPercent(change)}</span>
          <span className="text-terminal-muted">since page load</span>
        </span>
      </div>
      <div className="relative min-h-0 flex-1">
        {ticker && history.length > 1 ? (
          <LineChart data={history} color="#209dd7" />
        ) : (
          <div className="flex h-full items-center justify-center text-terminal-muted">
            {ticker ? "Waiting for price data…" : "Select a ticker from the watchlist"}
          </div>
        )}
      </div>
    </section>
  );
}
