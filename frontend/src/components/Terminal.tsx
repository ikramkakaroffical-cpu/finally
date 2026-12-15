"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import ChatPanel from "./ChatPanel";
import Header from "./Header";
import Heatmap from "./Heatmap";
import MainChart from "./MainChart";
import PnlChart from "./PnlChart";
import PositionsTable from "./PositionsTable";
import TradeBar from "./TradeBar";
import Watchlist, { type WatchlistRowData } from "./Watchlist";
import { usePriceStream, type PriceStreamState } from "@/hooks/usePriceStream";
import { api as defaultApi, type Api } from "@/lib/api";
import { formatPrice } from "@/lib/format";
import { computeLivePositions, computeTotals } from "@/lib/portfolio";
import type { ChatActions, ChatMessage, Portfolio, Side, Snapshot, WatchlistItem } from "@/lib/types";

const HISTORY_REFRESH_MS = 30_000;

export interface TerminalProps {
  /** Injection points for tests. */
  apiClient?: Api;
  stream?: PriceStreamState;
}

function hasActions(actions: ChatActions | null | undefined): boolean {
  return (actions?.trades?.length ?? 0) > 0 || (actions?.watchlist_changes?.length ?? 0) > 0;
}

export default function Terminal({ apiClient, stream: injectedStream }: TerminalProps) {
  const api = apiClient ?? defaultApi;
  const liveStream = usePriceStream(undefined, !injectedStream);
  const stream = injectedStream ?? liveStream;
  const { prices, history, sessionOpen, status } = stream;

  const [portfolio, setPortfolio] = useState<Portfolio | null>(null);
  const [watchlist, setWatchlist] = useState<WatchlistItem[]>([]);
  const [snapshots, setSnapshots] = useState<Snapshot[]>([]);
  const [selected, setSelected] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [chatOpen, setChatOpen] = useState(true);

  const refreshPortfolio = useCallback(async () => {
    try {
      setPortfolio(await api.getPortfolio());
    } catch (err) {
      console.error("portfolio load failed", err);
    }
  }, [api]);

  const refreshWatchlist = useCallback(async () => {
    try {
      const data = await api.getWatchlist();
      setWatchlist(data.tickers ?? []);
    } catch (err) {
      console.error("watchlist load failed", err);
    }
  }, [api]);

  const refreshHistory = useCallback(async () => {
    try {
      const data = await api.getHistory();
      setSnapshots(data.snapshots ?? []);
    } catch (err) {
      console.error("history load failed", err);
    }
  }, [api]);

  // Initial load + periodic snapshot refresh (backend records one every 30 s).
  useEffect(() => {
    refreshPortfolio();
    refreshWatchlist();
    refreshHistory();
    api
      .getChat()
      .then((d) => setMessages(d.messages ?? []))
      .catch((err) => console.error("chat load failed", err));
    const id = setInterval(refreshHistory, HISTORY_REFRESH_MS);
    return () => clearInterval(id);
  }, [api, refreshPortfolio, refreshWatchlist, refreshHistory]);

  // Default selection: first watchlist ticker.
  useEffect(() => {
    if (!selected && watchlist.length > 0) setSelected(watchlist[0].ticker);
  }, [selected, watchlist]);

  const livePositions = useMemo(
    () => computeLivePositions(portfolio?.positions ?? [], prices),
    [portfolio, prices],
  );
  const totals = useMemo(
    () => (portfolio ? computeTotals(portfolio.cash_balance, portfolio.positions, prices) : null),
    [portfolio, prices],
  );

  const rows: WatchlistRowData[] = useMemo(
    () =>
      watchlist.map((w) => ({
        ticker: w.ticker,
        price: prices[w.ticker]?.price ?? w.price ?? null,
        sessionOpen: w.session_open ?? sessionOpen[w.ticker] ?? null,
        history: history[w.ticker] ?? [],
      })),
    [watchlist, prices, sessionOpen, history],
  );

  const selectedPrice = selected ? (prices[selected]?.price ?? watchlist.find((w) => w.ticker === selected)?.price ?? null) : null;
  const selectedOpen = selected
    ? (watchlist.find((w) => w.ticker === selected)?.session_open ?? sessionOpen[selected] ?? null)
    : null;

  const handleTrade = useCallback(
    async (ticker: string, quantity: number, side: Side) => {
      const res = await api.trade(ticker, quantity, side);
      if (res?.portfolio) setPortfolio(res.portfolio);
      else await refreshPortfolio();
      refreshHistory();
      refreshWatchlist();
      const trade = res?.trade as { price?: number } | undefined;
      const at = trade?.price != null ? ` @ $${formatPrice(trade.price)}` : "";
      return `${side === "buy" ? "Bought" : "Sold"} ${quantity} ${ticker}${at}`;
    },
    [api, refreshHistory, refreshPortfolio, refreshWatchlist],
  );

  const handleAdd = useCallback(
    async (ticker: string) => {
      await api.addTicker(ticker);
      await refreshWatchlist();
    },
    [api, refreshWatchlist],
  );

  const handleRemove = useCallback(
    async (ticker: string) => {
      await api.removeTicker(ticker);
      await refreshWatchlist();
    },
    [api, refreshWatchlist],
  );

  const handleSend = useCallback(
    async (text: string) => {
      const optimistic: ChatMessage = {
        id: `local-${Date.now()}`,
        role: "user",
        content: text,
        actions: null,
        created_at: new Date().toISOString(),
      };
      setMessages((m) => [...m, optimistic]);
      setChatLoading(true);
      setChatError(null);
      try {
        const res = await api.sendChat(text);
        setMessages((m) => [...m, res.message]);
        if (hasActions(res.message?.actions)) {
          refreshPortfolio();
          refreshWatchlist();
          refreshHistory();
        }
      } catch (err) {
        setChatError(err instanceof Error ? err.message : "Chat request failed");
      } finally {
        setChatLoading(false);
      }
    },
    [api, refreshHistory, refreshPortfolio, refreshWatchlist],
  );

  return (
    <div className="flex h-screen min-h-[640px] flex-col">
      <Header
        totalValue={totals?.totalValue ?? null}
        cash={portfolio?.cash_balance ?? null}
        unrealizedPnl={totals?.unrealizedPnl ?? null}
        status={status}
      />
      <div className="flex min-h-0 flex-1 gap-1.5 p-1.5">
        <div className="w-[340px] shrink-0">
          <Watchlist
            rows={rows}
            selected={selected}
            onSelect={setSelected}
            onAdd={handleAdd}
            onRemove={handleRemove}
          />
        </div>

        <main className="flex min-w-0 flex-1 flex-col gap-1.5">
          <div className="min-h-[220px] flex-[3]">
            <MainChart
              ticker={selected}
              price={selectedPrice}
              sessionOpen={selectedOpen}
              history={selected ? (history[selected] ?? []) : []}
            />
          </div>
          <TradeBar defaultTicker={selected} onTrade={handleTrade} />
          <div className="grid min-h-[200px] flex-[2] grid-cols-1 gap-1.5 lg:grid-cols-2">
            <Heatmap positions={livePositions} onSelect={setSelected} />
            <PnlChart snapshots={snapshots} />
          </div>
          <div className="min-h-[140px] flex-[2]">
            <PositionsTable positions={livePositions} onSelect={setSelected} />
          </div>
        </main>

        <div className="shrink-0">
          <ChatPanel
            messages={messages}
            loading={chatLoading}
            error={chatError}
            open={chatOpen}
            onToggle={() => setChatOpen((o) => !o)}
            onSend={handleSend}
          />
        </div>
      </div>
    </div>
  );
}
