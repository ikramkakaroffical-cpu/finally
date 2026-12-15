"""Fakes for app.db, app.portfolio and the Anthropic client used by the LLM tests."""

from __future__ import annotations

import itertools
from contextlib import contextmanager
from types import SimpleNamespace

import pytest

from app.llm import service
from app.market import PriceCache


class FakeTradeError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class FakeWatchlistError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class FakeDB:
    def __init__(self):
        self.messages: list[dict] = []
        self.watchlist = ["AAPL", "MSFT"]
        self._ids = itertools.count(1)

    @contextmanager
    def get_conn(self, path=None):
        yield object()

    def get_watchlist(self, conn, user_id="default"):
        return list(self.watchlist)

    def insert_chat_message(self, conn, role, content, actions=None, user_id="default"):
        row = {
            "id": f"id-{next(self._ids)}",
            "role": role,
            "content": content,
            "actions": actions,
            "created_at": "2026-12-15T00:00:00Z",
        }
        self.messages.append(row)
        return row

    def get_recent_chat_messages(self, conn, limit=20, user_id="default"):
        return [dict(m) for m in self.messages[-limit:]]


class FakePortfolio:
    TradeError = FakeTradeError
    WatchlistError = FakeWatchlistError

    def __init__(self):
        self.cash = 10000.0
        self.holdings: dict[str, float] = {}
        self.trade_calls: list[tuple] = []
        self.watch_calls: list[tuple] = []
        self.watchlist: set[str] = {"AAPL", "MSFT"}

    def execute_trade(self, ticker, side, quantity, price_cache, user_id="default"):
        self.trade_calls.append((ticker, side, quantity))
        price = price_cache.get_price(ticker)
        if price is None:
            raise FakeTradeError("NO_PRICE", f"No price available yet for {ticker}")
        if side == "buy":
            if price * quantity > self.cash:
                raise FakeTradeError("INSUFFICIENT_CASH", "Insufficient cash")
            self.cash -= price * quantity
            self.holdings[ticker] = self.holdings.get(ticker, 0) + quantity
        else:
            if self.holdings.get(ticker, 0) < quantity:
                raise FakeTradeError("INSUFFICIENT_SHARES", "Insufficient shares")
            self.cash += price * quantity
            self.holdings[ticker] -= quantity
        return {"id": "t1", "ticker": ticker, "side": side, "quantity": quantity, "price": price}

    def get_portfolio(self, price_cache, user_id="default"):
        return {
            "cash_balance": self.cash,
            "positions_value": 0.0,
            "total_value": self.cash,
            "unrealized_pnl": 0.0,
            "positions": [],
        }

    async def add_watchlist_ticker(self, ticker, market_source, user_id="default"):
        self.watch_calls.append(("add", ticker))
        if ticker in self.watchlist:
            raise FakeWatchlistError("ALREADY_WATCHED", f"{ticker} is already on the watchlist")
        self.watchlist.add(ticker)
        return ticker

    async def remove_watchlist_ticker(self, ticker, market_source, user_id="default"):
        self.watch_calls.append(("remove", ticker))
        if ticker not in self.watchlist:
            raise FakeWatchlistError("NOT_WATCHED", f"{ticker} is not on the watchlist")
        self.watchlist.discard(ticker)
        return ticker


class FakeMessages:
    def __init__(self, result=None, exc: Exception | None = None):
        self.result = result
        self.exc = exc
        self.calls: list[dict] = []

    def parse(self, **kwargs):
        self.calls.append(kwargs)
        if self.exc:
            raise self.exc
        return self.result


def make_client(result=None, exc=None):
    messages = FakeMessages(result, exc)
    return SimpleNamespace(beta=SimpleNamespace(messages=messages)), messages


def api_result(parsed=None, stop_reason="end_turn"):
    return SimpleNamespace(stop_reason=stop_reason, parsed_output=parsed)


@pytest.fixture
def fake_db(monkeypatch):
    db = FakeDB()
    monkeypatch.setattr(service, "_db", lambda: db)
    return db


@pytest.fixture
def fake_portfolio(monkeypatch):
    p = FakePortfolio()
    monkeypatch.setattr(service, "_portfolio", lambda: p)
    return p


@pytest.fixture
def price_cache():
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    cache.update("MSFT", 400.0)
    return cache


@pytest.fixture
def live_env(monkeypatch):
    """Real-API mode: key set, mock off."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setenv("LLM_MOCK", "false")


@pytest.fixture
def install_client(monkeypatch):
    def _install(result=None, exc=None):
        client, messages = make_client(result, exc)
        monkeypatch.setattr(service, "_get_client", lambda: client)
        return messages

    return _install
