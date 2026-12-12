# Market Data Interface

The unified Python API FinAlly uses to get stock prices. It uses the **Massive API** if `MASSIVE_API_KEY` is set and the **GBM simulator** otherwise. Everything downstream (SSE, portfolio valuation, trade execution, LLM context) reads prices the same way and doesn't know which source is active.

*Updated 2026-12-12 to match the code in `backend/app/market/`. Supersedes `archive/MARKET_INTERFACE.md`. API details are in `MASSIVE_API.md` and simulator details in `MARKET_SIMULATOR.md`.*

---

## 1. Design in one picture

```
                    create_market_data_source(cache)
                     reads MASSIVE_API_KEY at startup
                         │
          key set ───────┴─────── key empty / missing
             │                         │
   MassiveDataSource            SimulatorDataSource
   (poll REST every 15s)        (GBM step every 0.5s)
             │                         │
             └──────── writes ─────────┘
                         ▼
                   PriceCache  (in memory, thread-safe, one per app)
                         │ reads
     ┌───────────────┬───┴──────────┬──────────────────┐
  SSE /api/stream   portfolio     trade execution    LLM chat
  /prices           valuation     (fill price)       context
```

**Rules:**
1. Sources **push** into the cache on their own schedule. Nobody asks a source for a price.
2. All readers use **`PriceCache`** only.
3. The source is chosen **once at startup**. Changing the key requires a restart.

---

## 2. Files

```
backend/app/market/
  __init__.py         public exports (below)
  models.py           PriceUpdate (frozen dataclass)
  cache.py            PriceCache
  interface.py        MarketDataSource (abstract base class)
  factory.py          create_market_data_source()
  massive_client.py   MassiveDataSource
  simulator.py        GBMSimulator + SimulatorDataSource
  seed_prices.py      seed prices, per-ticker params, correlation constants
  stream.py           create_stream_router(): SSE endpoint
```

Public API (import from `app.market`):

```python
from app.market import (
    PriceUpdate, PriceCache, MarketDataSource,
    create_market_data_source, create_stream_router,
)
```

---

## 3. `PriceUpdate`: the only data shape that leaves this layer

```python
@dataclass(frozen=True, slots=True)
class PriceUpdate:
    ticker: str
    price: float
    previous_price: float          # price at the previous update (not previous close)
    timestamp: float               # Unix seconds

    @property
    def change(self) -> float: ...          # price - previous_price, 4 dp
    @property
    def change_percent(self) -> float: ...  # vs previous_price, 4 dp
    @property
    def direction(self) -> str: ...         # "up" | "down" | "flat"

    def to_dict(self) -> dict:              # JSON for SSE
        # {"ticker","price","previous_price","timestamp","change","change_percent","direction"}
```

`change`, `change_percent` and `direction` are **computed properties**, so they can never disagree with `price`/`previous_price`. They are **tick-to-tick** values, used for the green/red flash. "Daily change %" is a different number (see §9).

---

## 4. `PriceCache`

```python
class PriceCache:
    def update(self, ticker: str, price: float, timestamp: float | None = None) -> PriceUpdate
    def get(self, ticker: str) -> PriceUpdate | None
    def get_price(self, ticker: str) -> float | None
    def get_all(self) -> dict[str, PriceUpdate]       # shallow copy
    def remove(self, ticker: str) -> None
    @property
    def version(self) -> int                          # +1 on every update()
    def __len__(self) -> int
    def __contains__(self, ticker: str) -> bool
```

- `update()` rounds to 2 dp. It takes `previous_price` from the last stored entry; the first update of a ticker has `previous_price == price`, so its direction is `"flat"`. `timestamp` defaults to now.
- It's guarded by a `threading.Lock`, which is safe whether writers run in the event loop or in a worker thread.
- `version` lets SSE skip sending when nothing changed.

**Readers:**

```python
price = cache.get_price("AAPL")
if price is None:
    raise TradeError("No price available yet for AAPL")    # PLAN.md §13 item 5
```

---

## 5. `MarketDataSource`: the contract both sources implement

```python
class MarketDataSource(ABC):
    @abstractmethod
    async def start(self, tickers: list[str]) -> None:
        """Start the background task. Call exactly once."""
    @abstractmethod
    async def stop(self) -> None:
        """Cancel the background task. Safe to call more than once."""
    @abstractmethod
    async def add_ticker(self, ticker: str) -> None:
        """Track a new ticker. No-op if already tracked."""
    @abstractmethod
    async def remove_ticker(self, ticker: str) -> None:
        """Stop tracking a ticker AND remove it from the cache. No-op if unknown."""
    @abstractmethod
    def get_tickers(self) -> list[str]:
        """Currently tracked tickers."""
```

| Behaviour | Simulator | Massive |
|---|---|---|
| Update cadence | 0.5 s | 15 s by default (`poll_interval`) |
| Prices available after `start()` | immediately (seed prices written to cache) | after the first poll, which `start()` awaits |
| Price after `add_ticker()` | immediately | at the next poll (up to 15 s) |
| Unknown ticker symbol | accepted; random seed $50–$300 | Massive returns no data, so it never appears in the cache |
| Ticker normalisation | none: the caller must upper-case | upper-cases and strips |

**Callers must normalise tickers themselves.** Upper-case and strip them in the API layer before calling the source, so both sources behave the same.

---

## 6. Factory

```python
def create_market_data_source(price_cache: PriceCache) -> MarketDataSource:
    api_key = os.environ.get("MASSIVE_API_KEY", "").strip()
    if api_key:
        return MassiveDataSource(api_key=api_key, price_cache=price_cache)
    return SimulatorDataSource(price_cache=price_cache)
```

It returns an **unstarted** source. The caller does `await source.start(tickers)`.

> **Free Massive plan:** a free (Basic) key can't call the snapshot endpoint (see `MASSIVE_API.md` §2), so with a free key no prices ever appear. Students should leave `MASSIVE_API_KEY` empty. A future improvement could make the factory check the plan with one test call and fall back to the simulator on a 403. That isn't built now.

---

## 7. Lifecycle in the FastAPI app

```python
from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.market import PriceCache, create_market_data_source, create_stream_router

price_cache = PriceCache()                  # one instance for the whole app

@asynccontextmanager
async def lifespan(app: FastAPI):
    source = create_market_data_source(price_cache)
    tickers = db.tracked_tickers()          # watchlist ∪ open positions (see §8)
    await source.start(tickers)
    app.state.price_cache = price_cache
    app.state.market_source = source
    yield
    await source.stop()

app = FastAPI(lifespan=lifespan)
app.include_router(create_stream_router(price_cache))   # same instance the source writes to
```

| Event | Call |
|---|---|
| App startup | `await source.start(watchlist ∪ positions)` |
| Watchlist add | `await source.add_ticker(t)` |
| Watchlist remove | `await source.remove_ticker(t)` **only if no open position in `t`** |
| Position closed (qty → 0) and not on watchlist | `await source.remove_ticker(t)` |
| Buy of a ticker not tracked | `add_ticker(t)` first; reject the trade if there's still no price |
| Trade fill / valuation | `cache.get_price(t)` |
| App shutdown | `await source.stop()` |

---

## 8. Tracked tickers = watchlist ∪ held positions

`remove_ticker()` also deletes the price from the cache. If it were called for a ticker the user still holds, that position would have no price, and portfolio value would break (PLAN.md §13 item 3). **The API layer owns this rule:**

```python
async def on_watchlist_remove(ticker: str) -> None:
    db.remove_from_watchlist(ticker)
    if not db.has_position(ticker):
        await app.state.market_source.remove_ticker(ticker)
```

---

## 9. Daily change % (PLAN.md §13 item 6)

`PriceUpdate.change_percent` is tick-to-tick, not daily. The recommended definition is **change since the session reference price**:

- **Simulator:** the seed price.
- **Massive:** the previous close (`snap.prev_day.close`).

**Recommended addition**, not yet in the code: give `PriceCache` a `reference: dict[str, float]` that each source sets once per ticker. Expose it as `PriceUpdate.day_change_percent` / `to_dict()["day_change_percent"]`. Until then, the frontend can compute it against the first price it sees after page load.

---

## 10. `MassiveDataSource`

```python
class MassiveDataSource(MarketDataSource):
    def __init__(self, api_key: str, price_cache: PriceCache, poll_interval: float = 15.0): ...
```

- `start()` creates `RESTClient(api_key=...)`, **awaits one poll** so the cache has data, then starts the `_poll_loop` task.
- `_poll_once()` runs the synchronous `client.get_snapshot_all(market_type=STOCKS, tickers=[...])` in `asyncio.to_thread` and writes each result to the cache.
- Every exception is caught and logged; the loop tries again next interval.

### ⚠️ Known bug in current `massive_client.py` (fix in a separate task)

The code reads `snap.last_trade.timestamp / 1000`. The SDK's `LastTrade` has **no `timestamp` attribute**: the field is `sip_timestamp`, in **nanoseconds**. Every snapshot therefore raises `AttributeError`, which is caught and logged as "Skipping snapshot", so **no prices reach the cache with a real key**. The unit tests don't catch it because their mocks set `.timestamp`.

On the Starter plan, `last_trade` is `None`, and that fails the same way.

**Fix:** replace the extraction with the fallback chain from `MASSIVE_API.md` §5:

```python
for snap in snapshots:
    result = snapshot_price(snap)          # last_trade → min.close → day.close → prev_day.close
    if result is None:
        logger.warning("No usable price for %s", snap.ticker)
        continue
    price, ts = result
    self._cache.update(ticker=snap.ticker, price=price, timestamp=ts)
```

Also pass a **copy** of the ticker list to the worker thread (`tickers=list(self._tickers)`), so an `add_ticker` during a poll can't change the list mid-request. Update the test mocks to use `sip_timestamp` (in ns), and add a test where `last_trade=None`.

---

## 11. `SimulatorDataSource`

```python
class SimulatorDataSource(MarketDataSource):
    def __init__(self, price_cache: PriceCache, update_interval: float = 0.5,
                 event_probability: float = 0.001): ...
```

- `start()` builds a `GBMSimulator`, writes every seed price to the cache immediately, then loops: `step()` → `cache.update()` for each ticker → `sleep(0.5)`.
- `add_ticker()` writes the new ticker's starting price to the cache straight away.
- Exceptions in a step are logged and the loop continues.

See `MARKET_SIMULATOR.md` for the maths.

---

## 12. SSE contract (`GET /api/stream/prices`)

- `create_stream_router(cache)` returns a router with prefix `/api/stream`.
- It first sends `retry: 1000` (the browser reconnects after 1 s).
- Every 0.5 s, **if `cache.version` changed**, it sends one event with **all** tickers:

```
data: {"AAPL": {"ticker":"AAPL","price":190.12,"previous_price":190.08,"timestamp":1765497600.5,"change":0.04,"change_percent":0.021,"direction":"up"}, "MSFT": {...}}

```

- It stops when `request.is_disconnected()` is true.
- Headers: `Cache-Control: no-cache`, `X-Accel-Buffering: no`.

The frontend uses `new EventSource("/api/stream/prices")` and merges each event into its state.

**Note:** `stream.py` declares `router` at module level, so calling `create_stream_router()` twice registers the route twice. Create the `APIRouter` inside the function if this ever becomes a problem, for example in tests.

---

## 13. Testing guidance

- **Cache:** first update is flat; up/down direction; rounding; `version` increments; `remove()`.
- **Factory:** empty, whitespace or missing key gives the simulator; a key gives Massive (monkeypatch the env).
- **Massive:** mock `RESTClient.get_snapshot_all` with objects that have the **real** SDK attribute names (`last_trade.price`, `last_trade.sip_timestamp` in ns, `min.close`, `day.close`, `prev_day.close`). Cover `last_trade=None`. Check that an exception in a poll doesn't kill the loop.
- **Simulator source:** after `start()`, every ticker is in the cache; after `add_ticker()`, the new ticker is in the cache immediately.
- **Contract:** one parametrised test runs the same lifecycle (start → add → remove → stop) against both sources.
