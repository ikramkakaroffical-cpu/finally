# FinAlly — End-to-end tests

Playwright tests that drive the real app in a browser, plus API tests that call every `/api/*` endpoint directly.

The tests share one app and one database, so they run one at a time, in file order:

| File | What it checks |
|---|---|
| `tests/01-fresh-start.spec.ts` | 10 default tickers, $10,000 cash, prices moving, green/red price flash, sparklines draw, status dot green |
| `tests/02-api.spec.ts` | Every endpoint's status codes, JSON shapes and error codes (`planning/TEAM_BRIEF.md` §5) |
| `tests/03-watchlist.spec.ts` | Add and remove a ticker in the UI; clicking a ticker opens the main chart |
| `tests/04-trading.spec.ts` | Buy (cash down, position appears), sell (cash up, position shrinks/disappears), error on bad sell |
| `tests/05-portfolio-viz.spec.ts` | Heatmap tile per position, colour matches profit/loss, bigger position = bigger tile; positions table; P&L chart has several points |
| `tests/06-chat.spec.ts` | Mock AI chat: "buy" reply + inline trade, failed trade shown, history survives reload |
| `tests/07-sse-reconnect.spec.ts` | Cut the price stream, status dot changes, restore it, dot goes green and prices flow again |

**Important:** `01-fresh-start` expects a brand-new database (exactly $10,000 cash). Always run against a fresh DB.

All `data-testid` names the UI tests use are in one place: `tests/helpers.ts` (`TID`).

## Way 1 — Docker (recommended)

Needs Docker Desktop running. From the `test/` folder:

```bash
docker compose -f docker-compose.test.yml up --build --abort-on-container-exit --exit-code-from playwright
docker compose -f docker-compose.test.yml down -v
```

The first command builds the app image, starts it with `LLM_MOCK=true` and an in-memory database folder, waits for `/api/health`, then runs all tests. The exit code is 0 when everything passes. The second command cleans up.

Docker results go to `test-results-docker/` and `playwright-report-docker/` (separate from a local run's folders, so the two never clash). Open the report with `npx playwright show-report playwright-report-docker`.

## Way 2 — Local (no Docker)

1. Build the frontend (from the repo root):
   ```bash
   cd frontend && npm install && npm run build
   ```
2. Start the backend with a throwaway database (PowerShell, from the repo root):
   ```powershell
   # MASSIVE_API_KEY is a single SPACE on purpose: PowerShell deletes a variable set to "",
   # and the app would then read the real key from .env and use live market data.
   $env:LLM_MOCK="true"; $env:MASSIVE_API_KEY=" "
   $env:STATIC_DIR="$PWD\frontend\out"
   $env:DB_PATH="$env:TEMP\finally-test-$(Get-Random).db"
   cd backend; uv run uvicorn app.main:app --port 8000
   ```
3. In a second terminal, run the tests:
   ```bash
   cd test
   npm install
   npx playwright install chromium
   npx playwright test
   ```

Useful extras:

- `npm run test:api` — only the API tests.
- `BASE_URL=http://localhost:9000 npx playwright test` — point at another address.
- `npx playwright show-report` — open the HTML report after a run (traces are kept for failures).
- Do not run two suites at once against the same app: they share one database, and tests check cash and positions.
