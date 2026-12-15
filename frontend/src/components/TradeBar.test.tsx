import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import TradeBar from "./TradeBar";

describe("TradeBar", () => {
  it("pre-fills the selected ticker", () => {
    render(<TradeBar defaultTicker="NVDA" onTrade={vi.fn()} />);
    expect(screen.getByTestId("trade-ticker")).toHaveValue("NVDA");
  });

  it("submits a buy and a sell", async () => {
    const onTrade = vi.fn().mockResolvedValue("ok");
    render(<TradeBar onTrade={onTrade} />);
    await userEvent.type(screen.getByTestId("trade-ticker"), "aapl");
    await userEvent.type(screen.getByTestId("trade-quantity"), "2.5");
    await userEvent.click(screen.getByTestId("buy-button"));
    expect(onTrade).toHaveBeenCalledWith("AAPL", 2.5, "buy");
    expect(await screen.findByTestId("trade-status")).toHaveTextContent("ok");

    await userEvent.type(screen.getByTestId("trade-quantity"), "1");
    await userEvent.click(screen.getByTestId("sell-button"));
    expect(onTrade).toHaveBeenLastCalledWith("AAPL", 1, "sell");
  });

  it("validates quantity before calling the API", async () => {
    const onTrade = vi.fn();
    render(<TradeBar defaultTicker="AAPL" onTrade={onTrade} />);
    await userEvent.click(screen.getByTestId("buy-button"));
    expect(onTrade).not.toHaveBeenCalled();
    expect(screen.getByTestId("trade-error")).toHaveTextContent(/greater than 0/);
  });

  it("shows the API error message", async () => {
    const onTrade = vi.fn().mockRejectedValue(new Error("Insufficient cash"));
    render(<TradeBar defaultTicker="AAPL" onTrade={onTrade} />);
    await userEvent.type(screen.getByTestId("trade-quantity"), "1000");
    await userEvent.click(screen.getByTestId("buy-button"));
    expect(await screen.findByTestId("trade-error")).toHaveTextContent("Insufficient cash");
  });
});
