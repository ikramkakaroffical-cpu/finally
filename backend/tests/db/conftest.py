"""Fixtures for database tests: a fresh, initialized SQLite file per test."""

import pytest

from app import db


@pytest.fixture
def db_path(tmp_path):
    path = str(tmp_path / "data" / "test.db")
    db.init_db(path)
    return path


@pytest.fixture
def conn(db_path):
    with db.get_conn(db_path) as c:
        yield c
