import { expect, test } from '@playwright/test';
import { TID, closePosition, getPortfolio, moneyOf, openApp, positionQty, waitForPrice } from './helpers';

test.describe('Trading (UI)', () => {
  test.beforeEach(async ({ request }) => {
    await closePosition(request, 'GOOGL');
    await waitForPrice(request, 'GOOGL');
  });

  test.afterAll(async ({ request }) => {
    await closePosition(request, 'GOOGL');
  });

  test('buy: cash goes down and the position appears', async ({ page, request }) => {
    await openApp(page);
    const cashCell = page.getByTestId(TID.headerCash);
    await expect(cashCell).toHaveText(/\d/);
    const cashBefore = await moneyOf(cashCell);

    await page.getByTestId(TID.tradeTicker).fill('GOOGL');
    await page.getByTestId(TID.tradeQty).fill('3');
    await page.getByTestId(TID.tradeBuy).click();

    await expect(page.getByTestId(TID.positionRow('GOOGL'))).toBeVisible();
    await expect(page.getByTestId(TID.positionRow('GOOGL'))).toContainText('3');
    await expect.poll(() => moneyOf(cashCell)).toBeLessThan(cashBefore);

    expect(await positionQty(request, 'GOOGL')).toBe(3);
    const p = await getPortfolio(request);
    await expect.poll(() => moneyOf(cashCell)).toBeCloseTo(p.cash_balance, 0);
  });

  test('sell part: cash goes up and quantity drops; sell rest: position disappears', async ({ page, request }) => {
    const res = await request.post('/api/portfolio/trade', { data: { ticker: 'GOOGL', quantity: 3, side: 'buy' } });
    expect(res.status()).toBe(200);

    await openApp(page);
    const row = page.getByTestId(TID.positionRow('GOOGL'));
    await expect(row).toBeVisible();
    const cashCell = page.getByTestId(TID.headerCash);
    const cashBefore = await moneyOf(cashCell);

    await page.getByTestId(TID.tradeTicker).fill('GOOGL');
    await page.getByTestId(TID.tradeQty).fill('1');
    await page.getByTestId(TID.tradeSell).click();
    await expect.poll(() => moneyOf(cashCell)).toBeGreaterThan(cashBefore);
    await expect.poll(() => positionQty(request, 'GOOGL')).toBe(2);
    await expect(row).toContainText('2');

    await page.getByTestId(TID.tradeQty).fill('2');
    await page.getByTestId(TID.tradeSell).click();
    await expect(row).toHaveCount(0);
    expect(await positionQty(request, 'GOOGL')).toBe(0);
  });

  test('selling shares you do not own shows an error and changes nothing', async ({ page, request }) => {
    await openApp(page);
    const before = await getPortfolio(request);
    await page.getByTestId(TID.tradeTicker).fill('GOOGL');
    await page.getByTestId(TID.tradeQty).fill('5');
    await page.getByTestId(TID.tradeSell).click();
    await expect(page.getByTestId(TID.tradeError)).toBeVisible();
    const after = await getPortfolio(request);
    expect(after.cash_balance).toBe(before.cash_balance);
  });
});
