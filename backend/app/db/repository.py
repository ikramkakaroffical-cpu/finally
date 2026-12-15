"""Repository functions. Each takes a connection first and never commits itself.

Use `get_conn()` for single statements (autocommit) or `transaction()` to group writes.
"""

from __future__ import annotations

import json
import sqlite3
import uuid
from typing import Any

from app.db.timeutil import now_iso

# --- users_profile ---------------------------------------------------------


def get_cash(conn: sqlite3.Connection, user_id: str = "default") -> float:
    row = conn.execute("SELECT cash_balance FROM users_profile WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        raise LookupError(f"User profile not found: {user_id}")
    return float(row["cash_balance"])


def set_cash(conn: sqlite3.Connection, amount: float, user_id: str = "default") -> None:
    cur = conn.execute(
        "UPDATE users_profile SET cash_balance = ? WHERE id = ?", (float(amount), user_id)
    )
    if cur.rowcount == 0:
        conn.execute(
            "INSERT INTO users_profile (id, cash_balance, created_at) VALUES (?, ?, ?)",
            (user_id, float(amount), now_iso()),
        )


# --- watchlist -------------------------------------------------------------


def get_watchlist(conn: sqlite3.Connection, user_id: str = "default") -> list[str]:
    rows = conn.execute(
        "SELECT ticker FROM watchlist WHERE user_id = ? ORDER BY added_at, rowid", (user_id,)
    ).fetchall()
    return [r["ticker"] for r in rows]


def add_to_watchlist(conn: sqlite3.Connection, ticker: str, user_id: str = "default") -> bool:
    """Add a ticker. Returns False if it was already on the watchlist."""
    cur = conn.execute(
        "INSERT OR IGNORE INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
        (str(uuid.uuid4()), user_id, ticker, now_iso()),
    )
    return cur.rowcount == 1


def remove_from_watchlist(conn: sqlite3.Connection, ticker: str, user_id: str = "default") -> bool:
    """Remove a ticker. Returns False if it was not on the watchlist."""
    cur = conn.execute("DELETE FROM watchlist WHERE user_id = ? AND ticker = ?", (user_id, ticker))
    return cur.rowcount > 0


# --- positions -------------------------------------------------------------


def _position_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "ticker": row["ticker"],
        "quantity": float(row["quantity"]),
        "avg_cost": float(row["avg_cost"]),
        "updated_at": row["updated_at"],
    }


def get_positions(conn: sqlite3.Connection, user_id: str = "default") -> list[dict]:
    rows = conn.execute(
        "SELECT ticker, quantity, avg_cost, updated_at FROM positions "
        "WHERE user_id = ? ORDER BY ticker",
        (user_id,),
    ).fetchall()
    return [_position_dict(r) for r in rows]


def get_position(conn: sqlite3.Connection, ticker: str, user_id: str = "default") -> dict | None:
    row = conn.execute(
        "SELECT ticker, quantity, avg_cost, updated_at FROM positions "
        "WHERE user_id = ? AND ticker = ?",
        (user_id, ticker),
    ).fetchone()
    return _position_dict(row) if row else None


def upsert_position(
    conn: sqlite3.Connection,
    ticker: str,
    quantity: float,
    avg_cost: float,
    user_id: str = "default",
) -> None:
    conn.execute(
        "INSERT INTO positions (id, user_id, ticker, quantity, avg_cost, updated_at) "
        "VALUES (?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (user_id, ticker) DO UPDATE SET "
        "quantity = excluded.quantity, avg_cost = excluded.avg_cost, "
        "updated_at = excluded.updated_at",
        (str(uuid.uuid4()), user_id, ticker, float(quantity), float(avg_cost), now_iso()),
    )


def delete_position(conn: sqlite3.Connection, ticker: str, user_id: str = "default") -> None:
    conn.execute("DELETE FROM positions WHERE user_id = ? AND ticker = ?", (user_id, ticker))


# --- trades ----------------------------------------------------------------


def insert_trade(
    conn: sqlite3.Connection,
    ticker: str,
    side: str,
    quantity: float,
    price: float,
    user_id: str = "default",
) -> dict:
    trade = {
        "id": str(uuid.uuid4()),
        "ticker": ticker,
        "side": side,
        "quantity": float(quantity),
        "price": float(price),
        "executed_at": now_iso(),
    }
    conn.execute(
        "INSERT INTO trades (id, user_id, ticker, side, quantity, price, executed_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (
            trade["id"],
            user_id,
            trade["ticker"],
            trade["side"],
            trade["quantity"],
            trade["price"],
            trade["executed_at"],
        ),
    )
    return trade


# --- portfolio_snapshots ---------------------------------------------------


def insert_snapshot(conn: sqlite3.Connection, total_value: float, user_id: str = "default") -> None:
    conn.execute(
        "INSERT INTO portfolio_snapshots (id, user_id, total_value, recorded_at) "
        "VALUES (?, ?, ?, ?)",
        (str(uuid.uuid4()), user_id, float(total_value), now_iso()),
    )


def get_snapshots(
    conn: sqlite3.Connection, user_id: str = "default", limit: int | None = None
) -> list[dict]:
    """Return snapshots oldest first. With `limit`, return the most recent `limit` of them."""
    if limit is None:
        rows = conn.execute(
            "SELECT total_value, recorded_at FROM portfolio_snapshots "
            "WHERE user_id = ? ORDER BY recorded_at, rowid",
            (user_id,),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT total_value, recorded_at FROM ("
            "  SELECT total_value, recorded_at, rowid AS rid FROM portfolio_snapshots "
            "  WHERE user_id = ? ORDER BY recorded_at DESC, rowid DESC LIMIT ?"
            ") ORDER BY recorded_at, rid",
            (user_id, max(int(limit), 0)),
        ).fetchall()
    return [{"total_value": float(r["total_value"]), "recorded_at": r["recorded_at"]} for r in rows]


# --- chat_messages ---------------------------------------------------------


def _chat_dict(row: sqlite3.Row) -> dict[str, Any]:
    raw = row["actions"]
    if raw is None:
        actions = None
    else:
        try:
            actions = json.loads(raw)
        except (TypeError, ValueError):
            actions = None
    return {
        "id": row["id"],
        "role": row["role"],
        "content": row["content"],
        "actions": actions,
        "created_at": row["created_at"],
    }


def insert_chat_message(
    conn: sqlite3.Connection,
    role: str,
    content: str,
    actions: dict | None = None,
    user_id: str = "default",
) -> dict:
    msg = {
        "id": str(uuid.uuid4()),
        "role": role,
        "content": content,
        "actions": actions,
        "created_at": now_iso(),
    }
    conn.execute(
        "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (
            msg["id"],
            user_id,
            role,
            content,
            json.dumps(actions) if actions is not None else None,
            msg["created_at"],
        ),
    )
    return msg


def get_recent_chat_messages(
    conn: sqlite3.Connection, limit: int = 20, user_id: str = "default"
) -> list[dict]:
    """Return the most recent `limit` messages, oldest first, with `actions` parsed from JSON."""
    rows = conn.execute(
        "SELECT id, role, content, actions, created_at FROM ("
        "  SELECT id, role, content, actions, created_at, rowid AS rid FROM chat_messages "
        "  WHERE user_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?"
        ") ORDER BY created_at, rid",
        (user_id, max(int(limit), 0)),
    ).fetchall()
    return [_chat_dict(r) for r in rows]
