import pytest

from app import db
from app.market import PriceCache


@pytest.fixture
def db_path(tmp_path, monkeypatch):
    path = str(tmp_path / "test.db")
    monkeypatch.setenv("DB_PATH", path)
    db.init_db()
    return path


@pytest.fixture
def cache():
    c = PriceCache()
    c.update("AAPL", 100.0)
    c.update("GOOGL", 200.0)
    return c


class FakeSource:
    def __init__(self, tickers=None):
        self.tickers = list(tickers or [])
        self.added: list[str] = []
        self.removed: list[str] = []

    async def add_ticker(self, t):
        self.added.append(t)
        if t not in self.tickers:
            self.tickers.append(t)

    async def remove_ticker(self, t):
        self.removed.append(t)
        self.tickers = [x for x in self.tickers if x != t]

    def get_tickers(self):
        return list(self.tickers)


@pytest.fixture
def source():
    return FakeSource(list(db.DEFAULT_TICKERS))
