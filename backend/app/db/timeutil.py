"""Timestamp helper: ISO 8601 UTC strings with microseconds (sortable as text)."""

from datetime import UTC, datetime


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="microseconds")
