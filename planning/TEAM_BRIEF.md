# FinAlly — Team Brief (shared contract for all agents)

Read `planning/PLAN.md` first. This file settles the open questions in PLAN.md §13 and is binding.
The market data subsystem (`backend/app/market/`) is DONE. Do not modify it. Read `planning/MARKET_DATA_SUMMARY.md`
and the code in `backend/app/market/` to learn its API (PriceCache, create_market_data_source, create_stream_router).

## 1. Team, names, and file ownership

Only edit files you own. If you need a change in someone else's files, message them (SendMessage, by name).

| Name | Role | Owns |
|---|---|---|
| `db` | Database engineer | `backend/app/db/`, `backend/tests/db/` |
| `backend` | Backend engineer | `backend/app/main.py`, `backend/app/api/`, `backend/app/portfolio/`, `backend/tests/api/`, `backend/tests/portfolio/`, `backend/pyproject.toml`, `backend/uv.lock`, `planning/API_CONTRACT.md` |
| `llm` | LLM engineer | `backend/app/llm/`, `backend/tests/llm/` |
| `frontend` | Frontend engineer | `frontend/` |
| `devops` | DevOps engineer | `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `.env.example`, `scripts/`, `db/.gitkeep`, root `.gitignore` |
| `tester` | Integration tester | `test/` |

- Python dependencies: only `backend` edits `pyproject.toml` (`uv add ...`). Others ask `backend`.
- Every engineer writes unit tests for their own code and makes them pass.
  Backend tests: `cd backend && uv run pytest tests/<your dir>`. Frontend: Vitest + React Testing Library.
- Do not commit to git. Do not edit `planning/PLAN.md`.
- Platform is Windows; Git Bash and PowerShell are both available.
- When finished, report: files created, how to run your tests, test results, anything left undone.

## 2. Decisions (resolving PLAN.md §13)

1. Error shape: HTTP 4xx with `{"error": "<human message>", "code": "<CODE>"}`.
2. LLM trades/watchlist changes run after the single LLM call; each action is returned with `status` (`"executed"`/`"failed"`) and `error`. No second LLM call.
3. Market data tracks the union of watchlist + held positions. Removing a held ticker from the watchlist hides it from the watchlist only; its price keeps streaming.
4. Ticker rule: 1–5 letters, uppercased (`^[A-Z]{1,5}$`). The simulator accepts any valid symbol (unknown seed → its default seed price). Watchlist max 30 tickers.
5. Trading a ticker with no cached price → 400 `NO_PRICE` ("No price available yet for X").
6. "Change %" = change since the session's first seen price for that ticker (backend records it). Label in UI: "Chg (session)".
7. Position math: buy → weighted-average `avg_cost`; sell → `avg_cost` unchanged; row deleted when quantity reaches 0 (treat |qty| < 1e-9 as 0). Quantity must be > 0, rounded to 4 decimal places.
8. Chat history sent to the LLM: last 20 messages.
9. Mock LLM (`LLM_MOCK=true`), deterministic, checked in this order (case-insensitive on the user message):
   - contains "buy" → message `"Mock: buying 1 share of AAPL."`, trades `[{"ticker":"AAPL","side":"buy","quantity":1}]`
   - contains "sell" → message `"Mock: selling 1 share of AAPL."`, trades `[{"ticker":"AAPL","side":"sell","quantity":1}]`
   - contains "watch" → message `"Mock: adding PYPL to your watchlist."`, watchlist_changes `[{"ticker":"PYPL","action":"add"}]`
   - otherwise → message `"Mock: I received your message."`, no actions.
10. Missing `ANTHROPIC_API_KEY` (and not mock): app starts normally; `POST /api/chat` returns 200 with assistant content `"AI assistant not configured. Set ANTHROPIC_API_KEY in .env."` and no actions.
11. Each trade (check + cash update + position update + trade insert) runs in ONE SQLite transaction (`BEGIN IMMEDIATE`).
12. `users_profile` has no `user_id`; its `id` is the user id. All other tables have `user_id` default `"default"`.
13. Docker: named volume `finally-data:/app/db`. DB path from env `DB_PATH`, default `<repo>/db/finally.db` locally, `/app/db/finally.db` in the container.
14. Charts: Lightweight Charts for price + P&L line charts; Recharts (or custom divs) for the treemap.
15. DB is initialized at app startup (FastAPI lifespan), not on first request.
16. Main chart shows data since page load only (frontend-accumulated from SSE). No price-history endpoint.
17. `trades` table is an audit log only. No endpoint/UI needed.
18. Record one portfolio snapshot at startup, then every 30 s, and right after each trade.
19. Header total value is computed on the frontend from SSE prices × positions + cash; frontend re-fetches `/api/portfolio` after trades and chat actions.

## 3. Runtime layout

- Container workdir `/app/backend`; FastAPI app `app.main:app`; `uvicorn app.main:app --host 0.0.0.0 --port 8000`.
- Frontend: Next.js static export (`output: 'export'`), build output `frontend/out/`. In the container it is copied to `/app/backend/static/`.
- Backend serves static files from env `STATIC_DIR` (default `backend/static`, i.e. `<backend dir>/static`), mounted AFTER all `/api` routes, with `html=True`. If the dir is missing, skip mounting (API still works).
- `.env` lives in the repo root; backend loads it with python-dotenv if present (search `../.env` and `.env`).

## 4. Python module interfaces (code against these names)

### `app.db` (owner: db)
```python
DB_PATH: str                                   # resolved from env DB_PATH at call time via get_db_path()
def get_db_path() -> str
def init_db(path: str | None = None) -> None   # create tables if missing; seed default user + 10 tickers if empty
@contextmanager
def get_conn(path: str | None = None) -> Iterator[sqlite3.Connection]      # read/auto-commit; row_factory=sqlite3.Row
@contextmanager
def transaction(path: str | None = None) -> Iterator[sqlite3.Connection]   # BEGIN IMMEDIATE; commit or rollback
# Repository functions: take conn first, never commit themselves, user_id="default" kwarg.
def get_cash(conn, user_id="default") -> float
def set_cash(conn, amount: float, user_id="default") -> None
def get_watchlist(conn, user_id="default") -> list[str]          # ordered by added_at
def add_to_watchlist(conn, ticker: str, user_id="default") -> bool        # False if already there
def remove_from_watchlist(conn, ticker: str, user_id="default") -> bool   # False if not there
def get_positions(conn, user_id="default") -> list[dict]   # {ticker, quantity, avg_cost, updated_at}
def get_position(conn, ticker: str, user_id="default") -> dict | None
def upsert_position(conn, ticker: str, quantity: float, avg_cost: float, user_id="default") -> None
def delete_position(conn, ticker: str, user_id="default") -> None
def insert_trade(conn, ticker: str, side: str, quantity: float, price: float, user_id="default") -> dict   # returns {id,ticker,side,quantity,price,executed_at}
def insert_snapshot(conn, total_value: float, user_id="default") -> None
def get_snapshots(conn, user_id="default", limit: int | None = None) -> list[dict]   # oldest first, {total_value, recorded_at}
def insert_chat_message(conn, role: str, content: str, actions: dict | None = None, user_id="default") -> dict  # returns {id, role, content, actions, created_at}
def get_recent_chat_messages(conn, limit: int = 20, user_id="default") -> list[dict]   # oldest first, actions parsed from JSON
```
Timestamps: ISO 8601 UTC strings. IDs: uuid4 strings.

### `app.portfolio` (owner: backend)
```python
class TradeError(Exception):  code: str; message: str
def execute_trade(ticker: str, side: str, quantity: float, price_cache, user_id="default") -> dict   # returns trade dict; raises TradeError
def get_portfolio(price_cache, user_id="default") -> dict      # shape of GET /api/portfolio
def record_snapshot(price_cache, user_id="default") -> None
class WatchlistError(Exception): code: str; message: str
async def add_watchlist_ticker(ticker: str, market_source, user_id="default") -> str     # returns normalized ticker; raises WatchlistError
async def remove_watchlist_ticker(ticker: str, market_source, user_id="default") -> str  # keeps feed if position held
```
After a buy of a ticker not currently tracked, `execute_trade` cannot add it to the feed (it needs a price first) — so buys require a cached price (NO_PRICE otherwise).

### `app.llm` (owner: llm)
```python
async def handle_chat(user_message: str, price_cache, market_source, user_id="default") -> dict
# Stores the user message and the assistant message in chat_messages, executes actions via app.portfolio,
# returns the assistant message dict (shape of POST /api/chat response "message" field).
```

## 5. HTTP API (owner: backend; formalized in `planning/API_CONTRACT.md`)

- `GET /api/health` → `{"status": "ok"}`
- `GET /api/stream/prices` → SSE (existing market code; see `backend/app/market/stream.py` for the exact event format).
- `GET /api/portfolio` →
  `{"cash_balance": float, "positions_value": float, "total_value": float, "unrealized_pnl": float,
    "positions": [{"ticker","quantity","avg_cost","current_price","market_value","unrealized_pnl","pnl_percent","weight"}]}`
  (`current_price` falls back to `avg_cost` if no cached price; `weight` is fraction 0–1 of positions_value)
- `POST /api/portfolio/trade` body `{"ticker","quantity","side"}` → 200 `{"trade": {...}, "portfolio": {<GET /api/portfolio shape>}}`;
  400 codes: `INVALID_TICKER`, `INVALID_QUANTITY`, `INVALID_SIDE`, `INSUFFICIENT_CASH`, `INSUFFICIENT_SHARES`, `NO_PRICE`.
- `GET /api/portfolio/history` → `{"snapshots": [{"total_value": float, "recorded_at": str}]}` oldest first.
- `GET /api/watchlist` → `{"tickers": [{"ticker","price","previous_price","session_open","change_percent","direction","timestamp"}]}` (price fields null if not yet priced).
- `POST /api/watchlist` body `{"ticker"}` → 201 `{"ticker": "PYPL"}`; 400 `INVALID_TICKER`, 409 `ALREADY_WATCHED`, 400 `WATCHLIST_FULL`.
- `DELETE /api/watchlist/{ticker}` → 200 `{"ticker": "PYPL", "removed": true}`; 404 `NOT_WATCHED`.
- `GET /api/chat` → `{"messages": [<message>...]}` (last 50, oldest first) — so the chat panel survives reloads.
- `POST /api/chat` body `{"message"}` → 200 `{"message": {"id","role":"assistant","content","actions","created_at"}}` where
  `actions` = `{"trades": [{"ticker","side","quantity","status","price"?,"error"?}], "watchlist_changes": [{"ticker","action","status","error"?}]}` (both arrays may be empty).
  400 `EMPTY_MESSAGE` if blank.
