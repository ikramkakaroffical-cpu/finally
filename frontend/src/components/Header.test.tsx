import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import Header from "./Header";

describe("Header", () => {
  it("shows total value, cash and P&L", () => {
    render(<Header totalValue={10250.5} cash={8000} unrealizedPnl={-12.3} status="connected" />);
    expect(screen.getByTestId("total-value")).toHaveTextContent("$10,250.50");
    expect(screen.getByTestId("cash-balance")).toHaveTextContent("$8,000.00");
    expect(screen.getByTestId("unrealized-pnl")).toHaveTextContent("-$12.30");
  });

  it.each([
    ["connected", "bg-green-500"],
    ["reconnecting", "bg-yellow-400"],
    ["connecting", "bg-yellow-400"],
    ["disconnected", "bg-red-500"],
  ] as const)("connection dot for %s", (status, color) => {
    render(<Header totalValue={null} cash={null} unrealizedPnl={null} status={status} />);
    const el = screen.getByTestId("connection-status");
    expect(el).toHaveAttribute("data-status", status);
    expect(el.querySelector("span")).toHaveClass(color);
  });

  it("shows placeholders before data loads", () => {
    render(<Header totalValue={null} cash={null} unrealizedPnl={null} status="connecting" />);
    expect(screen.getByTestId("total-value")).toHaveTextContent("—");
  });
});
