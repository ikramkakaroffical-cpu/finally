# Massive API Reference (formerly Polygon.io)

Reference for the Massive REST API as used (or usable) by FinAlly, covering **real-time** and **end-of-day** prices for **multiple tickers**.

*Researched 2026-12-12 from massive.com/docs, massive.com/pricing and the source of the official Python client (github.com/massive-com/client-python, v2.14.0). Supersedes `archive/MASSIVE_API.md`, which had wrong attribute names for the Python client.*

---

## 1. Summary for FinAlly

| Question | Answer |
|---|---|
| Base URL | `https://api.massive.com` (legacy `https://api.polygon.io` still works) |
| Auth | `Authorization: Bearer <API_KEY>` header (the Python client does this for you) |
| Python package | `massive` (v2.14.0, Python ≥ 3.10). `uv add massive` |
| Env var read by the client | `MASSIVE_API_KEY` |
| Best call for live prices, many tickers | Full market snapshot, `get_snapshot_all(...)`: **one request for all tickers** |
| Best call for end-of-day prices, many tickers | Grouped daily, `get_grouped_daily_aggs(date)`: **one request returns every US stock** |
| Works on the free (Basic) plan? | **End-of-day only.** Snapshots, last trade and last quote are **not** included on Basic. |

> **Important for students on the free plan:** leave `MASSIVE_API_KEY` empty. FinAlly then uses the built-in simulator. A free key makes the backend choose Massive, every snapshot poll is rejected, and no prices appear.

---

## 2. Plans and what each one can call

Stocks plans (individual): **Basic** (free), **Starter**, **Developer**, **Advanced** ($199/month). Business plans also exist.

| Endpoint | Basic (free) | Starter | Developer | Advanced |
|---|---|---|---|---|
| Full market / single-ticker snapshot | ❌ | ✅ 15-min delayed | ✅ 15-min delayed | ✅ real-time |
| Last trade | ❌ | ❌ | ✅ 15-min delayed | ✅ real-time |
| Last quote (NBBO) | ❌ | ❌ | ❌ | ✅ real-time |
| Grouped daily (all tickers, one day) | ✅ end-of-day | ✅ | ✅ | ✅ |
| Previous day bar | ✅ end-of-day | ✅ | ✅ | ✅ |
| Custom bars (aggregates) | ✅ end-of-day | ✅ | ✅ | ✅ |
| History depth | 2 years | 5 years | 10 years | all |

**Rate limits.** The free plan is commonly limited to **5 requests/minute**. The current pricing page doesn't state the number, so treat it as approximate. Paid plans are effectively unlimited; stay under ~100 requests/second. FinAlly polls every 15 s by default, which fits the free limit, and 2–5 s is fine on paid plans.

**Consequences:**
- On **Starter**, a snapshot has **no `lastTrade`** object (it's only returned when the plan includes trades). Read the price from `min.close` or `day.close` instead (see §5).
- On **Starter and Developer**, "current" prices are **15 minutes old**.
- Only **Advanced** gives true real-time prices.

---

## 3. Client setup

```python
from massive import RESTClient

client = RESTClient()                          # reads MASSIVE_API_KEY from the environment
client = RESTClient(api_key="your_key_here")   # or pass it explicitly (preferred in FinAlly)
```

Constructor defaults (from source): `connect_timeout=10.0`, `read_timeout=10.0`, `retries=3`, `pagination=True`, `base="https://api.massive.com"`.

- The default `api_key` is evaluated **when the module is imported** (`os.getenv("MASSIVE_API_KEY")`). If `.env` is loaded later, pass the key explicitly.
- Built-in retries cover HTTP 413, 429, 499, 500, 502, 503 and 504, with backoff factor 0.1.
- The client is **synchronous** (urllib3). In an asyncio app, call it with `asyncio.to_thread(...)`.

---

## 4. Real-time prices for multiple tickers

### 4.1 Full market snapshot (primary endpoint for FinAlly)

**REST:** `GET /v2/snapshot/locale/us/markets/stocks/tickers?tickers=AAPL,MSFT,NVDA`

| Query param | Type | Notes |
|---|---|---|
| `tickers` | comma-separated string | Case-sensitive. Omit it to get **every** ticker. |
| `include_otc` | bool | Default `false` |

```bash
curl -H "Authorization: Bearer $MASSIVE_API_KEY" \
  "https://api.massive.com/v2/snapshot/locale/us/markets/stocks/tickers?tickers=AAPL,MSFT"
```

**Response (abridged):**

```json
{
  "status": "OK",
  "count": 1,
  "tickers": [
    {
      "ticker": "AAPL",
      "todaysChange": -1.42,
      "todaysChangePerc": -0.74,
      "updated": 1765497600000000000,
      "day":     {"o": 191.2, "h": 192.0, "l": 189.1, "c": 190.1, "v": 51234567, "vw": 190.4},
      "prevDay": {"o": 190.0, "h": 192.5, "l": 189.0, "c": 191.52, "v": 48000000, "vw": 191.0},
      "min":     {"o": 190.0, "h": 190.2, "l": 189.9, "c": 190.1, "v": 12000, "av": 51234567, "n": 140, "t": 1765497540000},
      "lastTrade": {"p": 190.1, "s": 100, "x": 4, "i": "52983525029461", "c": [14, 41], "t": 1765497599123456789},
      "lastQuote": {"p": 190.09, "s": 5, "P": 190.11, "S": 3, "t": 1765497599223456789}
    }
  ]
}
```

**Python:**

```python
from massive import RESTClient
from massive.rest.models import SnapshotMarketType

client = RESTClient(api_key=api_key)

snapshots = client.get_snapshot_all(
    market_type=SnapshotMarketType.STOCKS,   # or "stocks"
    tickers=["AAPL", "GOOGL", "MSFT"],       # list is joined with commas for you
)

for snap in snapshots:
    lt = snap.last_trade                      # None on Starter (no trades access)
    if lt is not None:
        print(snap.ticker, lt.price, lt.sip_timestamp)    # sip_timestamp is NANOseconds
    print("  day close:", snap.day.close if snap.day else None)
    print("  prev close:", snap.prev_day.close if snap.prev_day else None)
    print("  change %:", snap.todays_change_percent)
```

Signature: `get_snapshot_all(market_type, tickers=None, params=None, raw=False, include_otc=False, options=None) -> List[TickerSnapshot]`

### 4.2 `TickerSnapshot` attribute map (verified from client source)

| Python attribute | JSON key | Type / class |
|---|---|---|
| `ticker` | `ticker` | str |
| `day` | `day` | `Agg`: today's session bar |
| `prev_day` | `prevDay` | `Agg`: previous session bar |
| `min` | `min` | `MinuteSnapshot`: latest 1-minute bar |
| `last_trade` | `lastTrade` | `LastTrade`, **may be `None`** |
| `last_quote` | `lastQuote` | `LastQuote`, **may be `None`** |
| `todays_change` | `todaysChange` | float |
| `todays_change_percent` | `todaysChangePerc` | float |
| `updated` | `updated` | int, **nanoseconds** |

| Class | Attributes (JSON key) |
|---|---|
| `Agg` | `open`(o) `high`(h) `low`(l) `close`(c) `volume`(v) `vwap`(vw) `timestamp`(t) `transactions`(n) `otc` |
| `MinuteSnapshot` | `open`(o) `high`(h) `low`(l) `close`(c) `volume`(v) `vwap`(vw) `accumulated_volume`(av) `transactions`(n) `timestamp`(t, **ms**) |
| `LastTrade` | `price`(p) `size`(s) `exchange`(x) `id`(i) `conditions`(c) `sip_timestamp`(t, **ns**) `participant_timestamp`(y, ns) `trf_timestamp`(f, ns) `tape`(z) |
| `LastQuote` | `bid_price`(p) `bid_size`(s) `ask_price`(P) `ask_size`(S) `sip_timestamp`(t, **ns**) `bid_exchange`(x) `ask_exchange`(X) |

> ⚠️ `LastTrade` has **no** `timestamp` attribute. It is `sip_timestamp`, in **nanoseconds**. The older docs (and the current `massive_client.py`) use `last_trade.timestamp / 1000`, which is wrong.

### 4.3 Single-ticker snapshot

```python
snap = client.get_snapshot_ticker(market_type=SnapshotMarketType.STOCKS, ticker="AAPL")
```

REST: `GET /v2/snapshot/locale/us/markets/stocks/tickers/{ticker}`. It returns the same `TickerSnapshot` shape. FinAlly doesn't need it, because the multi-ticker call covers one ticker too.

### 4.4 Last trade and last quote (one ticker per call)

```python
t = client.get_last_trade(ticker="AAPL")    # GET /v2/last/trade/AAPL   (Developer+)
print(t.price, t.size, t.sip_timestamp)

q = client.get_last_quote(ticker="AAPL")    # GET /v2/last/nbbo/AAPL    (Advanced only)
print(q.bid_price, q.ask_price)
```

**Don't use these for polling a watchlist.** They take one request per ticker, so 10 tickers cost 10 calls.

---

## 5. Choosing "the price" from a snapshot

The snapshot fields that are filled in depend on the plan and on the time of day. Use this fallback order:

```python
import time

def snapshot_price(snap) -> tuple[float, float] | None:
    """Return (price, unix_seconds) from a TickerSnapshot, or None if nothing usable."""
    lt = snap.last_trade
    if lt is not None and lt.price:
        ts = lt.sip_timestamp / 1e9 if lt.sip_timestamp else time.time()
        return lt.price, ts
    if snap.min is not None and snap.min.close:
        ts = snap.min.timestamp / 1e3 if snap.min.timestamp else time.time()
        return snap.min.close, ts
    if snap.day is not None and snap.day.close:
        return snap.day.close, (snap.updated / 1e9 if snap.updated else time.time())
    if snap.prev_day is not None and snap.prev_day.close:
        return snap.prev_day.close, time.time()
    return None
```

- **Previous close** (`snap.prev_day.close`) is the right reference for "daily change %", as in PLAN.md §13 item 6.
- Snapshot data is **cleared each day at 9:00 PM ET**, before the overnight session (a change effective 2026-12-06). Just after the reset, `day` can be empty, so the fallback order above handles it.

---

## 6. End-of-day prices for multiple tickers

### 6.1 Grouped daily: every US stock for one date, in one call (works on free plan)

**REST:** `GET /v2/aggs/grouped/locale/us/market/stocks/{date}?adjusted=true`

```json
{
  "status": "OK", "adjusted": true, "queryCount": 11000, "resultsCount": 11000,
  "results": [
    {"T": "AAPL", "o": 191.2, "h": 192.0, "l": 189.1, "c": 190.1, "v": 51234567, "vw": 190.4, "t": 1765486800000, "n": 612345}
  ]
}
```

```python
from datetime import date, timedelta

def latest_closes(client, tickers: list[str], max_lookback_days: int = 7) -> dict[str, float]:
    """Closing prices for `tickers` from the most recent trading day with data."""
    wanted = set(tickers)
    day = date.today() - timedelta(days=1)
    for _ in range(max_lookback_days):              # skip weekends/holidays
        aggs = client.get_grouped_daily_aggs(date=day.isoformat(), adjusted=True)
        if aggs:
            return {a.ticker: a.close for a in aggs if a.ticker in wanted}
        day -= timedelta(days=1)
    return {}
```

Signature: `get_grouped_daily_aggs(date, adjusted=None, params=None, raw=False, locale="us", market_type="stocks", include_otc=False, options=None) -> List[GroupedDailyAgg]`

`GroupedDailyAgg` attributes: `ticker`(T) `open` `high` `low` `close` `volume` `vwap` `timestamp`(ms) `transactions` `otc`.

The response holds about 11k rows, so download it once and filter locally. A non-trading day returns an empty list.

### 6.2 Previous day bar (one ticker)

**REST:** `GET /v2/aggs/ticker/{ticker}/prev?adjusted=true`

```python
bars = client.get_previous_close_agg(ticker="AAPL")   # returns a LIST of PreviousCloseAgg
prev = bars[0] if bars else None
print(prev.close, prev.open, prev.high, prev.low, prev.volume, prev.timestamp)   # timestamp in ms
```

### 6.3 Custom bars / history (one ticker, date range)

**REST:** `GET /v2/aggs/ticker/{ticker}/range/{multiplier}/{timespan}/{from}/{to}?adjusted=true&sort=asc&limit=5000`

```python
for bar in client.list_aggs(ticker="AAPL", multiplier=1, timespan="day",
                            from_="2026-11-01", to="2026-12-11", limit=5000):
    print(bar.timestamp, bar.open, bar.high, bar.low, bar.close, bar.volume)
```

- `timespan` takes `minute`, `hour`, `day`, `week` or `month`.
- `from_` has a trailing underscore.
- `list_aggs` is an iterator that follows `next_url` pagination automatically. Max `limit` is 50000.
- From 2026-12-07, a daily bar's `t` is 9:00 PM ET on the previous evening.

FinAlly doesn't use this today. It would back an optional "price history" endpoint (PLAN.md §13 item 16).

---

## 7. Timestamps: units differ by field

| Field | Unit | Convert to Unix seconds |
|---|---|---|
| `last_trade.sip_timestamp`, `last_quote.sip_timestamp`, `snap.updated` | nanoseconds | `/ 1e9` |
| `min.timestamp`, aggregate `timestamp` (bars, grouped daily, prev close) | milliseconds | `/ 1e3` |

---

## 8. Errors

- No key: the client raises `massive.exceptions.AuthError`.
- Any non-200 response, after the built-in retries: `massive.exceptions.BadResponse`. The message is the raw response body, and the client doesn't map status codes to named errors. Typical causes:
  - 401: bad key
  - 403 / `NOT_AUTHORIZED`: your plan doesn't include the endpoint. This is what a free key gets on snapshots.
  - 429: rate limited
- A 200 response missing its `results`/`tickers` key comes back as an **empty list**, not an error.

FinAlly's poller should log the error and try again on the next interval, never crash. Repeated 403s mean the plan is wrong for the endpoint, and the log message should say so.

---

## 9. How FinAlly uses Massive

1. `create_market_data_source()` picks `MassiveDataSource` only if `MASSIVE_API_KEY` is non-empty.
2. Every `poll_interval` seconds (default 15), one `get_snapshot_all(tickers=[...])` call runs in a worker thread.
3. Each snapshot goes through `snapshot_price()` (§5), then `PriceCache.update(ticker, price, timestamp)`.
4. Errors are logged, and the loop keeps going.

The full design is in `MARKET_INTERFACE.md`.

---

## Sources

- https://massive.com/pricing
- https://massive.com/docs/rest/stocks/snapshots/full-market-snapshot
- https://massive.com/docs/rest/stocks/snapshots/single-ticker-snapshot
- https://massive.com/docs/rest/stocks/aggregates/daily-market-summary
- https://massive.com/docs/rest/stocks/aggregates/previous-day-bar
- https://massive.com/docs/rest/stocks/aggregates/custom-bars
- https://massive.com/docs/rest/stocks/trades-quotes/last-trade
- https://massive.com/docs/rest/stocks/trades-quotes/last-quote
- https://github.com/massive-com/client-python (`massive/rest/__init__.py`, `base.py`, `snapshot.py`, `aggs.py`, `models/*.py`)
- https://pypi.org/project/massive/
