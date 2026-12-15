"""Input validation helpers shared by trades and watchlist."""

from __future__ import annotations

import re

TICKER_RE = re.compile(r"^[A-Z]{1,5}$")
QTY_DECIMALS = 4
ZERO_EPS = 1e-9
MAX_WATCHLIST = 30


def normalize_ticker(ticker: object) -> str | None:
    """Return the trimmed, uppercased ticker, or None if it is not 1-5 letters."""
    if not isinstance(ticker, str):
        return None
    t = ticker.strip().upper()
    return t if TICKER_RE.match(t) else None


def normalize_quantity(quantity: object) -> float | None:
    """Return quantity rounded to 4 dp, or None if it is not a positive number."""
    if isinstance(quantity, bool):
        return None
    try:
        q = float(quantity)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if q != q or q in (float("inf"), float("-inf")):  # NaN / inf
        return None
    q = round(q, QTY_DECIMALS)
    return q if q > 0 else None
