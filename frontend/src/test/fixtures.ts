import type { ChatMessage, Portfolio, Position, PriceUpdate, WatchlistItem } from "@/lib/types";

export function priceUpdate(ticker: string, price: number, previous = price, timestamp = 1_700_000_000): PriceUpdate {
  return {
    ticker,
    price,
    previous_price: previous,
    timestamp,
    change: price - previous,
    change_percent: previous ? ((price - previous) / previous) * 100 : 0,
    direction: price > previous ? "up" : price < previous ? "down" : "flat",
  };
}

export function position(ticker: string, quantity: number, avgCost: number, currentPrice = avgCost): Position {
  return {
    ticker,
    quantity,
    avg_cost: avgCost,
    current_price: currentPrice,
    market_value: quantity * currentPrice,
    unrealized_pnl: quantity * (currentPrice - avgCost),
    pnl_percent: ((currentPrice - avgCost) / avgCost) * 100,
    weight: 0,
  };
}

export function portfolio(cash: number, positions: Position[] = []): Portfolio {
  const pv = positions.reduce((s, p) => s + p.market_value, 0);
  return {
    cash_balance: cash,
    positions_value: pv,
    total_value: cash + pv,
    unrealized_pnl: positions.reduce((s, p) => s + p.unrealized_pnl, 0),
    positions,
  };
}

export function watchItem(ticker: string, price: number | null, sessionOpen: number | null = price): WatchlistItem {
  return {
    ticker,
    price,
    previous_price: price,
    session_open: sessionOpen,
    change_percent: null,
    direction: "flat",
    timestamp: 1_700_000_000,
  };
}

export function chatMessage(partial: Partial<ChatMessage> & Pick<ChatMessage, "role" | "content">): ChatMessage {
  return {
    id: partial.id ?? `m-${Math.random().toString(36).slice(2)}`,
    actions: null,
    created_at: "2026-01-01T00:00:00Z",
    ...partial,
  };
}
