import { expect, test } from '@playwright/test';
import { TID, connectionState, openApp } from './helpers';

const STREAM = '**/api/stream/prices';

test.describe('SSE resilience', () => {
  test('status dot leaves "connected" when the stream drops and recovers when it returns', async ({ page }) => {
    // Record every EventSource the app opens so the test can kill the live one.
    // (context.setOffline() does not cut an already-open localhost stream in Chromium.)
    await page.addInitScript(() => {
      const Native = window.EventSource;
      const opened: EventSource[] = [];
      (window as any).__eventSources = opened;
      class Tracked extends Native {
        constructor(url: string | URL, init?: EventSourceInit) {
          super(url, init);
          opened.push(this);
        }
      }
      (window as any).EventSource = Tracked;
    });

    await openApp(page);

    // 1. Make every new stream connection fail, then drop the open one as a network error would.
    await page.route(STREAM, (route) => route.abort('connectionreset'));
    await page.evaluate(() => {
      for (const es of (window as any).__eventSources as EventSource[]) {
        es.close();
        es.dispatchEvent(new Event('error'));
      }
    });
    await expect.poll(() => connectionState(page), { timeout: 10_000 }).not.toBe('connected');
    expect(['reconnecting', 'disconnected']).toContain(await connectionState(page));

    // While blocked it must not claim to be connected.
    await page.waitForTimeout(2_000);
    expect(await connectionState(page)).not.toBe('connected');

    // 2. Restore the stream; the app's own retry logic must reconnect.
    await page.unroute(STREAM);
    await expect.poll(() => connectionState(page), { timeout: 20_000 }).toBe('connected');

    // 3. Prices flow again after reconnecting.
    const cells = ['AAPL', 'MSFT', 'NVDA', 'TSLA'].map((t) => page.getByTestId(TID.watchPrice(t)));
    const before = await Promise.all(cells.map((c) => c.innerText()));
    await expect
      .poll(async () => {
        const now = await Promise.all(cells.map((c) => c.innerText()));
        return now.some((v, i) => v !== before[i]);
      }, { timeout: 10_000 })
      .toBe(true);
  });
});
