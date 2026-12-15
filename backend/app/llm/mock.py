"""Deterministic mock LLM responses (TEAM_BRIEF decision 9)."""

from __future__ import annotations

from .models import ChatResponse, TradeInstruction, WatchlistChange


def mock_response(user_message: str) -> ChatResponse:
    """Return the fixed mock reply for a user message. Rules are checked in order."""
    text = user_message.lower()
    if "buy" in text:
        return ChatResponse(
            message="Mock: buying 1 share of AAPL.",
            trades=[TradeInstruction(ticker="AAPL", side="buy", quantity=1)],
        )
    if "sell" in text:
        return ChatResponse(
            message="Mock: selling 1 share of AAPL.",
            trades=[TradeInstruction(ticker="AAPL", side="sell", quantity=1)],
        )
    if "watch" in text:
        return ChatResponse(
            message="Mock: adding PYPL to your watchlist.",
            watchlist_changes=[WatchlistChange(ticker="PYPL", action="add")],
        )
    return ChatResponse(message="Mock: I received your message.")
