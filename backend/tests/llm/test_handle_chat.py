"""handle_chat: mock mode, missing key, API call, refusal/errors, action execution, storage."""

import pytest

from app.llm import handle_chat, service
from app.llm.models import ChatResponse, TradeInstruction, WatchlistChange

from .conftest import api_result

# ---------- Mock mode (decision 9) ----------


@pytest.fixture
def mock_env(monkeypatch):
    monkeypatch.setenv("LLM_MOCK", "true")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)


@pytest.mark.parametrize(
    "text,expected_message,trades,changes",
    [
        ("Please BUY some", "Mock: buying 1 share of AAPL.",
         [{"ticker": "AAPL", "side": "buy", "quantity": 1}], []),
        ("sell it", "Mock: selling 1 share of AAPL.",
         [{"ticker": "AAPL", "side": "sell", "quantity": 1}], []),
        ("Watch PYPL", "Mock: adding PYPL to your watchlist.", [],
         [{"ticker": "PYPL", "action": "add"}]),
        ("hello", "Mock: I received your message.", [], []),
        ("buy then sell", "Mock: buying 1 share of AAPL.",
         [{"ticker": "AAPL", "side": "buy", "quantity": 1}], []),  # buy checked first
    ],
)
async def test_mock_rules(mock_env, fake_db, fake_portfolio, price_cache, install_client,
                          text, expected_message, trades, changes):
    calls = install_client(exc=AssertionError("API must not be called in mock mode"))
    fake_portfolio.holdings["AAPL"] = 5
    result = await handle_chat(text, price_cache, None)
    assert result["content"] == expected_message
    assert calls.calls == []
    got_trades = [{k: t[k] for k in ("ticker", "side", "quantity")} for t in result["actions"]["trades"]]
    assert got_trades == trades
    got_changes = [{k: c[k] for k in ("ticker", "action")} for c in result["actions"]["watchlist_changes"]]
    assert got_changes == changes


async def test_mock_buy_executes_trade(mock_env, fake_db, fake_portfolio, price_cache):
    result = await handle_chat("buy", price_cache, None)
    trade = result["actions"]["trades"][0]
    assert trade["status"] == "executed"
    assert trade["price"] == 190.0
    assert fake_portfolio.holdings["AAPL"] == 1


async def test_mock_sell_without_shares_reports_failure(mock_env, fake_db, fake_portfolio, price_cache):
    result = await handle_chat("sell", price_cache, None)
    trade = result["actions"]["trades"][0]
    assert trade["status"] == "failed"
    assert trade["error"] == "Insufficient shares"
    assert result["content"] == "Mock: selling 1 share of AAPL."


# ---------- Missing key (decision 10) ----------


async def test_missing_key(monkeypatch, fake_db, fake_portfolio, price_cache, install_client):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("LLM_MOCK", raising=False)
    calls = install_client(exc=AssertionError("must not call API"))
    result = await handle_chat("buy 10 AAPL", price_cache, None)
    assert result["content"] == "AI assistant not configured. Set ANTHROPIC_API_KEY in .env."
    assert result["actions"] == {"trades": [], "watchlist_changes": []}
    assert calls.calls == []
    assert fake_portfolio.trade_calls == []


async def test_blank_key_counts_as_missing(monkeypatch, fake_db, fake_portfolio, price_cache):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "   ")
    monkeypatch.setenv("LLM_MOCK", "false")
    result = await handle_chat("hi", price_cache, None)
    assert result["content"].startswith("AI assistant not configured")


# ---------- Real call path (client mocked) ----------


async def test_api_call_parameters(live_env, fake_db, fake_portfolio, price_cache, install_client):
    calls = install_client(api_result(ChatResponse(message="Hello!")))
    result = await handle_chat("hi", price_cache, None)
    assert result["role"] == "assistant"
    assert result["content"] == "Hello!"
    kwargs = calls.calls[0]
    assert kwargs["model"] == "claude-opus-5-5"
    assert kwargs["output_format"] is ChatResponse
    assert kwargs["output_config"] == {"effort": "low"}
    assert kwargs["betas"] == ["server-side-fallback-2026-07-01"]
    assert kwargs["fallbacks"] == "default"
    assert "FinAlly, an AI trading assistant" in kwargs["system"]
    assert "Cash: $10,000.00" in kwargs["system"]
    assert "AAPL | $190.00" in kwargs["system"]
    assert kwargs["messages"] == [{"role": "user", "content": "hi"}]
    for forbidden in ("temperature", "top_p", "top_k", "thinking"):
        assert forbidden not in kwargs


async def test_history_sent_and_messages_stored(live_env, fake_db, fake_portfolio, price_cache,
                                                install_client):
    fake_db.insert_chat_message(None, "user", "q1")
    fake_db.insert_chat_message(None, "assistant", "a1", {"trades": [], "watchlist_changes": []})
    calls = install_client(api_result(ChatResponse(message="a2")))
    await handle_chat("q2", price_cache, None)
    sent = calls.calls[0]["messages"]
    assert [m["role"] for m in sent] == ["user", "assistant", "user"]
    assert sent[-1]["content"] == "q2"  # new message not duplicated
    assert [(m["role"], m["content"]) for m in fake_db.messages] == [
        ("user", "q1"), ("assistant", "a1"), ("user", "q2"), ("assistant", "a2"),
    ]
    assert fake_db.messages[2]["actions"] is None


async def test_history_limited_to_20(live_env, fake_db, fake_portfolio, price_cache, install_client):
    for i in range(30):
        fake_db.insert_chat_message(None, "user" if i % 2 == 0 else "assistant", f"m{i}")
    calls = install_client(api_result(ChatResponse(message="ok")))
    await handle_chat("new", price_cache, None)
    sent = calls.calls[0]["messages"]
    # last 20 stored = m10..m29 (starts with user m10), plus the new user message
    assert sent[0]["content"] == "m10"
    assert len(sent) == 21


async def test_trades_and_watchlist_executed(live_env, fake_db, fake_portfolio, price_cache,
                                             install_client):
    fake_portfolio.holdings["MSFT"] = 1
    install_client(api_result(ChatResponse(
        message="Done.",
        trades=[
            TradeInstruction(ticker="aapl", side="buy", quantity=2),
            TradeInstruction(ticker="AAPL", side="buy", quantity=1000),  # insufficient cash
            TradeInstruction(ticker="MSFT", side="sell", quantity=5),    # insufficient shares
            TradeInstruction(ticker="ZZZZ", side="buy", quantity=1),     # no price
        ],
        watchlist_changes=[
            WatchlistChange(ticker="pypl", action="add"),
            WatchlistChange(ticker="AAPL", action="add"),   # already watched
            WatchlistChange(ticker="MSFT", action="remove"),
            WatchlistChange(ticker="NFLX", action="remove"),  # not watched
        ],
    )))
    result = await handle_chat("do it", price_cache, None)
    trades = result["actions"]["trades"]
    assert [t["status"] for t in trades] == ["executed", "failed", "failed", "failed"]
    assert trades[0]["ticker"] == "AAPL" and trades[0]["price"] == 190.0
    assert "error" not in trades[0]
    assert trades[1]["error"] == "Insufficient cash"
    assert trades[2]["error"] == "Insufficient shares"
    assert trades[3]["error"] == "No price available yet for ZZZZ"
    changes = result["actions"]["watchlist_changes"]
    assert [c["status"] for c in changes] == ["executed", "failed", "executed", "failed"]
    assert changes[0]["ticker"] == "PYPL"
    assert "already" in changes[1]["error"]
    assert "not on the watchlist" in changes[3]["error"]
    # stored assistant message carries the actions
    assert fake_db.messages[-1]["actions"] == result["actions"]


async def test_unexpected_action_error_does_not_raise(live_env, fake_db, fake_portfolio,
                                                       price_cache, install_client, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("db exploded")

    monkeypatch.setattr(fake_portfolio, "execute_trade", boom)
    install_client(api_result(ChatResponse(
        message="ok", trades=[TradeInstruction(ticker="AAPL", side="buy", quantity=1)])))
    result = await handle_chat("buy", price_cache, None)
    assert result["actions"]["trades"][0]["status"] == "failed"
    assert result["actions"]["trades"][0]["error"] == "Trade could not be executed"


# ---------- Refusal / malformed / API errors ----------


async def test_refusal(live_env, fake_db, fake_portfolio, price_cache, install_client):
    install_client(api_result(None, stop_reason="refusal"))
    result = await handle_chat("something bad", price_cache, None)
    assert result["content"] == service.REFUSAL_MESSAGE
    assert result["actions"] == {"trades": [], "watchlist_changes": []}


async def test_unparseable_output(live_env, fake_db, fake_portfolio, price_cache, install_client):
    install_client(api_result(None, stop_reason="max_tokens"))
    result = await handle_chat("hi", price_cache, None)
    assert result["content"] == service.ERROR_MESSAGE
    assert result["actions"] == {"trades": [], "watchlist_changes": []}


async def test_api_exception(live_env, fake_db, fake_portfolio, price_cache, install_client):
    install_client(exc=RuntimeError("connection refused"))
    result = await handle_chat("buy AAPL", price_cache, None)
    assert result["content"] == service.ERROR_MESSAGE
    assert result["actions"] == {"trades": [], "watchlist_changes": []}
    assert fake_portfolio.trade_calls == []
    assert [m["role"] for m in fake_db.messages] == ["user", "assistant"]


async def test_context_failure_still_calls_api(live_env, fake_db, fake_portfolio, price_cache,
                                               install_client, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("no db")

    monkeypatch.setattr(fake_portfolio, "get_portfolio", broken)
    calls = install_client(api_result(ChatResponse(message="ok")))
    result = await handle_chat("hi", price_cache, None)
    assert result["content"] == "ok"
    assert "temporarily unavailable" in calls.calls[0]["system"]
