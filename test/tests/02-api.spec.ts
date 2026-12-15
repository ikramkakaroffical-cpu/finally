import { APIResponse, expect, test } from '@playwright/test';
// Money in API responses is rounded to 2 dp (API_CONTRACT), so money checks use toBeCloseTo(x, 1) = within 5 cents.
import {
  DEFAULT_TICKERS,
  closePosition,
  ensureNotWatched,
  getPortfolio,
  readFirstSseEvent,
  waitForPrice,
} from './helpers';

async function expectError(res: APIResponse, status: number, code: string) {
  expect(res.status(), await res.text()).toBe(status);
  const body = await res.json();
  expect(body.code).toBe(code);
  expect(typeof body.error).toBe('string');
  expect(body.error.length).toBeGreaterThan(0);
}

const trade = (request: any, ticker: any, quantity: any, side: any) =>
  request.post('/api/portfolio/trade', { data: { ticker, quantity, side } });

test.describe('@api System', () => {
  test('GET /api/health -> {status: ok}', async ({ request }) => {
    const res = await request.get('/api/health');
    expect(res.status()).toBe(200);
    expect(await res.json()).toEqual({ status: 'ok' });
  });

  test('GET /api/stream/prices is SSE with per-ticker price objects', async ({ baseURL }) => {
    const { contentType, data } = await readFirstSseEvent(baseURL!);
    expect(contentType).toContain('text/event-stream');
    for (const t of DEFAULT_TICKERS) {
      expect(data[t], `missing ${t} in SSE event`).toBeTruthy();
      expect(data[t].ticker).toBe(t);
      expect(typeof data[t].price).toBe('number');
      expect(typeof data[t].previous_price).toBe('number');
      expect(typeof data[t].timestamp).toBe('number');
      expect(['up', 'down', 'flat']).toContain(data[t].direction);
    }
  });

  test('static frontend is served at /', async ({ request }) => {
    const res = await request.get('/');
    expect(res.status()).toBe(200);
    expect(res.headers()['content-type']).toContain('text/html');
  });

  test('unknown /api path -> 404 NOT_FOUND in the standard error shape', async ({ request }) => {
    await expectError(await request.get('/api/does-not-exist'), 404, 'NOT_FOUND');
  });

  test('malformed body -> 422 VALIDATION_ERROR', async ({ request }) => {
    await expectError(await request.post('/api/portfolio/trade', { data: { ticker: 'AAPL', side: 'buy' } }), 422, 'VALIDATION_ERROR');
    await expectError(
      await request.post('/api/portfolio/trade', { data: { ticker: 'AAPL', quantity: 'lots', side: 'buy' } }),
      422,
      'VALIDATION_ERROR',
    );
  });
});

test.describe('@api Portfolio', () => {
  test('GET /api/portfolio shape', async ({ request }) => {
    const p = await getPortfolio(request);
    for (const k of ['cash_balance', 'positions_value', 'total_value', 'unrealized_pnl']) {
      expect(typeof p[k], k).toBe('number');
    }
    expect(Array.isArray(p.positions)).toBe(true);
    expect(p.total_value).toBeCloseTo(p.cash_balance + p.positions_value, 1);
  });

  test('buy then sell: cash, position, weighted avg cost, row deletion', async ({ request }) => {
    await closePosition(request, 'MSFT');
    await waitForPrice(request, 'MSFT');
    const start = await getPortfolio(request);

    // Buy 2
    let res = await trade(request, 'MSFT', 2, 'buy');
    expect(res.status(), await res.text()).toBe(200);
    let body = await res.json();
    const t1 = body.trade;
    expect(t1).toMatchObject({ ticker: 'MSFT', side: 'buy', quantity: 2 });
    expect(typeof t1.price).toBe('number');
    expect(typeof t1.id).toBe('string');
    expect(typeof t1.executed_at).toBe('string');
    expect(body.portfolio.cash_balance).toBeCloseTo(start.cash_balance - 2 * t1.price, 1);
    let pos = body.portfolio.positions.find((x: any) => x.ticker === 'MSFT');
    expect(pos).toBeTruthy();
    for (const k of ['ticker', 'quantity', 'avg_cost', 'current_price', 'market_value', 'unrealized_pnl', 'pnl_percent', 'weight']) {
      expect(pos, `position missing ${k}`).toHaveProperty(k);
    }
    expect(pos.quantity).toBe(2);
    expect(pos.avg_cost).toBeCloseTo(t1.price, 1);
    expect(pos.weight).toBeGreaterThan(0);
    expect(pos.weight).toBeLessThanOrEqual(1);

    // Buy 1 more -> weighted average
    await new Promise((r) => setTimeout(r, 700));
    res = await trade(request, 'MSFT', 1, 'buy');
    expect(res.status(), await res.text()).toBe(200);
    body = await res.json();
    const t2 = body.trade;
    pos = body.portfolio.positions.find((x: any) => x.ticker === 'MSFT');
    expect(pos.quantity).toBe(3);
    const expectedAvg = (2 * t1.price + 1 * t2.price) / 3;
    expect(pos.avg_cost).toBeCloseTo(expectedAvg, 1);

    // Partial sell -> avg cost unchanged, cash up
    const cashBeforeSell = body.portfolio.cash_balance;
    res = await trade(request, 'MSFT', 1, 'sell');
    expect(res.status(), await res.text()).toBe(200);
    body = await res.json();
    pos = body.portfolio.positions.find((x: any) => x.ticker === 'MSFT');
    expect(pos.quantity).toBe(2);
    expect(pos.avg_cost).toBeCloseTo(expectedAvg, 1);
    expect(body.portfolio.cash_balance).toBeCloseTo(cashBeforeSell + body.trade.price, 1);

    // Sell the rest -> row deleted
    res = await trade(request, 'MSFT', 2, 'sell');
    expect(res.status(), await res.text()).toBe(200);
    body = await res.json();
    expect(body.portfolio.positions.find((x: any) => x.ticker === 'MSFT')).toBeUndefined();
  });

  test('fractional quantity is rounded to 4 decimal places', async ({ request }) => {
    await closePosition(request, 'JPM');
    await waitForPrice(request, 'JPM');
    const res = await trade(request, 'JPM', 0.123456, 'buy');
    expect(res.status(), await res.text()).toBe(200);
    const body = await res.json();
    expect(body.trade.quantity).toBeCloseTo(0.1235, 8);
    await closePosition(request, 'JPM');
  });

  test('ticker is case-insensitive (lowercase accepted, normalized)', async ({ request }) => {
    await closePosition(request, 'V');
    await waitForPrice(request, 'V');
    const res = await trade(request, 'v', 1, 'buy');
    expect(res.status(), await res.text()).toBe(200);
    expect((await res.json()).trade.ticker).toBe('V');
    await closePosition(request, 'V');
  });

  test('trade validation errors', async ({ request }) => {
    await closePosition(request, 'TSLA');
    await waitForPrice(request, 'AAPL');
    await expectError(await trade(request, '123', 1, 'buy'), 400, 'INVALID_TICKER');
    await expectError(await trade(request, 'TOOLONG', 1, 'buy'), 400, 'INVALID_TICKER');
    await expectError(await trade(request, 'AAPL', 0, 'buy'), 400, 'INVALID_QUANTITY');
    await expectError(await trade(request, 'AAPL', -5, 'buy'), 400, 'INVALID_QUANTITY');
    await expectError(await trade(request, 'AAPL', 1, 'hold'), 400, 'INVALID_SIDE');
    await expectError(await trade(request, 'AAPL', 1_000_000, 'buy'), 400, 'INSUFFICIENT_CASH');
    await expectError(await trade(request, 'TSLA', 1, 'sell'), 400, 'INSUFFICIENT_SHARES');
    // Valid symbol that nobody tracks -> no cached price
    await expectError(await trade(request, 'QQQQ', 1, 'buy'), 400, 'NO_PRICE');
  });

  test('failed trades do not change cash', async ({ request }) => {
    const before = await getPortfolio(request);
    await trade(request, 'AAPL', 1_000_000, 'buy');
    const after = await getPortfolio(request);
    expect(after.cash_balance).toBe(before.cash_balance);
  });

  test('GET /api/portfolio/history returns snapshots, and a trade adds one', async ({ request }) => {
    let res = await request.get('/api/portfolio/history');
    expect(res.status()).toBe(200);
    let body = await res.json();
    expect(Array.isArray(body.snapshots)).toBe(true);
    expect(body.snapshots.length).toBeGreaterThan(0); // startup snapshot
    const s = body.snapshots[0];
    expect(typeof s.total_value).toBe('number');
    expect(typeof s.recorded_at).toBe('string');
    const before = body.snapshots.length;

    await closePosition(request, 'META');
    await waitForPrice(request, 'META');
    expect((await trade(request, 'META', 1, 'buy')).status()).toBe(200);
    res = await request.get('/api/portfolio/history');
    body = await res.json();
    expect(body.snapshots.length).toBeGreaterThan(before);
    // oldest first
    const times = body.snapshots.map((x: any) => Date.parse(x.recorded_at));
    expect([...times].sort((a, b) => a - b)).toEqual(times);
    await closePosition(request, 'META');
  });
});

test.describe('@api Watchlist', () => {
  test('GET /api/watchlist shape', async ({ request }) => {
    await waitForPrice(request, 'AAPL');
    const res = await request.get('/api/watchlist');
    expect(res.status()).toBe(200);
    const body = await res.json();
    expect(Array.isArray(body.tickers)).toBe(true);
    const row = body.tickers.find((r: any) => r.ticker === 'AAPL');
    for (const k of ['ticker', 'price', 'previous_price', 'session_open', 'change_percent', 'direction', 'timestamp']) {
      expect(row, `watchlist row missing ${k}`).toHaveProperty(k);
    }
    expect(typeof row.price).toBe('number');
  });

  test('add (lowercase normalized), duplicate, remove, remove-missing', async ({ request }) => {
    await ensureNotWatched(request, 'PYPL');
    let res = await request.post('/api/watchlist', { data: { ticker: 'pypl' } });
    expect(res.status(), await res.text()).toBe(201);
    expect(await res.json()).toEqual({ ticker: 'PYPL' });

    const wl = await (await request.get('/api/watchlist')).json();
    expect(wl.tickers.map((r: any) => r.ticker)).toContain('PYPL');
    await waitForPrice(request, 'PYPL'); // simulator accepts any valid symbol

    await expectError(await request.post('/api/watchlist', { data: { ticker: 'PYPL' } }), 409, 'ALREADY_WATCHED');

    res = await request.delete('/api/watchlist/PYPL');
    expect(res.status()).toBe(200);
    expect(await res.json()).toEqual({ ticker: 'PYPL', removed: true });

    await expectError(await request.delete('/api/watchlist/PYPL'), 404, 'NOT_WATCHED');
  });

  test('invalid tickers are rejected', async ({ request }) => {
    for (const bad of ['', '12', 'TOOLONG', 'AB-C']) {
      await expectError(await request.post('/api/watchlist', { data: { ticker: bad } }), 400, 'INVALID_TICKER');
    }
  });

  test('watchlist is capped at 30 tickers', async ({ request }) => {
    const current: string[] = (await (await request.get('/api/watchlist')).json()).tickers.map((r: any) => r.ticker);
    const letters = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ';
    const added: string[] = [];
    try {
      for (let i = 0; current.length + added.length < 30; i++) {
        const sym = `ZQ${letters[Math.floor(i / 26)]}${letters[i % 26]}`;
        const res = await request.post('/api/watchlist', { data: { ticker: sym } });
        expect(res.status(), await res.text()).toBe(201);
        added.push(sym);
      }
      await expectError(await request.post('/api/watchlist', { data: { ticker: 'ZQZZ' } }), 400, 'WATCHLIST_FULL');
    } finally {
      for (const t of added) await request.delete(`/api/watchlist/${t}`);
    }
  });

  test('removing a HELD ticker hides it from the watchlist but keeps its price streaming', async ({ request, baseURL }) => {
    await closePosition(request, 'NFLX');
    await waitForPrice(request, 'NFLX');
    expect((await trade(request, 'NFLX', 1, 'buy')).status()).toBe(200);
    try {
      expect((await request.delete('/api/watchlist/NFLX')).status()).toBe(200);
      const wl = await (await request.get('/api/watchlist')).json();
      expect(wl.tickers.map((r: any) => r.ticker)).not.toContain('NFLX');

      await new Promise((r) => setTimeout(r, 1500));
      const { data } = await readFirstSseEvent(baseURL!);
      expect(data.NFLX, 'NFLX should still stream while held').toBeTruthy();

      // Still sellable (price still cached)
      await closePosition(request, 'NFLX');
    } finally {
      await request.post('/api/watchlist', { data: { ticker: 'NFLX' } });
      await closePosition(request, 'NFLX');
    }
  });
});

test.describe('@api Chat (LLM_MOCK=true)', () => {
  test('plain message -> fixed mock reply, no actions', async ({ request }) => {
    const res = await request.post('/api/chat', { data: { message: 'hello there' } });
    expect(res.status(), await res.text()).toBe(200);
    const { message } = await res.json();
    expect(message.role).toBe('assistant');
    expect(message.content).toBe('Mock: I received your message.');
    expect(typeof message.id).toBe('string');
    expect(typeof message.created_at).toBe('string');
    expect(message.actions?.trades ?? []).toEqual([]);
    expect(message.actions?.watchlist_changes ?? []).toEqual([]);
  });

  test('blank message -> 400 EMPTY_MESSAGE', async ({ request }) => {
    await expectError(await request.post('/api/chat', { data: { message: '   ' } }), 400, 'EMPTY_MESSAGE');
  });

  test('"buy" -> executes buy of 1 AAPL', async ({ request }) => {
    await waitForPrice(request, 'AAPL');
    const before = await getPortfolio(request);
    const res = await request.post('/api/chat', { data: { message: 'Please BUY something' } });
    expect(res.status(), await res.text()).toBe(200);
    const { message } = await res.json();
    expect(message.content).toBe('Mock: buying 1 share of AAPL.');
    expect(message.actions.trades).toHaveLength(1);
    expect(message.actions.trades[0]).toMatchObject({ ticker: 'AAPL', side: 'buy', quantity: 1, status: 'executed' });
    expect(typeof message.actions.trades[0].price).toBe('number');
    const after = await getPortfolio(request);
    const qBefore = before.positions.find((x: any) => x.ticker === 'AAPL')?.quantity ?? 0;
    const qAfter = after.positions.find((x: any) => x.ticker === 'AAPL')?.quantity ?? 0;
    expect(qAfter).toBeCloseTo(qBefore + 1, 6);
  });

  test('"sell" -> executes sell of 1 AAPL; fails cleanly when none held', async ({ request }) => {
    // We hold >= 1 AAPL from the previous test.
    let res = await request.post('/api/chat', { data: { message: 'sell it' } });
    expect(res.status()).toBe(200);
    let { message } = await res.json();
    expect(message.content).toBe('Mock: selling 1 share of AAPL.');
    expect(message.actions.trades[0]).toMatchObject({ ticker: 'AAPL', side: 'sell', quantity: 1, status: 'executed' });

    await closePosition(request, 'AAPL');
    res = await request.post('/api/chat', { data: { message: 'sell it' } });
    expect(res.status()).toBe(200);
    ({ message } = await res.json());
    expect(message.actions.trades[0].status).toBe('failed');
    expect(typeof message.actions.trades[0].error).toBe('string');
  });

  test('"watch" -> adds PYPL to the watchlist', async ({ request }) => {
    await ensureNotWatched(request, 'PYPL');
    const res = await request.post('/api/chat', { data: { message: 'watch something' } });
    expect(res.status()).toBe(200);
    const { message } = await res.json();
    expect(message.content).toBe('Mock: adding PYPL to your watchlist.');
    expect(message.actions.watchlist_changes[0]).toMatchObject({ ticker: 'PYPL', action: 'add', status: 'executed' });
    const wl = await (await request.get('/api/watchlist')).json();
    expect(wl.tickers.map((r: any) => r.ticker)).toContain('PYPL');
    await ensureNotWatched(request, 'PYPL');
  });

  test('GET /api/chat returns history oldest-first, with user and assistant messages', async ({ request }) => {
    const res = await request.get('/api/chat');
    expect(res.status()).toBe(200);
    const { messages } = await res.json();
    expect(Array.isArray(messages)).toBe(true);
    expect(messages.length).toBeGreaterThanOrEqual(2);
    expect(messages.length).toBeLessThanOrEqual(50);
    const roles = new Set(messages.map((m: any) => m.role));
    expect(roles.has('user')).toBe(true);
    expect(roles.has('assistant')).toBe(true);
    const times = messages.map((m: any) => Date.parse(m.created_at));
    expect([...times].sort((a, b) => a - b)).toEqual(times);
  });
});
