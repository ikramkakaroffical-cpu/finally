import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import Heatmap from "./Heatmap";
import PnlChart, { snapshotsToPoints } from "./PnlChart";
import PositionsTable from "./PositionsTable";
import { computeLivePositions } from "@/lib/portfolio";
import { position, priceUpdate } from "@/test/fixtures";

const live = computeLivePositions([position("AAPL", 10, 100), position("TSLA", 2, 200)], {
  AAPL: priceUpdate("AAPL", 110),
  TSLA: priceUpdate("TSLA", 190),
});

describe("PositionsTable", () => {
  it("renders a row per position with P&L", () => {
    render(<PositionsTable positions={live} />);
    expect(screen.getByTestId("positions-table")).toBeInTheDocument();
    const aapl = screen.getByTestId("position-row-AAPL");
    expect(aapl).toHaveTextContent("AAPL");
    expect(aapl).toHaveTextContent("100.00"); // avg cost
    expect(aapl).toHaveTextContent("110.00"); // current price
    expect(aapl).toHaveTextContent("+$100.00");
    expect(aapl).toHaveTextContent("+10.00%");
    expect(screen.getByTestId("position-row-TSLA")).toHaveTextContent("-5.00%");
  });

  it("shows an empty state", () => {
    render(<PositionsTable positions={[]} />);
    expect(screen.getByText(/No open positions/)).toBeInTheDocument();
  });
});

describe("Heatmap", () => {
  it("renders one tile per position coloured by P&L", () => {
    render(<Heatmap positions={live} />);
    expect(screen.getByTestId("heatmap")).toBeInTheDocument();
    expect(screen.getByTestId("heatmap-tile-AAPL")).toHaveAttribute("data-pnl", "profit");
    expect(screen.getByTestId("heatmap-tile-TSLA")).toHaveAttribute("data-pnl", "loss");
    // AAPL is the bigger position, so its tile is larger
    const area = (id: string) => {
      const s = screen.getByTestId(id).style;
      return parseFloat(s.width) * parseFloat(s.height);
    };
    expect(area("heatmap-tile-AAPL")).toBeGreaterThan(area("heatmap-tile-TSLA"));
  });

  it("shows an empty state", () => {
    render(<Heatmap positions={[]} />);
    expect(screen.getByText("No positions")).toBeInTheDocument();
  });
});

describe("PnlChart", () => {
  it("converts snapshots to increasing per-second points", () => {
    const pts = snapshotsToPoints([
      { total_value: 10000, recorded_at: "2026-01-01T00:00:00Z" },
      { total_value: 10010, recorded_at: "2026-01-01T00:00:00.500Z" },
      { total_value: 10020, recorded_at: "2026-01-01T00:00:30Z" },
    ]);
    expect(pts).toHaveLength(2);
    expect(pts[0].value).toBe(10010);
    expect(pts[1].time - pts[0].time).toBe(30);
  });

  it("renders with data-points count", () => {
    render(<PnlChart snapshots={[{ total_value: 10000, recorded_at: "2026-01-01T00:00:00Z" }]} />);
    expect(screen.getByTestId("pnl-chart")).toHaveAttribute("data-points", "1");
  });
});
