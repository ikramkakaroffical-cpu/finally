"""Portfolio and watchlist business logic.

Public API (TEAM_BRIEF §4):
    TradeError, WatchlistError
    execute_trade(ticker, side, quantity, price_cache, user_id="default") -> dict
    get_portfolio(price_cache, user_id="default") -> dict
    record_snapshot(price_cache, user_id="default") -> None
    async add_watchlist_ticker(ticker, market_source, user_id="default") -> str
    async remove_watchlist_ticker(ticker, market_source, user_id="default") -> str
Extras:
    get_history, get_watchlist_view, tracked_tickers, sync_feed_after_trade, session_tracker
"""

from .errors import DomainError, TradeError, WatchlistError
from .service import compute_total_value, execute_trade, get_history, get_portfolio, record_snapshot
from .session import SessionOpenTracker, session_tracker
from .validation import MAX_WATCHLIST, normalize_quantity, normalize_ticker
from .watchlist import (
    add_watchlist_ticker,
    get_watchlist_view,
    remove_watchlist_ticker,
    sync_feed_after_trade,
    tracked_tickers,
)

__all__ = [
    "DomainError",
    "TradeError",
    "WatchlistError",
    "execute_trade",
    "get_portfolio",
    "get_history",
    "record_snapshot",
    "compute_total_value",
    "SessionOpenTracker",
    "session_tracker",
    "MAX_WATCHLIST",
    "normalize_ticker",
    "normalize_quantity",
    "add_watchlist_ticker",
    "remove_watchlist_ticker",
    "get_watchlist_view",
    "sync_feed_after_trade",
    "tracked_tickers",
]
