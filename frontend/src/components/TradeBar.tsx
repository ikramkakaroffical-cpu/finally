"use client";

import { useEffect, useState, type FormEvent } from "react";
import type { Side } from "@/lib/types";

export interface TradeBarProps {
  /** Pre-fills the ticker when the user selects one elsewhere. */
  defaultTicker?: string | null;
  onTrade: (ticker: string, quantity: number, side: Side) => Promise<string | void>;
}

const TICKER_RE = /^[A-Z]{1,5}$/;

export default function TradeBar({ defaultTicker, onTrade }: TradeBarProps) {
  const [ticker, setTicker] = useState(defaultTicker ?? "");
  const [quantity, setQuantity] = useState("");
  const [pending, setPending] = useState<Side | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  useEffect(() => {
    if (defaultTicker) setTicker(defaultTicker);
  }, [defaultTicker]);

  const submit = async (side: Side, e?: FormEvent) => {
    e?.preventDefault();
    const t = ticker.trim().toUpperCase();
    const q = Number(quantity);
    setError(null);
    setStatus(null);
    if (!TICKER_RE.test(t)) {
      setError("Ticker must be 1–5 letters");
      return;
    }
    if (!Number.isFinite(q) || q <= 0) {
      setError("Quantity must be greater than 0");
      return;
    }
    setPending(side);
    try {
      const msg = await onTrade(t, q, side);
      setStatus(msg || `${side === "buy" ? "Bought" : "Sold"} ${q} ${t}`);
      setQuantity("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Trade failed");
    } finally {
      setPending(null);
    }
  };

  return (
    <form
      onSubmit={(e) => submit("buy", e)}
      className="panel flex-row flex-wrap items-center gap-2 px-3 py-2"
      data-testid="trade-bar"
    >
      <span className="text-[11px] font-semibold uppercase tracking-wider text-terminal-muted">Trade</span>
      <input
        data-testid="trade-ticker"
        aria-label="Ticker"
        className="input w-24 uppercase"
        placeholder="Ticker"
        value={ticker}
        maxLength={5}
        onChange={(e) => setTicker(e.target.value.toUpperCase())}
      />
      <input
        data-testid="trade-quantity"
        aria-label="Quantity"
        className="input w-28"
        placeholder="Quantity"
        type="number"
        min="0"
        step="any"
        inputMode="decimal"
        value={quantity}
        onChange={(e) => setQuantity(e.target.value)}
      />
      <button
        data-testid="buy-button"
        type="button"
        disabled={pending !== null}
        onClick={() => submit("buy")}
        className="rounded-sm bg-up px-4 py-1 text-xs font-bold text-white hover:brightness-110 disabled:opacity-50"
      >
        {pending === "buy" ? "Buying…" : "Buy"}
      </button>
      <button
        data-testid="sell-button"
        type="button"
        disabled={pending !== null}
        onClick={() => submit("sell")}
        className="rounded-sm bg-down px-4 py-1 text-xs font-bold text-white hover:brightness-110 disabled:opacity-50"
      >
        {pending === "sell" ? "Selling…" : "Sell"}
      </button>
      <span className="text-[11px] text-terminal-muted">Market order · instant fill</span>
      {error && (
        <span data-testid="trade-error" role="alert" className="text-xs text-down">
          {error}
        </span>
      )}
      {status && !error && (
        <span data-testid="trade-status" className="text-xs text-up">
          {status}
        </span>
      )}
    </form>
  );
}
