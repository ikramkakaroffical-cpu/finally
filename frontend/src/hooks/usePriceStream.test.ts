import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { usePriceStream } from "./usePriceStream";
import { priceUpdate } from "@/test/fixtures";

class FakeEventSource {
  static CONNECTING = 0;
  static OPEN = 1;
  static CLOSED = 2;
  static instances: FakeEventSource[] = [];
  readyState = FakeEventSource.CONNECTING;
  onopen: (() => void) | null = null;
  onmessage: ((ev: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  constructor(public url: string) {
    FakeEventSource.instances.push(this);
  }
  close() {
    this.closed = true;
    this.readyState = FakeEventSource.CLOSED;
  }
  open() {
    this.readyState = FakeEventSource.OPEN;
    this.onopen?.();
  }
  emit(data: unknown) {
    this.onmessage?.({ data: JSON.stringify(data) });
  }
}

beforeEach(() => {
  FakeEventSource.instances = [];
  vi.stubGlobal("EventSource", FakeEventSource);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("usePriceStream", () => {
  it("connects to /api/stream/prices and accumulates prices + history", () => {
    const { result } = renderHook(() => usePriceStream());
    const es = FakeEventSource.instances[0];
    expect(es.url).toBe("/api/stream/prices");
    expect(result.current.status).toBe("connecting");

    act(() => es.open());
    expect(result.current.status).toBe("connected");

    act(() => es.emit({ AAPL: priceUpdate("AAPL", 190, 189, 1000) }));
    act(() => es.emit({ AAPL: priceUpdate("AAPL", 191, 190, 1001) }));
    expect(result.current.prices.AAPL.price).toBe(191);
    expect(result.current.history.AAPL.map((p) => p.value)).toEqual([190, 191]);
    expect(result.current.sessionOpen.AAPL).toBe(190);
  });

  it("reports reconnecting while EventSource retries, disconnected when closed", () => {
    vi.useFakeTimers();
    const { result } = renderHook(() => usePriceStream());
    const es = FakeEventSource.instances[0];
    act(() => es.open());

    es.readyState = FakeEventSource.CONNECTING;
    act(() => es.onerror?.());
    expect(result.current.status).toBe("reconnecting");

    es.readyState = FakeEventSource.CLOSED;
    act(() => es.onerror?.());
    expect(result.current.status).toBe("disconnected");

    act(() => {
      vi.advanceTimersByTime(3000);
    });
    expect(FakeEventSource.instances).toHaveLength(2);
  });

  it("does not connect when disabled and closes on unmount", () => {
    renderHook(() => usePriceStream(undefined, false));
    expect(FakeEventSource.instances).toHaveLength(0);

    const { unmount } = renderHook(() => usePriceStream());
    unmount();
    expect(FakeEventSource.instances[0].closed).toBe(true);
  });
});
