import { defineConfig, devices } from '@playwright/test';

const baseURL = process.env.BASE_URL || 'http://localhost:8000';

// All tests share ONE running app and ONE database, so they run one at a time
// in file-name order. Files are numbered so the "fresh start" checks
// (exactly $10,000 cash, no positions) run before anything trades.
export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  timeout: 30_000,
  expect: { timeout: 10_000 },
  // Docker runs write to separate folders so they never clash with a local run.
  outputDir: process.env.PW_OUTPUT_DIR || 'test-results',
  reporter: [['list'], ['html', { open: 'never', outputFolder: process.env.PW_REPORT_DIR || 'playwright-report' }]],
  use: {
    ...devices['Desktop Chrome'],
    baseURL,
    viewport: { width: 1600, height: 1000 },
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
});
