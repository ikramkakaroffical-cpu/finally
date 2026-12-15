"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import Sparkline from "./Sparkline";
import { changeClass, formatPercent, formatPrice } from "@/lib/format";
import { sessionChangePercent } from "@/lib/portfolio";
import type { PricePoint } from "@/lib/types";

export interface WatchlistRowData {
  ticker: string;
  price: number | null;
  sessionOpen: number | null;
  history: PricePoint[];
}

export interface WatchlistProps {
  rows: WatchlistRowData[];
  selected: string | null;
  onSelect: (ticker: string) => void;
  onAdd: (ticker: string) => Promise<void>;
  onRemove: (ticker: string) => Promise<void>;
}

const TICKER_RE = /^[A-Z]{1,5}$/;

export default function Watchlist({ rows, selected, onSelect, onAdd, onRemove }: WatchlistProps) {
  const [input, setInput] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    const ticker = input.trim().toUpperCase();
    if (!TICKER_RE.test(ticker)) {
      setError("Ticker must be 1–5 letters");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await onAdd(ticker);
      setInput("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add ticker");
    } finally {
      setBusy(false);
    }
  };

  const remove = async (ticker: string) => {
    setError(null);
    try {
      await onRemove(ticker);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not remove ticker");
    }
  };

  return (
    <section className="panel h-full" data-testid="watchlist">
      <div className="panel-title">
        <span>Watchlist</span>
        <span className="font-mono normal-case tracking-normal">{rows.length}</span>
      </div>
      <div className="grid grid-cols-[1fr_auto_auto_auto_auto] items-center gap-x-2 border-b border-terminal-border px-3 py-1 text-[10px] uppercase tracking-wider text-terminal-muted">
        <span>Ticker</span>
        <span className="text-right">Price</span>
        <span className="w-16 text-right">Chg (session)</span>
        <span className="w-20" />
        <span className="w-4" />
      </div>
      <ul className="min-h-0 flex-1 overflow-y-auto">
        {rows.map((row) => (
          <WatchlistRow
            key={row.ticker}
            row={row}
            selected={row.ticker === selected}
            onSelect={onSelect}
            onRemove={remove}
          />
        ))}
        {rows.length === 0 && <li className="px-3 py-4 text-terminal-muted">No tickers. Add one below.</li>}
      </ul>
      <form onSubmit={submit} className="flex flex-col gap-1 border-t border-terminal-border p-2">
        <div className="flex gap-1">
          <input
            data-testid="watchlist-add-input"
            aria-label="Add ticker"
            className="input min-w-0 flex-1 uppercase"
            placeholder="Add ticker…"
            value={input}
            maxLength={5}
            onChange={(e) => setInput(e.target.value.toUpperCase())}
          />
          <button
            data-testid="watchlist-add-button"
            type="submit"
            disabled={busy}
            className="rounded-sm bg-secondary px-3 py-1 text-xs font-semibold text-white hover:brightness-110 disabled:opacity-50"
          >
            Add
          </button>
        </div>
        {error && (
          <p data-testid="watchlist-error" className="text-xs text-down">
            {error}
          </p>
        )}
      </form>
    </section>
  );
}

interface RowProps {
  row: WatchlistRowData;
  selected: boolean;
  onSelect: (ticker: string) => void;
  onRemove: (ticker: string) => void;
}

export function WatchlistRow({ row, selected, onSelect, onRemove }: RowProps) {
  const flash = usePriceFlash(row.price);
  const change = sessionChangePercent(row.price, row.sessionOpen);

  return (
    <li
      data-testid={`watchlist-row-${row.ticker}`}
      data-selected={selected ? "true" : "false"}
      onClick={() => onSelect(row.ticker)}
      className={`grid cursor-pointer grid-cols-[1fr_auto_auto_auto_auto] items-center gap-x-2 border-b border-terminal-border/50 px-3 py-1 font-mono tabular hover:bg-terminal-raised ${
        selected ? "bg-terminal-raised shadow-[inset_2px_0_0_#ecad0a]" : ""
      }`}
    >
      <span className="font-semibold text-terminal-text">{row.ticker}</span>
      <span
        data-testid={`price-${row.ticker}`}
        data-flash={flash ?? "none"}
        className={`price-cell rounded-sm px-1 text-right ${flash === "up" ? "flash-up" : ""} ${
          flash === "down" ? "flash-down" : ""
        }`}
      >
        {formatPrice(row.price)}
      </span>
      <span data-testid={`change-${row.ticker}`} className={`w-16 text-right text-xs ${changeClass(change)}`}>
        {formatPercent(change)}
      </span>
      <span className="w-20">
        <Sparkline points={row.history} testId={`sparkline-${row.ticker}`} />
      </span>
      <button
        type="button"
        data-testid={`watchlist-remove-${row.ticker}`}
        aria-label={`Remove ${row.ticker}`}
        title={`Remove ${row.ticker}`}
        onClick={(e) => {
          e.stopPropagation();
          onRemove(row.ticker);
        }}
        className="w-4 text-terminal-muted hover:text-down"
      >
        ×
      </button>
    </li>
  );
}

/** Returns "up"/"down" for ~500ms after the price changes, then null. */
export function usePriceFlash(price: number | null, durationMs = 500): "up" | "down" | null {
  const prev = useRef<number | null>(price);
  const [flash, setFlash] = useState<"up" | "down" | null>(null);

  useEffect(() => {
    const before = prev.current;
    prev.current = price;
    if (price == null || before == null || price === before) return;
    setFlash(price > before ? "up" : "down");
    const t = setTimeout(() => setFlash(null), durationMs);
    return () => clearTimeout(t);
  }, [price, durationMs]);

  return flash;
}
