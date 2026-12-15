"""Default seed data: one user with $10,000 and ten watched tickers."""

from __future__ import annotations

import sqlite3
import uuid

from app.db.timeutil import now_iso

DEFAULT_USER_ID = "default"
DEFAULT_CASH = 10000.0
DEFAULT_TICKERS = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]


def seed_defaults(conn: sqlite3.Connection) -> None:
    """Insert the default user and watchlist if the user does not exist yet.

    The watchlist is seeded only when the user row is created, so a user who
    later empties their watchlist does not get it refilled on restart.
    """
    cur = conn.execute(
        "INSERT OR IGNORE INTO users_profile (id, cash_balance, created_at) VALUES (?, ?, ?)",
        (DEFAULT_USER_ID, DEFAULT_CASH, now_iso()),
    )
    if cur.rowcount == 0:
        return
    for ticker in DEFAULT_TICKERS:
        conn.execute(
            "INSERT OR IGNORE INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
            (str(uuid.uuid4()), DEFAULT_USER_ID, ticker, now_iso()),
        )
