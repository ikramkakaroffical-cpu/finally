"""Schema creation, idempotent init, seed data, path resolution, pragmas."""

import os
import sqlite3

from app import db

EXPECTED_TABLES = {
    "users_profile",
    "watchlist",
    "positions",
    "trades",
    "portfolio_snapshots",
    "chat_messages",
}


def _columns(conn, table):
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}


def test_init_creates_parent_dir_and_file(tmp_path):
    path = tmp_path / "nested" / "deeper" / "f.db"
    db.init_db(str(path))
    assert path.exists()


def test_all_tables_created(conn):
    names = {
        r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }
    assert EXPECTED_TABLES <= names


def test_table_columns(conn):
    assert _columns(conn, "users_profile") == {"id", "cash_balance", "created_at"}
    assert _columns(conn, "watchlist") == {"id", "user_id", "ticker", "added_at"}
    assert _columns(conn, "positions") == {
        "id", "user_id", "ticker", "quantity", "avg_cost", "updated_at"
    }
    assert _columns(conn, "trades") == {
        "id", "user_id", "ticker", "side", "quantity", "price", "executed_at"
    }
    assert _columns(conn, "portfolio_snapshots") == {"id", "user_id", "total_value", "recorded_at"}
    assert _columns(conn, "chat_messages") == {
        "id", "user_id", "role", "content", "actions", "created_at"
    }


def test_users_profile_has_no_user_id(conn):
    assert "user_id" not in _columns(conn, "users_profile")


def test_seed_default_user_and_watchlist(conn):
    assert db.get_cash(conn) == 10000.0
    assert db.get_watchlist(conn) == [
        "AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"
    ]
    assert db.get_watchlist(conn) == db.DEFAULT_TICKERS


def test_seed_user_defaults_to_default_id(conn):
    row = conn.execute("SELECT id, created_at FROM users_profile").fetchall()
    assert len(row) == 1
    assert row[0]["id"] == "default"
    assert row[0]["created_at"]


def test_init_is_idempotent(db_path):
    with db.get_conn(db_path) as c:
        db.set_cash(c, 1234.5)
        db.add_to_watchlist(c, "PYPL")
    db.init_db(db_path)
    db.init_db(db_path)
    with db.get_conn(db_path) as c:
        assert db.get_cash(c) == 1234.5
        wl = db.get_watchlist(c)
        assert len(wl) == 11
        assert wl[-1] == "PYPL"
        assert c.execute("SELECT COUNT(*) FROM users_profile").fetchone()[0] == 1


def test_emptied_watchlist_not_reseeded(db_path):
    with db.get_conn(db_path) as c:
        for t in db.get_watchlist(c):
            db.remove_from_watchlist(c, t)
    db.init_db(db_path)
    with db.get_conn(db_path) as c:
        assert db.get_watchlist(c) == []


def test_init_repairs_missing_tables(db_path):
    with db.get_conn(db_path) as c:
        c.execute("DROP TABLE chat_messages")
    db.init_db(db_path)
    with db.get_conn(db_path) as c:
        assert db.get_recent_chat_messages(c) == []


def test_init_on_existing_empty_file(tmp_path):
    path = tmp_path / "empty.db"
    path.write_bytes(b"")
    db.init_db(str(path))
    with db.get_conn(str(path)) as c:
        assert db.get_cash(c) == 10000.0


def test_wal_mode_enabled(db_path, conn):
    assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"


def test_busy_timeout_set(conn):
    assert conn.execute("PRAGMA busy_timeout").fetchone()[0] >= 1000


def test_row_factory_is_row(conn):
    assert isinstance(conn.execute("SELECT 1 AS x").fetchone(), sqlite3.Row)


def test_get_db_path_default(monkeypatch):
    monkeypatch.delenv("DB_PATH", raising=False)
    path = db.get_db_path()
    assert path == db.DEFAULT_DB_PATH
    assert path.replace("\\", "/").endswith("/db/finally.db")


def test_get_db_path_from_env(monkeypatch, tmp_path):
    target = str(tmp_path / "env.db")
    monkeypatch.setenv("DB_PATH", target)
    assert db.get_db_path() == target
    assert db.DB_PATH == target


def test_empty_env_falls_back_to_default(monkeypatch):
    monkeypatch.setenv("DB_PATH", "  ")
    assert db.get_db_path() == db.DEFAULT_DB_PATH


def test_functions_use_env_path_when_no_path_given(monkeypatch, tmp_path):
    target = tmp_path / "viaenv" / "f.db"
    monkeypatch.setenv("DB_PATH", str(target))
    db.init_db()
    assert os.path.exists(target)
    with db.get_conn() as c:
        assert db.get_cash(c) == 10000.0
    with db.transaction() as c:
        db.set_cash(c, 1.0)
    with db.get_conn() as c:
        assert db.get_cash(c) == 1.0
