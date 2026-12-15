import { expect, test } from '@playwright/test';
import { TID, ensureNotWatched, openApp } from './helpers';

test.describe('Watchlist (UI)', () => {
  test('add a ticker, see it price, then remove it', async ({ page, request }) => {
    await ensureNotWatched(request, 'PYPL');
    await openApp(page);

    await page.getByTestId(TID.watchAddInput).fill('pypl');
    await page.getByTestId(TID.watchAddButton).click();

    const row = page.getByTestId(TID.watchRow('PYPL'));
    await expect(row).toBeVisible();
    await expect(page.getByTestId(TID.watchPrice('PYPL'))).toHaveText(/\d/, { timeout: 15_000 });

    // Persisted on the backend too
    const wl = await (await request.get('/api/watchlist')).json();
    expect(wl.tickers.map((r: any) => r.ticker)).toContain('PYPL');

    await row.hover();
    await page.getByTestId(TID.watchRemove('PYPL')).click();
    await expect(row).toHaveCount(0);
    const wl2 = await (await request.get('/api/watchlist')).json();
    expect(wl2.tickers.map((r: any) => r.ticker)).not.toContain('PYPL');
  });

  test('clicking a ticker shows the main chart', async ({ page }) => {
    await openApp(page);
    await page.getByTestId(TID.watchRow('NVDA')).click();
    const chart = page.getByTestId(TID.mainChart);
    await expect(chart).toBeVisible();
    await expect(page.getByTestId(TID.mainChartTicker)).toContainText('NVDA');
  });
});
