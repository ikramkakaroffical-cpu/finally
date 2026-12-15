import { expect, test } from '@playwright/test';
import { DEFAULT_TICKERS, TID, getPortfolio, moneyOf, openApp } from './helpers';

// Requires a FRESH database (the docker-compose test setup gives one every run).
test.describe('Fresh start', () => {
  test('backend starts seeded: $10,000 cash, no positions, 10 default tickers', async ({ request }) => {
    const p = await getPortfolio(request);
    expect(p.cash_balance).toBe(10000);
    expect(p.positions).toEqual([]);

    const wl = await (await request.get('/api/watchlist')).json();
    expect(wl.tickers.map((r: any) => r.ticker).sort()).toEqual([...DEFAULT_TICKERS].sort());
  });

  test('UI shows the 10 default tickers and $10,000 cash', async ({ page }) => {
    await openApp(page);
    for (const t of DEFAULT_TICKERS) {
      await expect(page.getByTestId(TID.watchRow(t))).toBeVisible();
    }
    await expect.poll(() => moneyOf(page.getByTestId(TID.headerCash))).toBe(10000);
    await expect.poll(() => moneyOf(page.getByTestId(TID.headerTotal))).toBeCloseTo(10000, 2);
  });

  test('prices are streaming (watchlist prices change)', async ({ page }) => {
    await openApp(page);
    const cells = DEFAULT_TICKERS.map((t) => page.getByTestId(TID.watchPrice(t)));
    // Wait until every ticker shows a price.
    for (const c of cells) await expect(c).toHaveText(/\d/);
    const before = await Promise.all(cells.map((c) => c.innerText()));
    // With 10 tickers ticking every ~500ms, at least one must change within a few seconds.
    await expect
      .poll(async () => {
        const now = await Promise.all(cells.map((c) => c.innerText()));
        return now.some((v, i) => v !== before[i]);
      }, { timeout: 10_000 })
      .toBe(true);
  });

  test('price changes flash green/red', async ({ page }) => {
    await openApp(page);
    // Within a few seconds some ticker must be mid-flash (data-flash up/down, set for ~500ms after a change).
    await expect
      .poll(
        () =>
          page.evaluate(() =>
            Array.from(document.querySelectorAll('[data-testid^="price-"]')).some((el) =>
              ['up', 'down'].includes(el.getAttribute('data-flash') || ''),
            ),
          ),
        { timeout: 10_000, intervals: [100] },
      )
      .toBe(true);
  });

  test('sparklines fill in from the stream', async ({ page }) => {
    await openApp(page);
    await expect(page.getByTestId(TID.sparkline('AAPL')).locator('polyline')).toHaveCount(1, { timeout: 10_000 });
  });

  test('connection indicator is green/connected', async ({ page }) => {
    await openApp(page); // openApp already waits for "connected"
    await expect(page.getByTestId(TID.connection)).toBeVisible();
  });
});
