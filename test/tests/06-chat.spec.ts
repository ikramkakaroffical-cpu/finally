import { expect, test } from '@playwright/test';
import { TID, closePosition, openApp, positionQty, waitForPrice } from './helpers';

// Relies on LLM_MOCK=true (TEAM_BRIEF decision 9).
test.describe('AI chat (mocked)', () => {
  test.beforeEach(async ({ request }) => {
    await closePosition(request, 'AAPL');
    await waitForPrice(request, 'AAPL');
  });

  test.afterAll(async ({ request }) => {
    await closePosition(request, 'AAPL');
  });

  test('send "buy": reply appears with an inline executed trade, and the position shows up', async ({ page, request }) => {
    await openApp(page);
    const assistant = page.locator(`[data-testid="${TID.chatMessage}"][data-role="assistant"]`);
    const before = await assistant.count();

    await page.getByTestId(TID.chatInput).fill('Please buy some Apple');
    await page.getByTestId(TID.chatSend).click();

    // User message echoed
    await expect(
      page.locator(`[data-testid="${TID.chatMessage}"][data-role="user"]`).filter({ hasText: 'Please buy some Apple' }),
    ).toBeVisible();

    await expect(assistant).toHaveCount(before + 1, { timeout: 15_000 });
    const reply = assistant.last();
    await expect(reply).toContainText('Mock: buying 1 share of AAPL.');

    const action = page.getByTestId(TID.chatAction).last();
    await expect(action).toBeVisible();
    await expect(action).toContainText('AAPL');
    await expect(action).toContainText(/buy/i);
    await expect(action).toHaveAttribute('data-status', 'executed');

    await expect(page.getByTestId(TID.chatLoading)).toHaveCount(0);
    expect(await positionQty(request, 'AAPL')).toBe(1);
    // Frontend re-fetches portfolio after chat actions (decision 19)
    await expect(page.getByTestId(TID.positionRow('AAPL'))).toBeVisible();
  });

  test('a failed AI trade is shown inline as failed', async ({ page }) => {
    await openApp(page);
    await page.getByTestId(TID.chatInput).fill('sell my apple');
    await page.getByTestId(TID.chatSend).click();
    const reply = page.locator(`[data-testid="${TID.chatMessage}"][data-role="assistant"]`).last();
    await expect(reply).toContainText('Mock: selling 1 share of AAPL.', { timeout: 15_000 });
    await expect(page.getByTestId(TID.chatAction).last()).toHaveAttribute('data-status', 'failed');
  });

  test('chat history survives a reload', async ({ page }) => {
    await openApp(page);
    await page.getByTestId(TID.chatInput).fill('hello history');
    await page.getByTestId(TID.chatSend).click();
    await expect(page.getByText('Mock: I received your message.').last()).toBeVisible({ timeout: 15_000 });
    await page.reload();
    await expect(page.getByText('hello history').last()).toBeVisible();
  });
});
