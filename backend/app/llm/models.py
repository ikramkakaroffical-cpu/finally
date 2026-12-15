"""Pydantic models for the LLM structured output (PLAN.md §9)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class TradeInstruction(BaseModel):
    """A market order the assistant wants to execute."""

    ticker: str = Field(description="Ticker symbol, 1-5 uppercase letters, e.g. AAPL")
    side: Literal["buy", "sell"]
    quantity: float = Field(description="Number of shares, greater than 0 (fractions allowed)")


class WatchlistChange(BaseModel):
    """A watchlist modification the assistant wants to make."""

    ticker: str = Field(description="Ticker symbol, 1-5 uppercase letters, e.g. PYPL")
    action: Literal["add", "remove"]


class ChatResponse(BaseModel):
    """The complete structured response from the assistant."""

    message: str = Field(description="Conversational reply shown to the user")
    trades: list[TradeInstruction] = Field(
        default_factory=list, description="Trades to execute now; empty if none"
    )
    watchlist_changes: list[WatchlistChange] = Field(
        default_factory=list, description="Watchlist changes to make now; empty if none"
    )
