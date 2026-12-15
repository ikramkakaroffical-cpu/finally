# FinAlly — HTTP API Contract

Owner: `backend`. Formalizes TEAM_BRIEF §5. All paths are same-origin (`/api/...`), JSON in and out.

## Conventions

- Tickers: `^[A-Z]{1,5}$` after trimming and uppercasing. Input is case-insensitive (`"aapl"` is accepted and returned as `"AAPL"`).
- Quantities: number > 0, rounded to 4 decimal places by the server.
- Money: plain floats (USD). Prices from the cache are rounded to 2 dp.
- Timestamps: DB timestamps are ISO 8601 UTC strings (`"2026-12-15T10:30:00.123456+00:00"`). Price timestamps (SSE, watchlist) are Unix seconds (float).
- Errors: every 4xx/5xx error body has this shape:

```json
{"error": "Insufficient cash: need $1905.00, have $500.00", "code": "INSUFFICIENT_CASH"}
```

| Code | HTTP | When |
|---|---|---|
| `VALIDATION_ERROR` | 422 | Body missing/wrong type (e.g. no `ticker` field, `quantity` not a number) |
| `INVALID_TICKER` | 400 | Ticker does not match `^[A-Z]{1,5}$` |
| `INVALID_QUANTITY` | 400 | Quantity <= 0 (or rounds to 0) |
| `INVALID_SIDE` | 400 | Side is not `buy` / `sell` |
| `INSUFFICIENT_CASH` | 400 | Buy costs more than cash balance |
| `INSUFFICIENT_SHARES` | 400 | Sell more than held (or nothing held) |
| `NO_PRICE` | 400 | No cached price for ticker yet |
| `ALREADY_WATCHED` | 409 | POST watchlist for a ticker already on it |
| `WATCHLIST_FULL` | 400 | Watchlist already has 30 tickers |
| `NOT_WATCHED` | 404 | DELETE watchlist for a ticker not on it |
| `EMPTY_MESSAGE` | 400 | Chat message blank |
| `NOT_FOUND` | 404 | Unknown `/api/...` path |
| `INTERNAL_ERROR` | 500 | Unexpected server error |

---

## GET /api/health

200
```json
{"status": "ok"}
```

---

## GET /api/stream/prices  (SSE)

`Content-Type: text/event-stream`. Use the browser `EventSource`. Implemented in `backend/app/market/stream.py`.

- First frame: `retry: 1000` (browser reconnects after 1 s if dropped).
- Then roughly every 500 ms, when any price changed, ONE unnamed `message` event whose `data` is a JSON object keyed by ticker, containing ALL tracked tickers (watchlist + held positions):

```
retry: 1000

data: {"AAPL": {"ticker": "AAPL", "price": 190.52, "previous_price": 190.41, "timestamp": 1765794600.123, "change": 0.11, "change_percent": 0.0578, "direction": "up"}, "GOOGL": {"ticker": "GOOGL", "price": 175.1, "previous_price": 175.2, "timestamp": 1765794600.123, "change": -0.1, "change_percent": -0.0571, "direction": "down"}}

```

Fields per ticker:
| Field | Type | Meaning |
|---|---|---|
| `ticker` | string | symbol |
| `price` | float | latest price (2 dp) |
| `previous_price` | float | price at the previous update (tick-to-tick, NOT session open) |
| `timestamp` | float | Unix seconds |
| `change` | float | `price - previous_price` |
| `change_percent` | float | tick-to-tick % change |
| `direction` | `"up"` \| `"down"` \| `"flat"` | for the flash animation |

Note: SSE `change_percent` is tick-to-tick. The "Chg (session)" column must be computed from the watchlist `session_open` value (see below): `(price - session_open) / session_open * 100`.

Client code:
```ts
const es = new EventSource("/api/stream/prices");
es.onmessage = (e) => { const prices = JSON.parse(e.data); /* Record<string, PriceUpdate> */ };
```

A ticker that leaves the feed (removed from watchlist and not held) simply stops appearing in the payload.

---

## GET /api/portfolio

200
```json
{
  "cash_balance": 8095.0,
  "positions_value": 1910.0,
  "total_value": 10005.0,
  "unrealized_pnl": 5.0,
  "positions": [
    {
      "ticker": "AAPL",
      "quantity": 10.0,
      "avg_cost": 190.5,
      "current_price": 191.0,
      "market_value": 1910.0,
      "unrealized_pnl": 5.0,
      "pnl_percent": 0.2625,
      "weight": 1.0
    }
  ]
}
```
- `current_price` falls back to `avg_cost` if there is no cached price.
- `market_value = quantity * current_price`; `unrealized_pnl = (current_price - avg_cost) * quantity`; `pnl_percent` is a percent (0.2625 means 0.2625%).
- `weight` = `market_value / positions_value` (0–1; 0 if positions_value is 0).
- `total_value = cash_balance + positions_value`. Top-level `unrealized_pnl` is the sum over positions.
- Positions are ordered by ticker. Money values rounded to 2 dp, `pnl_percent` to 4 dp, `weight` to 6 dp.

---

## POST /api/portfolio/trade

Request
```json
{"ticker": "AAPL", "quantity": 10, "side": "buy"}
```
200
```json
{
  "trade": {"id": "6f1c...", "ticker": "AAPL", "side": "buy", "quantity": 10.0, "price": 190.5, "executed_at": "2026-12-15T10:30:00.123456+00:00"},
  "portfolio": { "...": "same shape as GET /api/portfolio" }
}
```
Errors (400): `INVALID_TICKER`, `INVALID_QUANTITY`, `INVALID_SIDE`, `INSUFFICIENT_CASH`, `INSUFFICIENT_SHARES`, `NO_PRICE`.
```json
{"error": "No price available yet for ZZZZ", "code": "NO_PRICE"}
```
Rules: fills at the current cached price. Buy: weighted-average `avg_cost`. Sell: `avg_cost` unchanged; position row is deleted when quantity reaches 0. A snapshot is recorded right after each trade. Buying a ticker adds it to the price feed if it wasn't there (it must already have a price, so in practice it is on the watchlist).

---

## GET /api/portfolio/history

200 (oldest first)
```json
{"snapshots": [
  {"total_value": 10000.0, "recorded_at": "2026-12-15T10:00:00+00:00"},
  {"total_value": 10012.5, "recorded_at": "2026-12-15T10:00:30+00:00"}
]}
```
A snapshot is recorded at startup, every 30 s, and after each trade, so this is never empty after startup.

Testing hook (not in `.env.example`, users never need it): env `SNAPSHOT_INTERVAL` (seconds, float, default `30`) changes the periodic snapshot interval, e.g. `SNAPSHOT_INTERVAL=1` for a test that needs the P&L chart to gain points quickly.

---

## GET /api/watchlist

200 (ordered by when added)
```json
{"tickers": [
  {"ticker": "AAPL", "price": 190.52, "previous_price": 190.41, "session_open": 190.0, "change_percent": 0.2737, "direction": "up", "timestamp": 1765794600.123},
  {"ticker": "PYPL", "price": null, "previous_price": null, "session_open": null, "change_percent": null, "direction": null, "timestamp": null}
]}
```
- `session_open`: first price the backend saw for this ticker this server session.
- `change_percent`: `(price - session_open) / session_open * 100`, 4 dp — label "Chg (session)".
- `previous_price` / `direction`: tick-to-tick (same as SSE).
- All price fields are `null` if the ticker has no price yet.

## POST /api/watchlist

Request
```json
{"ticker": "pypl"}
```
201
```json
{"ticker": "PYPL"}
```
Errors: 400 `INVALID_TICKER`, 409 `ALREADY_WATCHED`, 400 `WATCHLIST_FULL` (max 30). With the simulator the ticker has a price immediately; with Massive it appears after the next poll.

## DELETE /api/watchlist/{ticker}

200
```json
{"ticker": "PYPL", "removed": true}
```
Errors: 404 `NOT_WATCHED` (also returned for a malformed ticker). If a position is still held in that ticker, its price keeps streaming (it just leaves the watchlist).

---

## GET /api/chat

200 — last 50 messages, oldest first, so the chat panel survives reloads.
```json
{"messages": [
  {"id": "a1...", "role": "user", "content": "buy 1 apple", "actions": null, "created_at": "2026-12-15T10:31:00+00:00"},
  {"id": "b2...", "role": "assistant", "content": "Mock: buying 1 share of AAPL.", "actions": {"trades": [{"ticker": "AAPL", "side": "buy", "quantity": 1.0, "status": "executed", "price": 190.5}], "watchlist_changes": []}, "created_at": "2026-12-15T10:31:01+00:00"}
]}
```

## POST /api/chat

Request
```json
{"message": "Buy 5 shares of NVDA and watch PYPL"}
```
200
```json
{"message": {
  "id": "b2...",
  "role": "assistant",
  "content": "Done. Bought 5 NVDA and added PYPL to your watchlist.",
  "actions": {
    "trades": [
      {"ticker": "NVDA", "side": "buy", "quantity": 5.0, "status": "executed", "price": 880.1},
      {"ticker": "TSLA", "side": "buy", "quantity": 1000.0, "status": "failed", "error": "Insufficient cash: need $250000.00, have $5599.50"}
    ],
    "watchlist_changes": [
      {"ticker": "PYPL", "action": "add", "status": "executed"}
    ]
  },
  "created_at": "2026-12-15T10:31:01+00:00"
}}
```
- `actions.trades[].price` only present when executed; `error` only when failed. `watchlist_changes[].action` is `"add"` or `"remove"`.
- Both arrays may be empty. The frontend should re-fetch `/api/portfolio` and `/api/watchlist` when any action has `status: "executed"`.
- 400 `EMPTY_MESSAGE` if `message` is blank.
- If `ANTHROPIC_API_KEY` is missing (and not mock mode): 200 with content `"AI assistant not configured. Set ANTHROPIC_API_KEY in .env."` and empty actions.
- Mock mode (`LLM_MOCK=true`): see TEAM_BRIEF §2.9 for the exact deterministic responses.
- Response time with the real model: a few seconds. Show a loading indicator.

---

## Static frontend

Everything not under `/api` is served from the Next.js static export (`STATIC_DIR`, `index.html` for `/`).
