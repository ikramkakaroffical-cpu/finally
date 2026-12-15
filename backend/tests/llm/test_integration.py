"""handle_chat against the REAL app.db and app.portfolio (temp SQLite file, mock LLM)."""

import pytest

from app import db
from app.llm import handle_chat
from app.llm.models import ChatResponse, TradeInstruction
from app.market import PriceCache

from .conftest import api_result


class FakeMarketSource:
    def __init__(self, tickers):
        self.tickers = list(tickers)

    async def add_ticker(self, t):
        if t not in self.tickers:
            self.tickers.append(t)

    async def remove_ticker(self, t):
        if t in self.tickers:
            self.tickers.remove(t)

    def get_tickers(self):
        return list(self.tickers)


@pytest.fixture
def real_db(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    db.init_db()
    return db


@pytest.fixture
def cache():
    c = PriceCache()
    for t, p in {"AAPL": 190.0, "MSFT": 400.0, "TSLA": 250.0}.items():
        c.update(t, p)
    return c


@pytest.fixture
def source():
    return FakeMarketSource(["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"])


async def test_mock_buy_then_sell_real_db(real_db, cache, source, monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    r1 = await handle_chat("buy please", cache, source)
    assert r1["actions"]["trades"][0]["status"] == "executed"
    with db.get_conn() as conn:
        assert db.get_position(conn, "AAPL")["quantity"] == 1
        assert db.get_cash(conn) == pytest.approx(10000 - 190.0)

    r2 = await handle_chat("now sell", cache, source)
    assert r2["actions"]["trades"][0]["status"] == "executed"
    with db.get_conn() as conn:
        assert db.get_position(conn, "AAPL") is None
        history = db.get_recent_chat_messages(conn, limit=20)
    assert [m["role"] for m in history] == ["user", "assistant", "user", "assistant"]
    assert history[1]["actions"] == r1["actions"]
    assert history[0]["actions"] is None
    assert "AAPL" in source.tickers  # still watched, so feed keeps it


async def test_mock_sell_without_shares_real_db(real_db, cache, source, monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    r = await handle_chat("sell", cache, source)
    t = r["actions"]["trades"][0]
    assert t["status"] == "failed"
    assert t["error"]


async def test_mock_watch_adds_pypl_real_db(real_db, cache, source, monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    r = await handle_chat("watch something", cache, source)
    assert r["actions"]["watchlist_changes"] == [
        {"ticker": "PYPL", "action": "add", "status": "executed"}
    ]
    assert "PYPL" in source.tickers
    r2 = await handle_chat("watch again", cache, source)
    change = r2["actions"]["watchlist_changes"][0]
    assert change["status"] == "failed" and "already" in change["error"]


async def test_llm_trade_insufficient_cash_real_db(real_db, cache, source, monkeypatch,
                                                   install_client):
    monkeypatch.setenv("LLM_MOCK", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    calls = install_client(api_result(ChatResponse(
        message="Buying.", trades=[TradeInstruction(ticker="MSFT", side="buy", quantity=1000)])))
    r = await handle_chat("buy 1000 MSFT", cache, source)
    t = r["actions"]["trades"][0]
    assert t["status"] == "failed" and t["error"]
    # real portfolio context reached the prompt
    assert "Cash: $10,000.00" in calls.calls[0]["system"]
    assert "MSFT | $400.00" in calls.calls[0]["system"]
    with db.get_conn() as conn:
        assert db.get_cash(conn) == pytest.approx(10000.0)


async def test_unwatched_ticker_dropped_from_feed_after_selling(real_db, cache, source,
                                                                 monkeypatch, install_client):
    monkeypatch.setenv("LLM_MOCK", "false")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    with db.get_conn() as conn:
        db.remove_from_watchlist(conn, "TSLA")
    install_client(api_result(ChatResponse(
        message="ok", trades=[TradeInstruction(ticker="TSLA", side="buy", quantity=1)])))
    await handle_chat("buy TSLA", cache, source)
    install_client(api_result(ChatResponse(
        message="ok", trades=[TradeInstruction(ticker="TSLA", side="sell", quantity=1)])))
    await handle_chat("sell TSLA", cache, source)
    assert "TSLA" not in source.tickers
