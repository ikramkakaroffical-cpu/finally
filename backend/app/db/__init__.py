"""FinAlly database layer (plain sqlite3). See planning/TEAM_BRIEF.md section 4."""

from app.db.connection import (
    DEFAULT_DB_PATH,
    get_conn,
    get_db_path,
    init_db,
    transaction,
)
from app.db.repository import (
    add_to_watchlist,
    delete_position,
    get_cash,
    get_position,
    get_positions,
    get_recent_chat_messages,
    get_snapshots,
    get_watchlist,
    insert_chat_message,
    insert_snapshot,
    insert_trade,
    remove_from_watchlist,
    set_cash,
    upsert_position,
)
from app.db.seed import DEFAULT_CASH, DEFAULT_TICKERS, DEFAULT_USER_ID


def __getattr__(name: str):
    # `app.db.DB_PATH` is resolved from the env var at access time.
    if name == "DB_PATH":
        return get_db_path()
    raise AttributeError(f"module 'app.db' has no attribute {name!r}")


__all__ = [
    "DB_PATH",
    "DEFAULT_CASH",
    "DEFAULT_DB_PATH",
    "DEFAULT_TICKERS",
    "DEFAULT_USER_ID",
    "add_to_watchlist",
    "delete_position",
    "get_cash",
    "get_conn",
    "get_db_path",
    "get_position",
    "get_positions",
    "get_recent_chat_messages",
    "get_snapshots",
    "get_watchlist",
    "init_db",
    "insert_chat_message",
    "insert_snapshot",
    "insert_trade",
    "remove_from_watchlist",
    "set_cash",
    "transaction",
    "upsert_position",
]
