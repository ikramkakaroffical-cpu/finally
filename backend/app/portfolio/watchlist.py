"""Watchlist service and the market-feed rule.

Feed rule: the market data source tracks the union of watchlist + held positions.
Removing a held ticker from the watchlist keeps its price streaming.
"""

from __future__ import annotations

from app import db

from .errors import WatchlistError
from .session import session_tracker
from .validation import MAX_WATCHLIST, normalize_ticker


def tracked_tickers(user_id: str = "default") -> list[str]:
    """Union of watchlist and held position tickers (watchlist order first)."""
    with db.get_conn() as conn:
        watch = db.get_watchlist(conn, user_id=user_id)
        held = [p["ticker"] for p in db.get_positions(conn, user_id=user_id)]
    out = list(watch)
    for t in held:
        if t not in out:
            out.append(t)
    return out


async def add_watchlist_ticker(ticker: str, market_source, user_id: str = "default") -> str:
    t = normalize_ticker(ticker)
    if t is None:
        raise WatchlistError("INVALID_TICKER", f"Invalid ticker: {ticker!r} (1-5 letters)")
    with db.transaction() as conn:
        current = db.get_watchlist(conn, user_id=user_id)
        if t in current:
            raise WatchlistError("ALREADY_WATCHED", f"{t} is already on the watchlist", 409)
        if len(current) >= MAX_WATCHLIST:
            raise WatchlistError(
                "WATCHLIST_FULL", f"Watchlist is full (max {MAX_WATCHLIST} tickers)"
            )
        db.add_to_watchlist(conn, t, user_id=user_id)
    if market_source is not None:
        await market_source.add_ticker(t)
    return t


async def remove_watchlist_ticker(ticker: str, market_source, user_id: str = "default") -> str:
    t = normalize_ticker(ticker)
    if t is None:
        raise WatchlistError("NOT_WATCHED", f"{ticker!r} is not on the watchlist", 404)
    with db.transaction() as conn:
        removed = db.remove_from_watchlist(conn, t, user_id=user_id)
        if not removed:
            raise WatchlistError("NOT_WATCHED", f"{t} is not on the watchlist", 404)
        still_held = db.get_position(conn, t, user_id=user_id) is not None
    if market_source is not None and not still_held:
        await market_source.remove_ticker(t)
    return t


async def sync_feed_after_trade(ticker: str, market_source, user_id: str = "default") -> None:
    """After a trade, drop a ticker from the feed if it is neither held nor watched."""
    t = normalize_ticker(ticker)
    if t is None or market_source is None:
        return
    if t not in tracked_tickers(user_id=user_id) and t in market_source.get_tickers():
        await market_source.remove_ticker(t)


def get_watchlist_view(price_cache, user_id: str = "default") -> list[dict]:
    """Return the GET /api/watchlist `tickers` list."""
    with db.get_conn() as conn:
        tickers = db.get_watchlist(conn, user_id=user_id)
    session_tracker.observe(price_cache)
    out = []
    for t in tickers:
        u = price_cache.get(t)
        if u is None:
            out.append(
                {
                    "ticker": t,
                    "price": None,
                    "previous_price": None,
                    "session_open": None,
                    "change_percent": None,
                    "direction": None,
                    "timestamp": None,
                }
            )
            continue
        open_ = session_tracker.get(t) or u.price
        chg = round((u.price - open_) / open_ * 100, 4) if open_ else 0.0
        out.append(
            {
                "ticker": t,
                "price": u.price,
                "previous_price": u.previous_price,
                "session_open": open_,
                "change_percent": chg,
                "direction": u.direction,
                "timestamp": u.timestamp,
            }
        )
    return out
