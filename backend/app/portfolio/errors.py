"""Domain errors for portfolio and watchlist operations."""

from __future__ import annotations


class DomainError(Exception):
    """Base error carrying a machine-readable code and an HTTP status."""

    status_code: int = 400

    def __init__(self, code: str, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        if status_code is not None:
            self.status_code = status_code


class TradeError(DomainError):
    """Raised when a trade fails validation."""


class WatchlistError(DomainError):
    """Raised when a watchlist change fails validation."""
