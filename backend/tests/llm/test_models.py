"""Structured output schema parsing."""

import pytest
from pydantic import ValidationError

from app.llm.models import ChatResponse


def test_message_only():
    r = ChatResponse.model_validate({"message": "hi"})
    assert r.message == "hi"
    assert r.trades == []
    assert r.watchlist_changes == []


def test_trades_only():
    r = ChatResponse.model_validate(
        {"message": "ok", "trades": [{"ticker": "AAPL", "side": "buy", "quantity": 10}]}
    )
    assert r.trades[0].ticker == "AAPL"
    assert r.trades[0].side == "buy"
    assert r.trades[0].quantity == 10.0


def test_watchlist_only():
    r = ChatResponse.model_validate(
        {"message": "ok", "watchlist_changes": [{"ticker": "PYPL", "action": "add"}]}
    )
    assert r.watchlist_changes[0].action == "add"


def test_full_shape_with_fractional_quantity():
    r = ChatResponse.model_validate_json(
        '{"message": "done", "trades": [{"ticker": "TSLA", "side": "sell", "quantity": 0.5}],'
        ' "watchlist_changes": [{"ticker": "NFLX", "action": "remove"}]}'
    )
    assert r.trades[0].quantity == 0.5
    assert r.watchlist_changes[0].ticker == "NFLX"


def test_empty_arrays():
    r = ChatResponse.model_validate({"message": "x", "trades": [], "watchlist_changes": []})
    assert r.trades == [] and r.watchlist_changes == []


@pytest.mark.parametrize(
    "payload",
    [
        {},  # missing message
        {"message": "x", "trades": [{"ticker": "AAPL", "side": "hold", "quantity": 1}]},
        {"message": "x", "trades": [{"ticker": "AAPL", "side": "buy"}]},
        {"message": "x", "watchlist_changes": [{"ticker": "AAPL", "action": "delete"}]},
        {"message": "x", "trades": "AAPL"},
    ],
)
def test_malformed_rejected(payload):
    with pytest.raises(ValidationError):
        ChatResponse.model_validate(payload)
