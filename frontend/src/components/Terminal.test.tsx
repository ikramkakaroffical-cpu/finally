import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import Terminal from "./Terminal";
import { ApiError, type Api } from "@/lib/api";
import type { PriceStreamState } from "@/hooks/usePriceStream";
import { chatMessage, portfolio, position, priceUpdate, watchItem } from "@/test/fixtures";

function makeApi(overrides: Partial<Api> = {}): Api {
  return {
    getPortfolio: vi.fn().mockResolvedValue(portfolio(9000, [position("AAPL", 5, 200)])),
    trade: vi.fn(),
    getHistory: vi.fn().mockResolvedValue({ snapshots: [{ total_value: 10000, recorded_at: "2026-01-01T00:00:00Z" }] }),
    getWatchlist: vi.fn().mockResolvedValue({ tickers: [watchItem("AAPL", 200), watchItem("TSLA", 250)] }),
    addTicker: vi.fn().mockResolvedValue({ ticker: "PYPL" }),
    removeTicker: vi.fn().mockResolvedValue({ ticker: "TSLA", removed: true }),
    getChat: vi.fn().mockResolvedValue({ messages: [] }),
    sendChat: vi.fn(),
    ...overrides,
  } as Api;
}

const stream: PriceStreamState = {
  prices: { AAPL: priceUpdate("AAPL", 210, 200), TSLA: priceUpdate("TSLA", 240, 250) },
  history: {},
  sessionOpen: {},
  status: "connected",
};

describe("Terminal", () => {
  it("loads data and computes the live total from SSE prices × positions + cash", async () => {
    render(<Terminal apiClient={makeApi()} stream={stream} />);
    // 9000 cash + 5 × 210 live = 10,050
    await waitFor(() => expect(screen.getByTestId("total-value")).toHaveTextContent("$10,050.00"));
    expect(screen.getByTestId("cash-balance")).toHaveTextContent("$9,000.00");
    expect(screen.getByTestId("connection-status")).toHaveAttribute("data-status", "connected");
    expect(await screen.findByTestId("watchlist-row-AAPL")).toBeInTheDocument();
    expect(screen.getByTestId("position-row-AAPL")).toHaveTextContent("+$50.00");
    expect(screen.getByTestId("pnl-chart")).toHaveAttribute("data-points", "1");
    // First watchlist ticker is selected by default and fills the trade bar
    await waitFor(() => expect(screen.getByTestId("trade-ticker")).toHaveValue("AAPL"));
  });

  it("executes a trade and refreshes portfolio, history and watchlist", async () => {
    const after = portfolio(7000, [position("AAPL", 15, 200)]);
    const api = makeApi({
      trade: vi.fn().mockResolvedValue({ trade: { price: 200 }, portfolio: after }),
    });
    render(<Terminal apiClient={api} stream={stream} />);
    await waitFor(() => expect(screen.getByTestId("trade-ticker")).toHaveValue("AAPL"));
    await userEvent.type(screen.getByTestId("trade-quantity"), "10");
    await userEvent.click(screen.getByTestId("buy-button"));

    expect(api.trade).toHaveBeenCalledWith("AAPL", 10, "buy");
    await waitFor(() => expect(screen.getByTestId("cash-balance")).toHaveTextContent("$7,000.00"));
    expect(screen.getByTestId("trade-status")).toHaveTextContent("Bought 10 AAPL @ $200.00");
    expect(api.getHistory).toHaveBeenCalledTimes(2);
    expect(api.getWatchlist).toHaveBeenCalledTimes(2);
  });

  it("shows trade API errors", async () => {
    const api = makeApi({
      trade: vi.fn().mockRejectedValue(new ApiError("Insufficient cash", "INSUFFICIENT_CASH", 400)),
    });
    render(<Terminal apiClient={api} stream={stream} />);
    await screen.findByTestId("watchlist-row-AAPL");
    await userEvent.type(screen.getByTestId("trade-quantity"), "1000");
    await userEvent.click(screen.getByTestId("buy-button"));
    expect(await screen.findByTestId("trade-error")).toHaveTextContent("Insufficient cash");
  });

  it("sends a chat message, shows the reply and refreshes after actions", async () => {
    let resolve!: (v: unknown) => void;
    const api = makeApi({
      sendChat: vi.fn(
        () =>
          new Promise((r) => {
            resolve = r;
          }),
      ) as Api["sendChat"],
    });
    render(<Terminal apiClient={api} stream={stream} />);
    await screen.findByTestId("watchlist-row-AAPL");

    await userEvent.type(screen.getByTestId("chat-input"), "buy one apple");
    await userEvent.click(screen.getByTestId("chat-send"));
    expect(screen.getByTestId("chat-loading")).toBeInTheDocument();
    expect(screen.getAllByTestId("chat-message")[0]).toHaveTextContent("buy one apple");

    resolve({
      message: chatMessage({
        role: "assistant",
        content: "Mock: buying 1 share of AAPL.",
        actions: {
          trades: [{ ticker: "AAPL", side: "buy", quantity: 1, status: "executed", price: 210 }],
          watchlist_changes: [],
        },
      }),
    });

    expect(await screen.findByText("Mock: buying 1 share of AAPL.")).toBeInTheDocument();
    expect(screen.queryByTestId("chat-loading")).toBeNull();
    expect(screen.getByTestId("chat-action")).toHaveAttribute("data-status", "executed");
    await waitFor(() => expect(api.getPortfolio).toHaveBeenCalledTimes(2));
    expect(api.getWatchlist).toHaveBeenCalledTimes(2);
  });

  it("adds and removes watchlist tickers through the API", async () => {
    const api = makeApi();
    render(<Terminal apiClient={api} stream={stream} />);
    await screen.findByTestId("watchlist-row-TSLA");

    await userEvent.type(screen.getByTestId("watchlist-add-input"), "PYPL");
    await userEvent.click(screen.getByTestId("watchlist-add-button"));
    await waitFor(() => expect(api.addTicker).toHaveBeenCalledWith("PYPL"));

    await userEvent.click(screen.getByTestId("watchlist-remove-TSLA"));
    await waitFor(() => expect(api.removeTicker).toHaveBeenCalledWith("TSLA"));
    expect(api.getWatchlist).toHaveBeenCalledTimes(3);
  });
});
