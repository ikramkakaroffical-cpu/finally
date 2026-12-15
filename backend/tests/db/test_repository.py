"""Every repository function, UNIQUE constraints and user_id isolation."""

import sqlite3
import uuid
from datetime import datetime

import pytest

from app import db


def _is_iso_utc(s: str) -> bool:
    dt = datetime.fromisoformat(s)
    return dt.utcoffset() is not None and dt.utcoffset().total_seconds() == 0


def _is_uuid(s: str) -> bool:
    return str(uuid.UUID(s)) == s


# --- cash -------------------------------------------------------------------


class TestCash:
    def test_get_cash_default(self, conn):
        assert db.get_cash(conn) == 10000.0
        assert isinstance(db.get_cash(conn), float)

    def test_set_cash(self, conn):
        db.set_cash(conn, 2500.25)
        assert db.get_cash(conn) == 2500.25

    def test_get_cash_unknown_user_raises(self, conn):
        with pytest.raises(LookupError):
            db.get_cash(conn, user_id="nobody")

    def test_set_cash_creates_unknown_user(self, conn):
        db.set_cash(conn, 50.0, user_id="alice")
        assert db.get_cash(conn, user_id="alice") == 50.0
        assert db.get_cash(conn) == 10000.0


# --- watchlist --------------------------------------------------------------


class TestWatchlist:
    def test_add_returns_true_and_appends(self, conn):
        assert db.add_to_watchlist(conn, "PYPL") is True
        assert db.get_watchlist(conn)[-1] == "PYPL"

    def test_add_duplicate_returns_false(self, conn):
        assert db.add_to_watchlist(conn, "AAPL") is False
        assert db.get_watchlist(conn).count("AAPL") == 1

    def test_remove_returns_true(self, conn):
        assert db.remove_from_watchlist(conn, "TSLA") is True
        assert "TSLA" not in db.get_watchlist(conn)

    def test_remove_missing_returns_false(self, conn):
        assert db.remove_from_watchlist(conn, "ZZZZ") is False

    def test_order_by_added_at(self, conn):
        for t in ["ZM", "AMD", "PYPL"]:
            db.add_to_watchlist(conn, t)
        assert db.get_watchlist(conn)[-3:] == ["ZM", "AMD", "PYPL"]

    def test_readd_after_remove_goes_to_end(self, conn):
        db.remove_from_watchlist(conn, "AAPL")
        db.add_to_watchlist(conn, "AAPL")
        assert db.get_watchlist(conn)[-1] == "AAPL"

    def test_user_isolation(self, conn):
        assert db.get_watchlist(conn, user_id="bob") == []
        assert db.add_to_watchlist(conn, "AAPL", user_id="bob") is True
        assert db.get_watchlist(conn, user_id="bob") == ["AAPL"]
        assert db.remove_from_watchlist(conn, "AAPL", user_id="bob") is True
        assert "AAPL" in db.get_watchlist(conn)

    def test_unique_constraint_enforced(self, conn):
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO watchlist (id, user_id, ticker, added_at) VALUES (?, ?, ?, ?)",
                (str(uuid.uuid4()), "default", "AAPL", "2026-01-01T00:00:00+00:00"),
            )

    def test_row_has_uuid_and_timestamp(self, conn):
        row = conn.execute("SELECT id, user_id, added_at FROM watchlist LIMIT 1").fetchone()
        assert _is_uuid(row["id"])
        assert row["user_id"] == "default"
        assert _is_iso_utc(row["added_at"])


# --- positions --------------------------------------------------------------


class TestPositions:
    def test_empty(self, conn):
        assert db.get_positions(conn) == []
        assert db.get_position(conn, "AAPL") is None

    def test_insert_then_get(self, conn):
        db.upsert_position(conn, "AAPL", 10, 190.5)
        p = db.get_position(conn, "AAPL")
        assert p["ticker"] == "AAPL"
        assert p["quantity"] == 10.0
        assert p["avg_cost"] == 190.5
        assert _is_iso_utc(p["updated_at"])
        assert set(p) == {"ticker", "quantity", "avg_cost", "updated_at"}

    def test_upsert_updates_existing_row(self, conn):
        db.upsert_position(conn, "AAPL", 10, 100.0)
        first_id = conn.execute("SELECT id FROM positions").fetchone()["id"]
        db.upsert_position(conn, "AAPL", 15.5, 120.0)
        rows = conn.execute("SELECT id, quantity, avg_cost FROM positions").fetchall()
        assert len(rows) == 1
        assert rows[0]["id"] == first_id
        assert rows[0]["quantity"] == 15.5
        assert rows[0]["avg_cost"] == 120.0

    def test_fractional_quantity(self, conn):
        db.upsert_position(conn, "NVDA", 0.1234, 800.0)
        assert db.get_position(conn, "NVDA")["quantity"] == pytest.approx(0.1234)

    def test_get_positions_list(self, conn):
        db.upsert_position(conn, "MSFT", 1, 400.0)
        db.upsert_position(conn, "AAPL", 2, 190.0)
        tickers = [p["ticker"] for p in db.get_positions(conn)]
        assert sorted(tickers) == ["AAPL", "MSFT"]

    def test_delete(self, conn):
        db.upsert_position(conn, "AAPL", 2, 190.0)
        db.delete_position(conn, "AAPL")
        assert db.get_position(conn, "AAPL") is None

    def test_delete_missing_is_noop(self, conn):
        db.delete_position(conn, "ZZZZ")

    def test_user_isolation(self, conn):
        db.upsert_position(conn, "AAPL", 1, 1.0, user_id="bob")
        assert db.get_positions(conn) == []
        assert db.get_position(conn, "AAPL", user_id="bob")["quantity"] == 1.0
        db.delete_position(conn, "AAPL")  # default user: no effect on bob
        assert db.get_position(conn, "AAPL", user_id="bob") is not None

    def test_unique_constraint_enforced(self, conn):
        db.upsert_position(conn, "AAPL", 1, 1.0)
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO positions (id, user_id, ticker, quantity, avg_cost, updated_at) "
                "VALUES (?, 'default', 'AAPL', 1, 1, 'x')",
                (str(uuid.uuid4()),),
            )


# --- trades -----------------------------------------------------------------


class TestTrades:
    def test_insert_returns_dict(self, conn):
        t = db.insert_trade(conn, "AAPL", "buy", 3, 191.25)
        assert set(t) == {"id", "ticker", "side", "quantity", "price", "executed_at"}
        assert _is_uuid(t["id"])
        assert t["ticker"] == "AAPL"
        assert t["side"] == "buy"
        assert t["quantity"] == 3.0
        assert t["price"] == 191.25
        assert _is_iso_utc(t["executed_at"])

    def test_insert_persists(self, conn):
        t = db.insert_trade(conn, "TSLA", "sell", 1.5, 250.0, user_id="bob")
        row = conn.execute("SELECT * FROM trades WHERE id = ?", (t["id"],)).fetchone()
        assert row["user_id"] == "bob"
        assert row["side"] == "sell"
        assert row["quantity"] == 1.5

    def test_invalid_side_rejected(self, conn):
        with pytest.raises(sqlite3.IntegrityError):
            db.insert_trade(conn, "AAPL", "short", 1, 1.0)

    def test_append_only_multiple(self, conn):
        db.insert_trade(conn, "AAPL", "buy", 1, 1.0)
        db.insert_trade(conn, "AAPL", "buy", 1, 1.0)
        assert conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 2


# --- snapshots --------------------------------------------------------------


class TestSnapshots:
    def test_empty(self, conn):
        assert db.get_snapshots(conn) == []

    def test_insert_and_get_oldest_first(self, conn):
        for v in [10000.0, 10100.0, 9950.5]:
            db.insert_snapshot(conn, v)
        snaps = db.get_snapshots(conn)
        assert [s["total_value"] for s in snaps] == [10000.0, 10100.0, 9950.5]
        assert set(snaps[0]) == {"total_value", "recorded_at"}
        assert all(_is_iso_utc(s["recorded_at"]) for s in snaps)
        times = [s["recorded_at"] for s in snaps]
        assert times == sorted(times)

    def test_limit_returns_most_recent_oldest_first(self, conn):
        for v in range(1, 6):
            db.insert_snapshot(conn, float(v))
        assert [s["total_value"] for s in db.get_snapshots(conn, limit=2)] == [4.0, 5.0]

    def test_limit_larger_than_count(self, conn):
        db.insert_snapshot(conn, 1.0)
        assert len(db.get_snapshots(conn, limit=100)) == 1

    def test_limit_zero(self, conn):
        db.insert_snapshot(conn, 1.0)
        assert db.get_snapshots(conn, limit=0) == []

    def test_user_isolation(self, conn):
        db.insert_snapshot(conn, 1.0, user_id="bob")
        assert db.get_snapshots(conn) == []
        assert len(db.get_snapshots(conn, user_id="bob")) == 1


# --- chat -------------------------------------------------------------------


class TestChat:
    def test_insert_user_message(self, conn):
        m = db.insert_chat_message(conn, "user", "hello")
        assert set(m) == {"id", "role", "content", "actions", "created_at"}
        assert _is_uuid(m["id"])
        assert m["role"] == "user"
        assert m["content"] == "hello"
        assert m["actions"] is None
        assert _is_iso_utc(m["created_at"])
        stored = conn.execute("SELECT actions FROM chat_messages").fetchone()["actions"]
        assert stored is None

    def test_actions_round_trip(self, conn):
        actions = {
            "trades": [
                {"ticker": "AAPL", "side": "buy", "quantity": 1, "status": "executed", "price": 190.0}
            ],
            "watchlist_changes": [
                {"ticker": "PYPL", "action": "add", "status": "failed", "error": "x"}
            ],
        }
        m = db.insert_chat_message(conn, "assistant", "done", actions=actions)
        assert m["actions"] == actions
        [got] = db.get_recent_chat_messages(conn)
        assert got["actions"] == actions
        assert got["id"] == m["id"]
        assert got["created_at"] == m["created_at"]

    def test_empty_actions_dict_preserved(self, conn):
        db.insert_chat_message(conn, "assistant", "hi", actions={"trades": [], "watchlist_changes": []})
        [got] = db.get_recent_chat_messages(conn)
        assert got["actions"] == {"trades": [], "watchlist_changes": []}

    def test_recent_oldest_first(self, conn):
        for i in range(5):
            db.insert_chat_message(conn, "user" if i % 2 == 0 else "assistant", f"m{i}")
        msgs = db.get_recent_chat_messages(conn)
        assert [m["content"] for m in msgs] == ["m0", "m1", "m2", "m3", "m4"]

    def test_recent_limit_keeps_newest(self, conn):
        for i in range(25):
            db.insert_chat_message(conn, "user", f"m{i}")
        msgs = db.get_recent_chat_messages(conn)
        assert len(msgs) == 20
        assert msgs[0]["content"] == "m5"
        assert msgs[-1]["content"] == "m24"
        assert [m["content"] for m in db.get_recent_chat_messages(conn, limit=3)] == [
            "m22", "m23", "m24"
        ]

    def test_invalid_role_rejected(self, conn):
        with pytest.raises(sqlite3.IntegrityError):
            db.insert_chat_message(conn, "system", "nope")

    def test_malformed_actions_json_returns_none(self, conn):
        conn.execute(
            "INSERT INTO chat_messages (id, user_id, role, content, actions, created_at) "
            "VALUES (?, 'default', 'assistant', 'x', '{not json', '2026-01-01T00:00:00+00:00')",
            (str(uuid.uuid4()),),
        )
        [got] = db.get_recent_chat_messages(conn)
        assert got["actions"] is None

    def test_user_isolation(self, conn):
        db.insert_chat_message(conn, "user", "bob says hi", user_id="bob")
        assert db.get_recent_chat_messages(conn) == []
        assert len(db.get_recent_chat_messages(conn, user_id="bob")) == 1


def test_repository_functions_do_not_commit(db_path):
    """Writes inside a transaction that is rolled back must leave no trace."""
    with pytest.raises(RuntimeError):
        with db.transaction(db_path) as c:
            db.add_to_watchlist(c, "PYPL")
            db.remove_from_watchlist(c, "AAPL")
            db.upsert_position(c, "AAPL", 1, 1.0)
            db.insert_snapshot(c, 1.0)
            db.insert_chat_message(c, "user", "x")
            raise RuntimeError
    with db.get_conn(db_path) as c:
        assert db.get_watchlist(c) == db.DEFAULT_TICKERS
        assert db.get_positions(c) == []
        assert db.get_snapshots(c) == []
        assert db.get_recent_chat_messages(c) == []
