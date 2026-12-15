"""FinAlly FastAPI application.

Run: uvicorn app.main:app --host 0.0.0.0 --port 8000   (from backend/)
"""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent

# Load .env from the repo root (and backend/ or cwd if present). Existing env vars win.
for _env in (REPO_ROOT / ".env", BACKEND_DIR / ".env", Path.cwd() / ".env"):
    if _env.is_file():
        load_dotenv(_env, override=False)

from app import db  # noqa: E402
from app.api import api_router, register_exception_handlers  # noqa: E402
from app.market import PriceCache, create_market_data_source, create_stream_router  # noqa: E402
from app.portfolio import record_snapshot, session_tracker, tracked_tickers  # noqa: E402

logger = logging.getLogger("finally")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

# Hidden testing hook: seconds between periodic portfolio snapshots (default 30, per PLAN.md).
# Deliberately not in .env.example; documented in planning/API_CONTRACT.md for the tester.
SNAPSHOT_INTERVAL = float(os.environ.get("SNAPSHOT_INTERVAL", "30"))
SESSION_OBSERVE_INTERVAL = 0.5

# One process-wide price cache. The SSE router is bound to it at import time.
price_cache = PriceCache()


async def _snapshot_loop() -> None:
    while True:
        await asyncio.sleep(SNAPSHOT_INTERVAL)
        try:
            await asyncio.to_thread(record_snapshot, price_cache)
        except Exception:
            logger.exception("Periodic snapshot failed")


async def _session_observe_loop() -> None:
    while True:
        session_tracker.observe(price_cache)
        await asyncio.sleep(SESSION_OBSERVE_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    db.init_db()

    # Fresh state for this app run (matters when the app is restarted in tests).
    for ticker in list(price_cache.get_all()):
        price_cache.remove(ticker)
    session_tracker.reset()

    source = create_market_data_source(price_cache)
    await source.start(tracked_tickers())
    session_tracker.observe(price_cache)

    app.state.price_cache = price_cache
    app.state.market_source = source

    try:
        record_snapshot(price_cache)
    except Exception:
        logger.exception("Startup snapshot failed")

    tasks = [
        asyncio.create_task(_snapshot_loop(), name="snapshot-loop"),
        asyncio.create_task(_session_observe_loop(), name="session-observe-loop"),
    ]
    try:
        yield
    finally:
        for task in tasks:
            task.cancel()
        for task in tasks:
            with suppress(asyncio.CancelledError, Exception):
                await task
        await source.stop()


app = FastAPI(title="FinAlly", version="0.1.0", lifespan=lifespan)
app.state.price_cache = price_cache
app.state.market_source = None
register_exception_handlers(app)

app.include_router(create_stream_router(price_cache))
app.include_router(api_router)


def _static_dir() -> Path:
    raw = os.environ.get("STATIC_DIR")
    return Path(raw) if raw else BACKEND_DIR / "static"


_static = _static_dir()
if _static.is_dir():
    app.mount("/", StaticFiles(directory=str(_static), html=True), name="static")
else:
    logger.info("Static dir %s not found; serving API only", _static)
