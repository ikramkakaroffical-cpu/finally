"""Chat orchestration: context -> Claude (structured output) -> execute actions -> store."""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Any

from .mock import mock_response
from .models import ChatResponse
from .prompts import SYSTEM_PROMPT, build_messages, build_portfolio_context

logger = logging.getLogger(__name__)

MODEL = "claude-opus-5-5"
# Opus 5.5 always thinks; "low" effort keeps chat replies fast and cheap
OUTPUT_CONFIG = {"effort": "low"}
# If Claude declines a request, the server retries it on a suitable fallback model
FALLBACK_BETAS = ["server-side-fallback-2026-07-01"]
MAX_TOKENS = 16000
HISTORY_LIMIT = 20

NOT_CONFIGURED_MESSAGE = "AI assistant not configured. Set ANTHROPIC_API_KEY in .env."
REFUSAL_MESSAGE = "Sorry, I can't help with that request."
ERROR_MESSAGE = (
    "Sorry, I couldn't reach the AI assistant just now. Please try again in a moment."
)


# --- Indirection so tests can swap in fakes (app.db / app.portfolio are owned by others) ---

def _db():
    from app import db

    return db


def _portfolio():
    from app import portfolio

    return portfolio


def _get_client():
    from anthropic import Anthropic

    return Anthropic()


# --- Mode detection ---

def is_mock_mode() -> bool:
    return os.environ.get("LLM_MOCK", "").strip().lower() == "true"


def is_configured() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY", "").strip())


# --- Claude call ---

def _call_claude(system_prompt: str, messages: list[dict]) -> ChatResponse | None:
    """Synchronous structured-output call. Returns None on refusal or unparseable output."""
    client = _get_client()
    response = client.beta.messages.parse(
        model=MODEL,
        max_tokens=MAX_TOKENS,
        system=system_prompt,
        messages=messages,
        output_format=ChatResponse,
        output_config=OUTPUT_CONFIG,
        betas=FALLBACK_BETAS,
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        return ChatResponse(message=REFUSAL_MESSAGE)
    parsed = response.parsed_output
    if not isinstance(parsed, ChatResponse):
        logger.warning("LLM returned no parseable output (stop_reason=%s)", response.stop_reason)
        return None
    return parsed


# --- Action execution ---

def _normalize_ticker(ticker: str) -> str:
    return (ticker or "").strip().upper()


def _execute_trades(response: ChatResponse, price_cache, user_id: str) -> list[dict]:
    portfolio = _portfolio()
    results: list[dict] = []
    for trade in response.trades:
        ticker = _normalize_ticker(trade.ticker)
        result: dict[str, Any] = {"ticker": ticker, "side": trade.side, "quantity": trade.quantity}
        try:
            executed = portfolio.execute_trade(
                ticker, trade.side, trade.quantity, price_cache, user_id=user_id
            )
            result["status"] = "executed"
            if isinstance(executed, dict):
                if executed.get("price") is not None:
                    result["price"] = executed["price"]
                if executed.get("quantity") is not None:
                    result["quantity"] = executed["quantity"]
        except portfolio.TradeError as exc:
            result["status"] = "failed"
            result["error"] = getattr(exc, "message", None) or str(exc)
        except Exception:  # never let one action break the chat
            logger.exception("Unexpected error executing LLM trade %s", result)
            result["status"] = "failed"
            result["error"] = "Trade could not be executed"
        results.append(result)
    return results


async def _sync_feed(trades: list[dict], market_source, user_id: str) -> None:
    """After executed trades, let app.portfolio drop tickers that are neither held nor watched."""
    if market_source is None:
        return
    sync = getattr(_portfolio(), "sync_feed_after_trade", None)
    if sync is None:
        return
    for ticker in {t["ticker"] for t in trades if t.get("status") == "executed"}:
        try:
            await sync(ticker, market_source, user_id=user_id)
        except Exception:
            logger.exception("Feed sync failed for %s", ticker)


async def _execute_watchlist_changes(
    response: ChatResponse, market_source, user_id: str
) -> list[dict]:
    portfolio = _portfolio()
    results: list[dict] = []
    for change in response.watchlist_changes:
        ticker = _normalize_ticker(change.ticker)
        result: dict[str, Any] = {"ticker": ticker, "action": change.action}
        try:
            if change.action == "add":
                normalized = await portfolio.add_watchlist_ticker(
                    ticker, market_source, user_id=user_id
                )
            else:
                normalized = await portfolio.remove_watchlist_ticker(
                    ticker, market_source, user_id=user_id
                )
            if isinstance(normalized, str) and normalized:
                result["ticker"] = normalized
            result["status"] = "executed"
        except portfolio.WatchlistError as exc:
            result["status"] = "failed"
            result["error"] = getattr(exc, "message", None) or str(exc)
        except Exception:
            logger.exception("Unexpected error applying LLM watchlist change %s", result)
            result["status"] = "failed"
            result["error"] = "Watchlist change could not be applied"
        results.append(result)
    return results


# --- Public entry point ---

def _build_system_prompt(price_cache, user_id: str) -> str:
    try:
        portfolio = _portfolio().get_portfolio(price_cache, user_id=user_id)
        with _db().get_conn() as conn:
            watchlist = _db().get_watchlist(conn, user_id=user_id)
        context = build_portfolio_context(portfolio, watchlist, price_cache)
    except Exception:
        logger.exception("Failed to build portfolio context")
        context = "## Current portfolio\nPortfolio data is temporarily unavailable."
    return f"{SYSTEM_PROMPT}\n\n{context}"


async def handle_chat(
    user_message: str, price_cache, market_source, user_id: str = "default"
) -> dict:
    """Handle one chat turn and return the stored assistant message dict.

    Shape: {"id", "role": "assistant", "content", "actions", "created_at"} where
    actions = {"trades": [...], "watchlist_changes": [...]}. Never raises for LLM errors.
    """
    db = _db()

    # History is loaded before storing the new message so it isn't duplicated.
    with db.get_conn() as conn:
        history = db.get_recent_chat_messages(conn, limit=HISTORY_LIMIT, user_id=user_id)
        db.insert_chat_message(conn, "user", user_message, None, user_id=user_id)

    response: ChatResponse | None
    if is_mock_mode():
        response = mock_response(user_message)
    elif not is_configured():
        response = ChatResponse(message=NOT_CONFIGURED_MESSAGE)
    else:
        system_prompt = _build_system_prompt(price_cache, user_id)
        messages = build_messages(history, user_message)
        try:
            response = await asyncio.to_thread(_call_claude, system_prompt, messages)
        except Exception:
            logger.exception("Claude API call failed")
            response = None
        if response is None:
            response = ChatResponse(message=ERROR_MESSAGE)

    trades = _execute_trades(response, price_cache, user_id)
    await _sync_feed(trades, market_source, user_id)
    watchlist_changes = await _execute_watchlist_changes(response, market_source, user_id)
    actions = {"trades": trades, "watchlist_changes": watchlist_changes}

    with db.get_conn() as conn:
        stored = db.insert_chat_message(
            conn, "assistant", response.message, actions, user_id=user_id
        )
    return stored
