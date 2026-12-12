# FinAlly — AI Trading Workstation

An AI-powered trading terminal: live streaming prices, a simulated $10,000 portfolio, and a Claude-powered chat assistant that can analyse your positions and place trades for you. Built entirely by coding agents as the capstone project of an agentic AI coding course.

## Status

| Part | State |
|---|---|
| Market data (price simulator, Massive API client, live price stream) | Done |
| Backend API, database, AI chat | Planned |
| Frontend (Next.js) | Planned |
| Docker image and start/stop scripts | Planned |

The full specification is in [`planning/PLAN.md`](planning/PLAN.md).

## Features (planned)

- Live prices streamed to the browser, flashing green/red on each change
- Watchlist with sparkline mini-charts and a larger chart for the selected ticker
- Buy and sell with fake money: market orders, instant fills, no fees
- Portfolio heatmap, P&L chart and positions table
- AI chat (Claude Opus 5.5) that explains your portfolio and executes trades and watchlist changes
- Dark, data-dense terminal look

## Tech stack

- **Backend:** FastAPI (Python 3.12, managed with `uv`), SQLite
- **Frontend:** Next.js + TypeScript + Tailwind, served as static files by FastAPI
- **Live data:** Server-Sent Events at `/api/stream/prices`
- **AI:** Anthropic Python SDK with structured outputs
- **Market data:** built-in simulator by default; real data from Massive (Polygon.io) if an API key is set
- **Deployment:** one Docker container on port 8000

## Try the market data demo

Requires [uv](https://docs.astral.sh/uv/).

```bash
cd backend
uv sync --extra dev
uv run market_data_demo.py   # live price simulator in the terminal
uv run pytest                # run the tests
```

## Environment variables

Create a `.env` file in the project root:

```bash
ANTHROPIC_API_KEY=your-key-here   # needed for the AI chat
MASSIVE_API_KEY=                  # optional: real market data instead of the simulator
LLM_MOCK=false                    # true = fake AI replies, for testing
```

## Project layout

```
backend/    FastAPI app (market data lives in app/market/)
frontend/   Next.js app (planned)
planning/   Specification and agent docs
scripts/    Start/stop scripts (planned)
test/       End-to-end Playwright tests (planned)
```

## License

See [LICENSE](LICENSE).
