import { useMemo } from "react";
import { formatPercent } from "@/lib/format";
import { pnlColor, squarify } from "@/lib/portfolio";
import type { Position } from "@/lib/types";

// Layout space: 2:1 aspect, converted to percentages for absolute positioning.
const W = 200;
const H = 100;

export interface HeatmapProps {
  positions: Position[]; // live positions (market_value, pnl_percent in percent units)
  onSelect?: (ticker: string) => void;
}

export default function Heatmap({ positions, onSelect }: HeatmapProps) {
  const tiles = useMemo(
    () =>
      squarify(
        positions.map((p) => ({ ...p, value: p.market_value })),
        { x: 0, y: 0, w: W, h: H },
      ),
    [positions],
  );

  return (
    <section className="panel h-full" data-testid="heatmap">
      <div className="panel-title">
        <span>Positions Heatmap</span>
        <span className="font-mono normal-case tracking-normal">size = weight · color = P&amp;L</span>
      </div>
      <div className="relative min-h-0 flex-1 m-1">
        {tiles.length === 0 && (
          <div className="flex h-full items-center justify-center text-terminal-muted">No positions</div>
        )}
        {tiles.map((t) => (
          <button
            type="button"
            key={t.ticker}
            data-testid={`heatmap-tile-${t.ticker}`}
            data-pnl={t.pnl_percent > 0 ? "profit" : t.pnl_percent < 0 ? "loss" : "flat"}
            onClick={() => onSelect?.(t.ticker)}
            title={`${t.ticker}: ${(t.weight * 100).toFixed(1)}% of positions, ${formatPercent(t.pnl_percent)}`}
            className="absolute flex flex-col items-center justify-center overflow-hidden border border-terminal-bg font-mono text-terminal-text"
            style={{
              left: `${(t.x / W) * 100}%`,
              top: `${(t.y / H) * 100}%`,
              width: `${(t.w / W) * 100}%`,
              height: `${(t.h / H) * 100}%`,
              backgroundColor: pnlColor(t.pnl_percent),
            }}
          >
            <span className="text-xs font-bold">{t.ticker}</span>
            <span className="text-[10px]">{formatPercent(t.pnl_percent)}</span>
          </button>
        ))}
      </div>
    </section>
  );
}
