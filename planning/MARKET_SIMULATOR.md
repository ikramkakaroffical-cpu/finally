# Market Simulator

How FinAlly makes realistic live stock prices when no Massive API key is set. This is the **default** data source: free, offline, and no account needed.

*Updated 2026-12-12 to match `backend/app/market/simulator.py` and `seed_prices.py`. Supersedes `archive/MARKET_SIMULATOR.md`. The interface it implements is in `MARKET_INTERFACE.md`.*

---

## 1. Goals

- Prices **look real**: small continuous wiggles, occasional jumps, never negative.
- Related stocks **move together** (tech with tech, banks with banks).
- **Something happens on screen** every few seconds, which makes the demo lively.
- It's **fast** (called every 500 ms) and has **no dependencies** beyond `numpy`.
- It accepts **any ticker** the user adds, not only the default ten.

---

## 2. Price model: Geometric Brownian Motion (GBM)

Every tick, each price is multiplied by a small random factor:

```
S(t+dt) = S(t) · exp( (μ − σ²/2)·dt  +  σ·√dt·Z )
```

| Symbol | Meaning | Example |
|---|---|---|
| `S(t)` | current price | 190.00 |
| `μ` (mu) | yearly drift, the expected return | 0.05 = +5 %/year |
| `σ` (sigma) | yearly volatility, how jumpy the price is | 0.22 = 22 %/year |
| `dt` | one tick as a fraction of a trading year | ≈ 8.48 × 10⁻⁸ |
| `Z` | random number from a standard normal distribution, correlated across tickers | |

**Why GBM:** it's the textbook stock model (the one behind Black–Scholes). Because the step is a multiplication by `exp(...)`, the price **can never go below zero**, and percentage moves are the same size whatever the price level.

**Time step:**

```python
TRADING_SECONDS_PER_YEAR = 252 * 6.5 * 3600      # 5,896,800
DEFAULT_DT = 0.5 / TRADING_SECONDS_PER_YEAR      # ≈ 8.48e-8 (one 500 ms tick)
```

**What that looks like (AAPL, σ = 0.22, price $190):**

| Horizon | Typical move (1 standard deviation) |
|---|---|
| One tick (0.5 s) | σ·√dt ≈ 0.0064 % ≈ **$0.01** |
| One minute (120 ticks) | ≈ 0.07 % ≈ $0.13 |
| One trading day | σ/√252 ≈ **1.4 %** ≈ $2.6 |

Most ticks change the price by about a cent, so the flash animation fires almost every tick. That's what we want.

---

## 3. Correlated moves (Cholesky)

Real stocks share news, so their daily moves are correlated. The simulator does this in three steps:

1. Build an `n × n` correlation matrix `C` for the tracked tickers.
2. Compute `L = cholesky(C)` once, and again whenever tickers change.
3. Each tick, draw `n` independent normals `z` and use `Z = L @ z`.

The `Z` values now have exactly the correlations in `C`.

**Correlation rules** (`seed_prices.py`, applied in this order by `_pairwise_correlation`):

| Pair | ρ | Constant |
|---|---|---|
| Either ticker is TSLA | 0.3 | `TSLA_CORR` ("does its own thing") |
| Both in tech group | 0.6 | `INTRA_TECH_CORR` |
| Both in finance group | 0.5 | `INTRA_FINANCE_CORR` |
| Anything else (cross-sector, unknown tickers) | 0.3 | `CROSS_GROUP_CORR` |

```python
CORRELATION_GROUPS = {
    "tech":    {"AAPL", "GOOGL", "MSFT", "AMZN", "META", "NVDA", "NFLX"},
    "finance": {"JPM", "V"},
}
```

This matrix is always positive definite, so Cholesky always succeeds. If you ever add new groups with very different values, check that `np.linalg.cholesky` still succeeds, because it raises `LinAlgError` otherwise. Rebuilding is O(n²) to fill and O(n³) to factor, which is trivial for n < 50.

---

## 4. Random events ("drama")

After the GBM step, each ticker has a small chance per tick of a sudden jump:

```python
if random.random() < event_probability:          # default 0.001
    shock = random.uniform(0.02, 0.05) * random.choice([-1, 1])
    price *= 1 + shock                            # a 2–5 % jump, up or down
```

- Per ticker: 0.001 × 2 ticks/s means about **one event every 8 minutes**.
- With 10 tickers, **an event somewhere about every 50 seconds**.
- Events are independent (not correlated), which feels like company-specific news.

---

## 5. Starting prices and per-ticker parameters

```python
SEED_PRICES = {
    "AAPL": 190.00, "GOOGL": 175.00, "MSFT": 420.00, "AMZN": 185.00, "TSLA": 250.00,
    "NVDA": 800.00, "META": 500.00, "JPM": 195.00, "V": 280.00, "NFLX": 600.00,
}

TICKER_PARAMS = {
    "AAPL":  {"sigma": 0.22, "mu": 0.05},
    "GOOGL": {"sigma": 0.25, "mu": 0.05},
    "MSFT":  {"sigma": 0.20, "mu": 0.05},
    "AMZN":  {"sigma": 0.28, "mu": 0.05},
    "TSLA":  {"sigma": 0.50, "mu": 0.03},   # very volatile
    "NVDA":  {"sigma": 0.40, "mu": 0.08},   # volatile, strong drift
    "META":  {"sigma": 0.30, "mu": 0.05},
    "JPM":   {"sigma": 0.18, "mu": 0.04},   # calm bank
    "V":     {"sigma": 0.17, "mu": 0.04},   # calm payments
    "NFLX":  {"sigma": 0.35, "mu": 0.05},
}

DEFAULT_PARAMS = {"sigma": 0.25, "mu": 0.05}     # any other ticker
```

**Unknown tickers** (for example a user adding `PYPL`) get a **random seed price between $50 and $300**, `DEFAULT_PARAMS`, and correlation 0.3 with everything.

> **Open decision:** PLAN.md §13 item 4 suggests a fixed $100 default instead of a random one. A fixed value is easier to test, while random looks more natural. Either way, keep the rule in one place (`_add_ticker_internal`) and note the choice in PLAN.md. Ticker *validation* (1–5 upper-case letters, max 30 tickers) belongs in the API layer, not the simulator.

---

## 6. Code structure

```
backend/app/market/
  seed_prices.py   constants only: SEED_PRICES, TICKER_PARAMS, DEFAULT_PARAMS,
                   CORRELATION_GROUPS, *_CORR
  simulator.py     GBMSimulator         pure maths, synchronous, no I/O
                   SimulatorDataSource  async wrapper implementing MarketDataSource
```

### 6.1 `GBMSimulator`: pure, synchronous, easy to unit test

```python
class GBMSimulator:
    TRADING_SECONDS_PER_YEAR = 252 * 6.5 * 3600
    DEFAULT_DT = 0.5 / TRADING_SECONDS_PER_YEAR

    def __init__(self, tickers: list[str], dt: float = DEFAULT_DT,
                 event_probability: float = 0.001) -> None: ...

    def step(self) -> dict[str, float]:          # advance one tick, return {ticker: price (2 dp)}
    def add_ticker(self, ticker: str) -> None:   # no-op if present; rebuilds Cholesky
    def remove_ticker(self, ticker: str) -> None # no-op if absent; rebuilds Cholesky
    def get_price(self, ticker: str) -> float | None
    def get_tickers(self) -> list[str]
```

Internals:
- `_tickers` (ordered list; index i ↔ row i of the Cholesky matrix)
- `_prices` and `_params` dicts
- `_cholesky` (`None` when there are fewer than 2 tickers)
- `_add_ticker_internal()` adds without rebuilding, so the constructor rebuilds only once for the whole initial list.

The core of `step()`:

```python
z = np.random.standard_normal(n)
if self._cholesky is not None:
    z = self._cholesky @ z
for i, t in enumerate(self._tickers):
    mu, sigma = self._params[t]["mu"], self._params[t]["sigma"]
    self._prices[t] *= math.exp((mu - 0.5 * sigma**2) * self._dt
                                + sigma * math.sqrt(self._dt) * z[i])
    if random.random() < self._event_prob:
        self._prices[t] *= 1 + random.uniform(0.02, 0.05) * random.choice([-1, 1])
    result[t] = round(self._prices[t], 2)
```

Internal prices keep full precision; only the returned value is rounded. That means rounding errors never build up.

### 6.2 `SimulatorDataSource`: connects the maths to the app

```python
class SimulatorDataSource(MarketDataSource):
    def __init__(self, price_cache: PriceCache, update_interval: float = 0.5,
                 event_probability: float = 0.001) -> None: ...
```

| Method | What it does |
|---|---|
| `start(tickers)` | builds `GBMSimulator`, **writes all seed prices to the cache immediately**, starts the `simulator-loop` task |
| `_run_loop()` | forever: `step()` → `cache.update()` per ticker → `sleep(interval)`; exceptions are logged, the loop continues |
| `add_ticker(t)` | adds to the simulator and **writes its price to the cache immediately** (so the user can trade it right away) |
| `remove_ticker(t)` | removes from the simulator and the cache |
| `stop()` | cancels the task and waits for it; safe to call twice |

---

## 7. Tuning knobs

| Want | Change |
|---|---|
| Calmer prices | lower `sigma` in `TICKER_PARAMS` / `DEFAULT_PARAMS` |
| More or fewer jumps | `event_probability` (constructor arg) |
| Bigger jumps | the `uniform(0.02, 0.05)` range in `step()` |
| Faster ticks | `update_interval` (if you change it, also pass `dt = interval / TRADING_SECONDS_PER_YEAR`) |
| "Fast-forward" market for demos | pass a larger `dt` (for example ×60) with the same interval |
| Repeatable runs (tests) | `np.random.seed(n)` **and** `random.seed(n)`, because both random sources are used |

---

## 8. Testing checklist

Existing tests are in `backend/tests/market/test_simulator.py` and `test_simulator_source.py`.

- Prices are always > 0 after many steps, including with a large `sigma`.
- `step()` returns exactly the tracked tickers, rounded to 2 dp.
- With `event_probability=0` and a fixed seed, the standard deviation of log returns over many steps ≈ `σ·√dt` (statistical check, wide tolerance).
- The sample correlation of two tech tickers' returns ≈ 0.6, and tech vs JPM ≈ 0.3.
- `add_ticker` / `remove_ticker` are idempotent, and the Cholesky shape matches the ticker count.
- An unknown ticker gets a price in [50, 300] and `DEFAULT_PARAMS`.
- `SimulatorDataSource`: the cache is filled right after `start()` and right after `add_ticker()`; `stop()` twice doesn't raise.

---

## 9. Limits (by design)

- There's no market calendar: the simulator runs 24/7, and there are no overnight gaps.
- There's no history before start-up: charts fill in from page load (PLAN.md §13 item 16).
- Prices reset to the seed values on every restart. That's fine for a simulated portfolio, because positions store their own `avg_cost`. It does mean P&L can jump after a restart.
