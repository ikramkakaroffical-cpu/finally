import { expect, test } from '@playwright/test';
import { TID, closePosition, getPortfolio, openApp, waitForPrice } from './helpers';

// Two positions of clearly different size so the treemap sizing can be checked.
const BUYS: Array<[string, number]> = [
  ['AMZN', 6],
  ['TSLA', 1],
];

test.describe('Portfolio visualizations', () => {
  test.beforeAll(async ({ request }) => {
    for (const [t, q] of BUYS) {
      await closePosition(request, t);
      await waitForPrice(request, t);
      const res = await request.post('/api/portfolio/trade', { data: { ticker: t, quantity: q, side: 'buy' } });
      expect(res.status(), await res.text()).toBe(200);
    }
  });

  test.afterAll(async ({ request }) => {
    for (const [t] of BUYS) await closePosition(request, t);
  });

  test('heatmap: one tile per position, coloured by P&L, sized by weight', async ({ page, request }) => {
    await openApp(page);
    await expect(page.getByTestId(TID.heatmap)).toBeVisible();

    for (const [t] of BUYS) {
      const tile = page.getByTestId(TID.heatmapTile(t));
      await expect(tile).toBeVisible();
      await expect(tile).toContainText(t);
      await expect(tile).toHaveAttribute('data-pnl', /^(profit|loss|flat)$/);
    }

    // Colour must agree with data-pnl: profit = green-ish, loss = red-ish.
    // Polled because prices (and so P&L) keep moving while we read.
    await expect
      .poll(async () => {
        const problems: string[] = [];
        for (const [t] of BUYS) {
          const r = await page.getByTestId(TID.heatmapTile(t)).evaluate((el) => ({
            pnl: el.getAttribute('data-pnl'),
            bg: getComputedStyle(el).backgroundColor,
          }));
          const [red, green] = (r.bg.match(/[\d.]+/g) || []).map(Number);
          if (r.pnl === 'profit' && !(green > red)) problems.push(`${t} profit but ${r.bg}`);
          if (r.pnl === 'loss' && !(red > green)) problems.push(`${t} loss but ${r.bg}`);
        }
        return problems;
      })
      .toEqual([]);

    // Bigger market value -> bigger tile.
    const p = await getPortfolio(request);
    const mv = (t: string) => p.positions.find((x: any) => x.ticker === t).market_value;
    const area = async (t: string) => {
      const b = await page.getByTestId(TID.heatmapTile(t)).boundingBox();
      return b!.width * b!.height;
    };
    const [big, small] = mv('AMZN') > mv('TSLA') ? ['AMZN', 'TSLA'] : ['TSLA', 'AMZN'];
    expect(await area(big)).toBeGreaterThan(await area(small));
  });

  test('positions table lists the positions with quantities', async ({ page }) => {
    await openApp(page);
    await expect(page.getByTestId(TID.positionsTable)).toBeVisible();
    for (const [t, q] of BUYS) {
      await expect(page.getByTestId(TID.positionRow(t))).toBeVisible();
      await expect(page.getByTestId(TID.positionQty(t))).toHaveText(new RegExp(`^\\s*${q}(\\.0+)?\\s*$`));
    }
  });

  test('P&L chart renders with multiple data points', async ({ page, request }) => {
    const hist = await (await request.get('/api/portfolio/history')).json();
    expect(hist.snapshots.length).toBeGreaterThan(1);

    await openApp(page);
    const chart = page.getByTestId(TID.pnlChart);
    await expect(chart).toBeVisible();
    await expect.poll(async () => Number(await chart.getAttribute('data-points'))).toBeGreaterThan(1);
    // Lightweight Charts draws on <canvas>; it must have a real size.
    await expect
      .poll(() =>
        chart.evaluate((root) =>
          Array.from(root.querySelectorAll('canvas')).some((c) => {
            const r = c.getBoundingClientRect();
            return r.width > 50 && r.height > 30;
          }),
        ),
      )
      .toBe(true);
  });
});
