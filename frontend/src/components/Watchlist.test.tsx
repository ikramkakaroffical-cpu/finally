import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import Watchlist, { type WatchlistRowData } from "./Watchlist";

function rows(overrides: Partial<WatchlistRowData>[] = []): WatchlistRowData[] {
  const base: WatchlistRowData[] = [
    { ticker: "AAPL", price: 190, sessionOpen: 180, history: [] },
    {
      ticker: "TSLA",
      price: 250,
      sessionOpen: 260,
      history: [
        { time: 1, value: 255 },
        { time: 2, value: 250 },
      ],
    },
  ];
  return base.map((r, i) => ({ ...r, ...(overrides[i] ?? {}) }));
}

function setup(props: Partial<React.ComponentProps<typeof Watchlist>> = {}) {
  const onAdd = vi.fn().mockResolvedValue(undefined);
  const onRemove = vi.fn().mockResolvedValue(undefined);
  const onSelect = vi.fn();
  const utils = render(
    <Watchlist rows={rows()} selected="AAPL" onSelect={onSelect} onAdd={onAdd} onRemove={onRemove} {...props} />,
  );
  return { ...utils, onAdd, onRemove, onSelect };
}

afterEach(() => {
  vi.useRealTimers();
});

describe("Watchlist", () => {
  it("renders a row per ticker with price and session change", () => {
    setup();
    expect(screen.getByTestId("watchlist-row-AAPL")).toBeInTheDocument();
    expect(screen.getByTestId("watchlist-row-TSLA")).toBeInTheDocument();
    expect(screen.getByTestId("price-AAPL")).toHaveTextContent("190.00");
    expect(screen.getByTestId("change-AAPL")).toHaveTextContent("+5.56%");
    expect(screen.getByTestId("change-TSLA")).toHaveTextContent("-3.85%");
    expect(screen.getByTestId("watchlist-row-AAPL")).toHaveAttribute("data-selected", "true");
    expect(screen.getByText("Chg (session)")).toBeInTheDocument();
  });

  it("draws a sparkline when there is history", () => {
    setup();
    expect(screen.getByTestId("sparkline-TSLA").querySelector("polyline")).not.toBeNull();
    expect(screen.getByTestId("sparkline-AAPL").querySelector("polyline")).toBeNull();
  });

  it("flashes green on an uptick and clears after ~500ms", () => {
    vi.useFakeTimers();
    const { rerender, onAdd, onRemove, onSelect } = setup();
    const price = () => screen.getByTestId("price-AAPL");
    expect(price()).toHaveAttribute("data-flash", "none");

    rerender(
      <Watchlist
        rows={rows([{ price: 191 }])}
        selected="AAPL"
        onSelect={onSelect}
        onAdd={onAdd}
        onRemove={onRemove}
      />,
    );
    expect(price()).toHaveAttribute("data-flash", "up");
    expect(price()).toHaveClass("flash-up");

    act(() => {
      vi.advanceTimersByTime(520);
    });
    expect(price()).toHaveAttribute("data-flash", "none");
    expect(price()).not.toHaveClass("flash-up");
  });

  it("flashes red on a downtick", () => {
    const { rerender, onAdd, onRemove, onSelect } = setup();
    rerender(
      <Watchlist
        rows={rows([{ price: 189 }])}
        selected="AAPL"
        onSelect={onSelect}
        onAdd={onAdd}
        onRemove={onRemove}
      />,
    );
    expect(screen.getByTestId("price-AAPL")).toHaveAttribute("data-flash", "down");
    expect(screen.getByTestId("price-AAPL")).toHaveClass("flash-down");
  });

  it("selects a ticker on click", async () => {
    const { onSelect } = setup();
    await userEvent.click(screen.getByTestId("watchlist-row-TSLA"));
    expect(onSelect).toHaveBeenCalledWith("TSLA");
  });

  it("adds a ticker (uppercased)", async () => {
    const { onAdd } = setup();
    await userEvent.type(screen.getByTestId("watchlist-add-input"), "pypl");
    await userEvent.click(screen.getByTestId("watchlist-add-button"));
    expect(onAdd).toHaveBeenCalledWith("PYPL");
    await waitFor(() => expect(screen.getByTestId("watchlist-add-input")).toHaveValue(""));
  });

  it("rejects an invalid ticker without calling the API", async () => {
    const { onAdd } = setup();
    fireEvent.change(screen.getByTestId("watchlist-add-input"), { target: { value: "A1" } });
    await userEvent.click(screen.getByTestId("watchlist-add-button"));
    expect(onAdd).not.toHaveBeenCalled();
    expect(screen.getByTestId("watchlist-error")).toHaveTextContent(/1–5 letters/);
  });

  it("shows the API error when add fails", async () => {
    const onAdd = vi.fn().mockRejectedValue(new Error("PYPL is already on the watchlist"));
    setup({ onAdd });
    await userEvent.type(screen.getByTestId("watchlist-add-input"), "PYPL");
    await userEvent.click(screen.getByTestId("watchlist-add-button"));
    expect(await screen.findByTestId("watchlist-error")).toHaveTextContent("already on the watchlist");
  });

  it("removes a ticker without selecting it", async () => {
    const { onRemove, onSelect } = setup();
    await userEvent.click(screen.getByTestId("watchlist-remove-TSLA"));
    expect(onRemove).toHaveBeenCalledWith("TSLA");
    expect(onSelect).not.toHaveBeenCalled();
  });
});
