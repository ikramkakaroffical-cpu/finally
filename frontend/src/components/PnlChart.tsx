"use client";

import { useMemo } from "react";
import LineChart from "./LineChart";
import type { PricePoint, Snapshot } from "@/lib/types";

/** Convert snapshots (ISO timestamps) to strictly increasing per-second points. */
export function snapshotsToPoints(snapshots: Snapshot[]): PricePoint[] {
  const out: PricePoint[] = [];
  for (const s of snapshots) {
    const ms = Date.parse(s.recorded_at);
    if (!Number.isFinite(ms) || !Number.isFinite(s.total_value)) continue;
    const time = Math.floor(ms / 1000);
    const last = out[out.length - 1];
    if (last && time < last.time) continue;
    if (last && time === last.time) {
      last.value = s.total_value;
    } else {
      out.push({ time, value: s.total_value });
    }
  }
  return out;
}

export default function PnlChart({ snapshots }: { snapshots: Snapshot[] }) {
  const points = useMemo(() => snapshotsToPoints(snapshots), [snapshots]);
  const first = points[0]?.value;
  const last = points[points.length - 1]?.value;
  const color = first != null && last != null && last < first ? "#ef5350" : "#26a69a";

  return (
    <section className="panel h-full" data-testid="pnl-chart" data-points={points.length}>
      <div className="panel-title">
        <span>Portfolio Value</span>
        <span className="font-mono normal-case tracking-normal">{points.length} pts</span>
      </div>
      <div className="relative min-h-0 flex-1">
        {points.length > 0 ? (
          <LineChart data={points} color={color} />
        ) : (
          <div className="flex h-full items-center justify-center text-terminal-muted">No snapshots yet</div>
        )}
      </div>
    </section>
  );
}
