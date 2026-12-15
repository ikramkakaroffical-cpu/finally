import type { PricePoint } from "@/lib/types";

export interface SparklineProps {
  points: PricePoint[];
  width?: number;
  height?: number;
  testId?: string;
}

/** Tiny inline SVG line. Green if last >= first, red otherwise. */
export default function Sparkline({ points, width = 80, height = 24, testId }: SparklineProps) {
  if (points.length < 2) {
    return <svg data-testid={testId} width={width} height={height} aria-hidden />;
  }
  const values = points.map((p) => p.value);
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const step = width / (points.length - 1);
  const d = values
    .map((v, i) => `${(i * step).toFixed(1)},${(height - 1 - ((v - min) / range) * (height - 2)).toFixed(1)}`)
    .join(" ");
  const up = values[values.length - 1] >= values[0];
  return (
    <svg data-testid={testId} width={width} height={height} aria-hidden>
      <polyline fill="none" stroke={up ? "#26a69a" : "#ef5350"} strokeWidth={1.25} points={d} />
    </svg>
  );
}
