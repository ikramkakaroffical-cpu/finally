"""LLM chat integration for FinAlly (Claude Opus 5.5 with structured outputs)."""

from .models import ChatResponse, TradeInstruction, WatchlistChange
from .service import handle_chat

__all__ = ["ChatResponse", "TradeInstruction", "WatchlistChange", "handle_chat"]
