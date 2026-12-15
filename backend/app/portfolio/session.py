"""Tracks the first price seen for each ticker in this server session.

Used for the watchlist "Chg (session)" column: (price - session_open) / session_open.
"""

from __future__ import annotations

from threading import Lock


class SessionOpenTracker:
    def __init__(self) -> None:
        self._open: dict[str, float] = {}
        self._lock = Lock()

    def observe(self, price_cache) -> None:
        """Record the current price as session open for any ticker not yet seen."""
        prices = price_cache.get_all()
        with self._lock:
            for ticker, update in prices.items():
                self._open.setdefault(ticker, update.price)

    def get(self, ticker: str) -> float | None:
        with self._lock:
            return self._open.get(ticker)

    def reset(self) -> None:
        with self._lock:
            self._open.clear()


# Process-wide tracker used by the app.
session_tracker = SessionOpenTracker()
