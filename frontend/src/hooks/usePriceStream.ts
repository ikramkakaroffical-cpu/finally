"use client";

import { useEffect, useState } from "react";
import { API_BASE } from "@/lib/api";
import { appendHistory, parsePriceEvent, recordSessionOpen, type PriceHistory } from "@/lib/prices";
import type { ConnectionStatus, PriceMap } from "@/lib/types";

const MANUAL_RETRY_MS = 3000;

export interface PriceStreamState {
  prices: PriceMap;
  history: PriceHistory;
  sessionOpen: Record<string, number>;
  status: ConnectionStatus;
}

/**
 * Subscribes to GET /api/stream/prices with EventSource.
 * EventSource retries by itself while readyState is CONNECTING ("reconnecting");
 * if the browser gives up (CLOSED) we open a fresh connection after 3 s.
 */
export function usePriceStream(
  url: string = `${API_BASE}/api/stream/prices`,
  enabled: boolean = true,
): PriceStreamState {
  const [prices, setPrices] = useState<PriceMap>({});
  const [history, setHistory] = useState<PriceHistory>({});
  const [sessionOpen, setSessionOpen] = useState<Record<string, number>>({});
  const [status, setStatus] = useState<ConnectionStatus>("connecting");

  useEffect(() => {
    if (!enabled) return;
    if (typeof window === "undefined" || typeof window.EventSource === "undefined") {
      setStatus("disconnected");
      return;
    }

    let source: EventSource | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let disposed = false;

    const connect = () => {
      if (disposed) return;
      source = new EventSource(url);

      source.onopen = () => setStatus("connected");

      source.onmessage = (ev: MessageEvent<string>) => {
        const event = parsePriceEvent(ev.data);
        if (!event) return;
        setStatus("connected");
        setPrices((prev) => ({ ...prev, ...event }));
        setHistory((prev) => appendHistory(prev, event));
        setSessionOpen((prev) => recordSessionOpen(prev, event));
      };

      source.onerror = () => {
        if (!source) return;
        if (source.readyState === EventSource.CLOSED) {
          setStatus("disconnected");
          source.close();
          retryTimer = setTimeout(connect, MANUAL_RETRY_MS);
        } else {
          setStatus("reconnecting");
        }
      };
    };

    connect();

    return () => {
      disposed = true;
      if (retryTimer) clearTimeout(retryTimer);
      source?.close();
    };
  }, [url, enabled]);

  return { prices, history, sessionOpen, status };
}
