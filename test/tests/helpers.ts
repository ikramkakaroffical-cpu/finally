import { APIRequestContext, Locator, Page, expect } from '@playwright/test';

export const DEFAULT_TICKERS = ['AAPL', 'GOOGL', 'MSFT', 'AMZN', 'TSLA', 'NVDA', 'META', 'JPM', 'V', 'NFLX'];

/** Every data-testid the UI tests depend on lives here, so a rename is a one-line change. */
export const TID = {
  headerTotal: 'total-value',
  headerCash: 'cash-balance',
  connection: 'connection-status',
  watchRow: (t: string) => `watchlist-row-${t}`,
  watchPrice: (t: string) => `price-${t}`,
  watchRemove: (t: string) => `watchlist-remove-${t}`,
  watchAddInput: 'watchlist-add-input',
  watchAddButton: 'watchlist-add-button',
  tradeTicker: 'trade-ticker',
  tradeQty: 'trade-quantity',
  tradeBuy: 'buy-button',
  tradeSell: 'sell-button',
  tradeError: 'trade-error',
  positionsTable: 'positions-table',
  positionRow: (t: string) => `position-row-${t}`,
  positionQty: (t: string) => `position-qty-${t}`,
  heatmap: 'heatmap',
  heatmapTile: (t: string) => `heatmap-tile-${t}`,
  sparkline: (t: string) => `sparkline-${t}`,
  pnlChart: 'pnl-chart',
  mainChart: 'main-chart',
  mainChartTicker: 'main-chart-ticker',
  chatInput: 'chat-input',
  chatSend: 'chat-send',
  chatMessage: 'chat-message',
  chatLoading: 'chat-loading',
  chatAction: 'chat-action',
} as const;

/** "$10,000.00" / "-$12.5" / "10000" -> number */
export function parseMoney(text: string | null): number {
  if (!text) return NaN;
  const cleaned = text.replace(/[^0-9.\-]/g, '');
  return parseFloat(cleaned);
}

export async function moneyOf(locator: Locator): Promise<number> {
  return parseMoney(await locator.innerText());
}

/** Connection status, read from data-status (preferred) or from the element's text/class. */
export async function connectionState(page: Page): Promise<string> {
  const el = page.getByTestId(TID.connection);
  const attr = await el.getAttribute('data-status');
  if (attr) return attr.toLowerCase();
  const blob = `${(await el.getAttribute('class')) || ''} ${(await el.getAttribute('title')) || ''} ${(await el.getAttribute('aria-label')) || ''} ${await el.innerText().catch(() => '')}`.toLowerCase();
  if (blob.includes('reconnect')) return 'reconnecting';
  if (blob.includes('disconnect')) return 'disconnected';
  if (blob.includes('connected')) return 'connected';
  return blob.trim();
}

export async function openApp(page: Page) {
  await page.goto('/');
  await expect(page.getByTestId(TID.watchRow('AAPL'))).toBeVisible();
  await expect.poll(() => connectionState(page), { timeout: 15_000 }).toBe('connected');
}

/** Wait until the backend has a cached price for the ticker (simulator ticks every ~500ms). */
export async function waitForPrice(request: APIRequestContext, ticker: string): Promise<number> {
  let price: number | null = null;
  await expect
    .poll(
      async () => {
        const res = await request.get('/api/watchlist');
        const body = await res.json();
        const row = body.tickers.find((r: any) => r.ticker === ticker);
        price = row?.price ?? null;
        return price;
      },
      { timeout: 15_000 },
    )
    .not.toBeNull();
  return price as unknown as number;
}

export async function getPortfolio(request: APIRequestContext) {
  const res = await request.get('/api/portfolio');
  expect(res.status()).toBe(200);
  return res.json();
}

export async function positionQty(request: APIRequestContext, ticker: string): Promise<number> {
  const p = await getPortfolio(request);
  return p.positions.find((x: any) => x.ticker === ticker)?.quantity ?? 0;
}

/** Sell everything held in a ticker so later tests start clean. */
export async function closePosition(request: APIRequestContext, ticker: string) {
  const qty = await positionQty(request, ticker);
  if (qty > 0) {
    const res = await request.post('/api/portfolio/trade', { data: { ticker, quantity: qty, side: 'sell' } });
    expect(res.status(), await res.text()).toBe(200);
  }
}

export async function ensureNotWatched(request: APIRequestContext, ticker: string) {
  await request.delete(`/api/watchlist/${ticker}`); // 200 or 404, both fine
}

/** Read the first `data:` event from the SSE stream using Node's fetch. */
export async function readFirstSseEvent(baseURL: string, timeoutMs = 10_000): Promise<{ contentType: string; data: any }> {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(`${baseURL}/api/stream/prices`, { signal: ctrl.signal });
    const contentType = res.headers.get('content-type') || '';
    const reader = res.body!.getReader();
    const decoder = new TextDecoder();
    let buf = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) throw new Error('SSE stream ended before a data event');
      buf += decoder.decode(value, { stream: true });
      const events = buf.split('\n\n');
      buf = events.pop() || '';
      for (const ev of events) {
        const line = ev.split('\n').find((l) => l.startsWith('data:'));
        if (line) {
          ctrl.abort();
          return { contentType, data: JSON.parse(line.slice(5).trim()) };
        }
      }
    }
  } finally {
    clearTimeout(timer);
  }
}
