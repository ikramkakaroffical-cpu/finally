"""Portfolio service: trade execution, valuation, snapshots."""

from __future__ import annotations

import logging

from app import db

from .errors import TradeError
from .validation import ZERO_EPS, normalize_quantity, normalize_ticker

logger = logging.getLogger(__name__)


def execute_trade(
    ticker: str, side: str, quantity: float, price_cache, user_id: str = "default"
) -> dict:
    """Execute a market order at the current cached price.

    The check + cash update + position update + trade insert all run in ONE
    SQLite transaction (BEGIN IMMEDIATE). Records a snapshot afterwards.
    Returns the trade dict. Raises TradeError on validation failure.
    """
    t = normalize_ticker(ticker)
    if t is None:
        raise TradeError("INVALID_TICKER", f"Invalid ticker: {ticker!r}")
    s = side.strip().lower() if isinstance(side, str) else None
    if s not in ("buy", "sell"):
        raise TradeError("INVALID_SIDE", f"Invalid side: {side!r} (must be 'buy' or 'sell')")
    q = normalize_quantity(quantity)
    if q is None:
        raise TradeError("INVALID_QUANTITY", f"Invalid quantity: {quantity!r} (must be > 0)")

    price = price_cache.get_price(t)
    if price is None:
        raise TradeError("NO_PRICE", f"No price available yet for {t}")

    with db.transaction() as conn:
        cash = db.get_cash(conn, user_id=user_id)
        position = db.get_position(conn, t, user_id=user_id)
        held = float(position["quantity"]) if position else 0.0
        avg_cost = float(position["avg_cost"]) if position else 0.0

        if s == "buy":
            cost = q * price
            if cost > cash + ZERO_EPS:
                raise TradeError(
                    "INSUFFICIENT_CASH",
                    f"Insufficient cash: need ${cost:.2f}, have ${cash:.2f}",
                )
            new_qty = round(held + q, 4)
            new_avg = (held * avg_cost + q * price) / new_qty
            db.set_cash(conn, cash - cost, user_id=user_id)
            db.upsert_position(conn, t, new_qty, new_avg, user_id=user_id)
        else:
            if q > held + ZERO_EPS:
                raise TradeError(
                    "INSUFFICIENT_SHARES",
                    f"Insufficient shares: trying to sell {q:g} {t}, hold {held:g}",
                )
            new_qty = round(held - q, 4)
            db.set_cash(conn, cash + q * price, user_id=user_id)
            if abs(new_qty) < ZERO_EPS:
                db.delete_position(conn, t, user_id=user_id)
            else:
                db.upsert_position(conn, t, new_qty, avg_cost, user_id=user_id)

        trade = db.insert_trade(conn, t, s, q, price, user_id=user_id)

    try:
        record_snapshot(price_cache, user_id=user_id)
    except Exception:  # snapshot failure must never undo a filled trade
        logger.exception("Failed to record post-trade snapshot")
    return trade


def _value_positions(positions: list[dict], price_cache) -> tuple[list[dict], float]:
    rows: list[dict] = []
    total = 0.0
    for p in positions:
        qty = float(p["quantity"])
        avg = float(p["avg_cost"])
        cached = price_cache.get_price(p["ticker"])
        current = cached if cached is not None else avg
        mv = qty * current
        total += mv
        rows.append(
            {
                "ticker": p["ticker"],
                "quantity": qty,
                "avg_cost": avg,
                "current_price": current,
                "market_value": mv,
                "unrealized_pnl": (current - avg) * qty,
                "pnl_percent": ((current - avg) / avg * 100) if avg else 0.0,
            }
        )
    return rows, total


def get_portfolio(price_cache, user_id: str = "default") -> dict:
    """Return the GET /api/portfolio response shape."""
    with db.get_conn() as conn:
        cash = db.get_cash(conn, user_id=user_id)
        positions = db.get_positions(conn, user_id=user_id)

    rows, positions_value = _value_positions(positions, price_cache)
    rows.sort(key=lambda r: r["ticker"])
    out_rows = []
    for r in rows:
        weight = r["market_value"] / positions_value if positions_value > 0 else 0.0
        out_rows.append(
            {
                "ticker": r["ticker"],
                "quantity": round(r["quantity"], 4),
                "avg_cost": round(r["avg_cost"], 2),
                "current_price": round(r["current_price"], 2),
                "market_value": round(r["market_value"], 2),
                "unrealized_pnl": round(r["unrealized_pnl"], 2),
                "pnl_percent": round(r["pnl_percent"], 4),
                "weight": round(weight, 6),
            }
        )
    unrealized = sum(r["unrealized_pnl"] for r in rows)
    return {
        "cash_balance": round(cash, 2),
        "positions_value": round(positions_value, 2),
        "total_value": round(cash + positions_value, 2),
        "unrealized_pnl": round(unrealized, 2),
        "positions": out_rows,
    }


def compute_total_value(price_cache, user_id: str = "default") -> float:
    with db.get_conn() as conn:
        cash = db.get_cash(conn, user_id=user_id)
        positions = db.get_positions(conn, user_id=user_id)
    _, positions_value = _value_positions(positions, price_cache)
    return cash + positions_value


def record_snapshot(price_cache, user_id: str = "default") -> None:
    """Record the current total portfolio value."""
    total = round(compute_total_value(price_cache, user_id=user_id), 2)
    with db.transaction() as conn:
        db.insert_snapshot(conn, total, user_id=user_id)


def get_history(user_id: str = "default") -> list[dict]:
    with db.get_conn() as conn:
        snaps = db.get_snapshots(conn, user_id=user_id)
    return [{"total_value": s["total_value"], "recorded_at": s["recorded_at"]} for s in snaps]
