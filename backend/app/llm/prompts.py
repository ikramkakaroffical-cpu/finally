"""System prompt, portfolio context and conversation history building."""

from __future__ import annotations

from typing import Any

SYSTEM_PROMPT = """You are FinAlly, an AI trading assistant inside a simulated trading workstation.
The user trades a virtual portfolio with fake money; market orders fill instantly at the current price.

Your job:
- Analyze the user's portfolio composition, risk concentration and P&L.
- Suggest trades with brief, data-driven reasoning.
- Execute trades when the user asks for them or agrees to your suggestion, by listing them in "trades".
- Manage the watchlist proactively by listing changes in "watchlist_changes".
- Be concise and data-driven. Use numbers from the portfolio context below.

Rules:
- Only include a trade if the user asked for it or clearly agreed. Never invent trades.
- Buys need enough cash at the current price; sells need enough shares held. Check the context first.
- Tickers are 1-5 uppercase letters. Quantities must be greater than 0.
- Leave "trades" and "watchlist_changes" empty when no action is needed.
- Your "message" is shown to the user. Describe actions as requested; the app reports whether each succeeded.
- Always respond with valid JSON matching the required schema."""


def _fmt_money(value: Any) -> str:
    try:
        return f"${float(value):,.2f}"
    except (TypeError, ValueError):
        return "n/a"


def _fmt_num(value: Any, digits: int = 2) -> str:
    try:
        return f"{float(value):,.{digits}f}"
    except (TypeError, ValueError):
        return "n/a"


def build_portfolio_context(portfolio: dict, watchlist: list[str], price_cache) -> str:
    """Render the user's current portfolio and watchlist as plain text for the prompt."""
    lines = ["## Current portfolio"]
    lines.append(f"Cash: {_fmt_money(portfolio.get('cash_balance'))}")
    lines.append(f"Positions value: {_fmt_money(portfolio.get('positions_value'))}")
    lines.append(f"Total value: {_fmt_money(portfolio.get('total_value'))}")
    lines.append(f"Unrealized P&L: {_fmt_money(portfolio.get('unrealized_pnl'))}")

    positions = portfolio.get("positions") or []
    if positions:
        lines.append("")
        lines.append("Positions (ticker | qty | avg cost | price | value | P&L | P&L % | weight):")
        for p in positions:
            weight = p.get("weight")
            weight_pct = _fmt_num(float(weight) * 100, 1) + "%" if weight is not None else "n/a"
            lines.append(
                f"- {p.get('ticker')} | {_fmt_num(p.get('quantity'), 4)} | "
                f"{_fmt_money(p.get('avg_cost'))} | {_fmt_money(p.get('current_price'))} | "
                f"{_fmt_money(p.get('market_value'))} | {_fmt_money(p.get('unrealized_pnl'))} | "
                f"{_fmt_num(p.get('pnl_percent'))}% | {weight_pct}"
            )
    else:
        lines.append("No open positions.")

    lines.append("")
    lines.append("## Watchlist (ticker | price | direction of last tick)")
    if watchlist:
        for ticker in watchlist:
            update = price_cache.get(ticker) if price_cache is not None else None
            if update is None:
                lines.append(f"- {ticker} | no price yet")
            else:
                lines.append(f"- {ticker} | {_fmt_money(update.price)} | {update.direction}")
    else:
        lines.append("Watchlist is empty.")
    return "\n".join(lines)


def _summarize_actions(actions: dict | None) -> str:
    """Short text note of the actions an assistant message carried, for history."""
    if not actions:
        return ""
    parts = []
    for t in actions.get("trades") or []:
        status = t.get("status", "unknown")
        note = f"{t.get('side')} {t.get('quantity')} {t.get('ticker')}: {status}"
        if t.get("error"):
            note += f" ({t['error']})"
        parts.append(note)
    for w in actions.get("watchlist_changes") or []:
        status = w.get("status", "unknown")
        note = f"watchlist {w.get('action')} {w.get('ticker')}: {status}"
        if w.get("error"):
            note += f" ({w['error']})"
        parts.append(note)
    return f"\n[Actions: {'; '.join(parts)}]" if parts else ""


def build_messages(history: list[dict], user_message: str) -> list[dict]:
    """Turn stored chat rows (oldest first) plus the new user message into API messages.

    Guarantees: starts with a user message, roles alternate (consecutive same-role
    messages are merged), and the list ends on the new user message.
    """
    messages: list[dict] = []
    for row in history:
        role = row.get("role")
        if role not in ("user", "assistant"):
            continue
        content = row.get("content") or ""
        if role == "assistant":
            content += _summarize_actions(row.get("actions"))
        if not content.strip():
            continue
        if not messages and role == "assistant":
            continue  # must start with a user turn
        if messages and messages[-1]["role"] == role:
            messages[-1]["content"] += "\n\n" + content
        else:
            messages.append({"role": role, "content": content})

    if messages and messages[-1]["role"] == "user":
        messages[-1]["content"] += "\n\n" + user_message
    else:
        messages.append({"role": "user", "content": user_message})
    return messages
