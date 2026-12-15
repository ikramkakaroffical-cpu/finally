"""get_conn autocommit and transaction() commit/rollback/locking behaviour."""

import sqlite3
import threading

import pytest

from app import db


def test_get_conn_autocommits(db_path):
    with db.get_conn(db_path) as c:
        db.set_cash(c, 42.0)
    with db.get_conn(db_path) as c:
        assert db.get_cash(c) == 42.0


def test_transaction_commits(db_path):
    with db.transaction(db_path) as c:
        db.set_cash(c, 500.0)
        db.upsert_position(c, "AAPL", 2, 100.0)
        db.insert_trade(c, "AAPL", "buy", 2, 100.0)
    with db.get_conn(db_path) as c:
        assert db.get_cash(c) == 500.0
        assert db.get_position(c, "AAPL")["quantity"] == 2
        assert c.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 1


def test_transaction_rolls_back_on_exception(db_path):
    with pytest.raises(RuntimeError):
        with db.transaction(db_path) as c:
            db.set_cash(c, 1.0)
            db.upsert_position(c, "AAPL", 5, 10.0)
            db.insert_trade(c, "AAPL", "buy", 5, 10.0)
            raise RuntimeError("boom")
    with db.get_conn(db_path) as c:
        assert db.get_cash(c) == 10000.0
        assert db.get_position(c, "AAPL") is None
        assert c.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0


def test_transaction_rolls_back_on_sql_error(db_path):
    with pytest.raises(sqlite3.IntegrityError):
        with db.transaction(db_path) as c:
            db.set_cash(c, 1.0)
            db.insert_trade(c, "AAPL", "hold", 1, 1.0)  # violates CHECK on side
    with db.get_conn(db_path) as c:
        assert db.get_cash(c) == 10000.0


def test_transaction_uses_begin_immediate(db_path):
    """While a transaction is open, another writer cannot even start BEGIN IMMEDIATE."""
    with db.transaction(db_path) as c:
        assert c.in_transaction
        other = sqlite3.connect(db_path, timeout=0, isolation_level=None)
        try:
            with pytest.raises(sqlite3.OperationalError):
                other.execute("BEGIN IMMEDIATE")
        finally:
            other.close()


def test_uncommitted_changes_invisible_to_readers(db_path):
    with db.transaction(db_path) as c:
        db.set_cash(c, 7.0)
        with db.get_conn(db_path) as reader:
            assert db.get_cash(reader) == 10000.0  # WAL: readers see last commit
    with db.get_conn(db_path) as reader:
        assert db.get_cash(reader) == 7.0


def test_concurrent_transactions_serialize(db_path):
    """Read-modify-write in parallel threads must not lose updates."""
    n_threads, n_iters = 4, 25

    def worker():
        for _ in range(n_iters):
            with db.transaction(db_path) as c:
                db.set_cash(c, db.get_cash(c) - 1.0)

    threads = [threading.Thread(target=worker) for _ in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    with db.get_conn(db_path) as c:
        assert db.get_cash(c) == 10000.0 - n_threads * n_iters


def test_connection_closed_after_context(db_path):
    with db.get_conn(db_path) as c:
        pass
    with pytest.raises(sqlite3.ProgrammingError):
        c.execute("SELECT 1")
    with db.transaction(db_path) as t:
        pass
    with pytest.raises(sqlite3.ProgrammingError):
        t.execute("SELECT 1")
