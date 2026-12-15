"""History ordering and portfolio context."""

from app.llm.prompts import SYSTEM_PROMPT, build_messages, build_portfolio_context
from app.market import PriceCache


def _roles(msgs):
    return [m["role"] for m in msgs]


def test_empty_history():
    msgs = build_messages([], "hello")
    assert msgs == [{"role": "user", "content": "hello"}]


def test_alternating_history_kept_in_order():
    history = [
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "a1", "actions": None},
        {"role": "user", "content": "q2"},
        {"role": "assistant", "content": "a2", "actions": None},
    ]
    msgs = build_messages(history, "q3")
    assert _roles(msgs) == ["user", "assistant", "user", "assistant", "user"]
    assert [m["content"] for m in msgs] == ["q1", "a1", "q2", "a2", "q3"]


def test_leading_assistant_dropped():
    history = [
        {"role": "assistant", "content": "orphan"},
        {"role": "user", "content": "q1"},
        {"role": "assistant", "content": "a1"},
    ]
    msgs = build_messages(history, "q2")
    assert msgs[0] == {"role": "user", "content": "q1"}
    assert _roles(msgs) == ["user", "assistant", "user"]


def test_consecutive_same_role_merged_and_ends_on_user():
    history = [
        {"role": "user", "content": "q1"},
        {"role": "user", "content": "q1b"},  # e.g. a failed turn left no assistant reply
    ]
    msgs = build_messages(history, "q2")
    assert _roles(msgs) == ["user"]
    assert "q1" in msgs[0]["content"] and "q2" in msgs[0]["content"]


def test_never_ends_on_assistant():
    history = [{"role": "user", "content": "q1"}, {"role": "assistant", "content": "a1"}]
    msgs = build_messages(history, "q2")
    assert msgs[-1]["role"] == "user"
    for a, b in zip(msgs, msgs[1:]):
        assert a["role"] != b["role"]


def test_assistant_actions_summarized():
    history = [
        {"role": "user", "content": "buy"},
        {
            "role": "assistant",
            "content": "Buying.",
            "actions": {
                "trades": [
                    {"ticker": "AAPL", "side": "buy", "quantity": 1, "status": "failed",
                     "error": "Insufficient cash"}
                ],
                "watchlist_changes": [{"ticker": "PYPL", "action": "add", "status": "executed"}],
            },
        },
    ]
    msgs = build_messages(history, "why?")
    assert "Insufficient cash" in msgs[1]["content"]
    assert "watchlist add PYPL: executed" in msgs[1]["content"]


def test_system_prompt_identity():
    assert "FinAlly, an AI trading assistant" in SYSTEM_PROMPT


def test_portfolio_context():
    cache = PriceCache()
    cache.update("AAPL", 190.0)
    portfolio = {
        "cash_balance": 5000.0,
        "positions_value": 1900.0,
        "total_value": 6900.0,
        "unrealized_pnl": 100.0,
        "positions": [
            {"ticker": "AAPL", "quantity": 10, "avg_cost": 180.0, "current_price": 190.0,
             "market_value": 1900.0, "unrealized_pnl": 100.0, "pnl_percent": 5.56, "weight": 1.0}
        ],
    }
    text = build_portfolio_context(portfolio, ["AAPL", "ZZZZ"], cache)
    assert "Cash: $5,000.00" in text
    assert "Total value: $6,900.00" in text
    assert "AAPL | 10.0000 | $180.00 | $190.00" in text
    assert "100.0%" in text
    assert "ZZZZ | no price yet" in text
