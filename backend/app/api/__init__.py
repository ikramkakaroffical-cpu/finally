"""HTTP API routers (all under /api). Shared state lives on app.state:
price_cache (PriceCache) and market_source (MarketDataSource)."""

from fastapi import APIRouter

from .chat import router as chat_router
from .errors import ApiError, register_exception_handlers
from .health import router as health_router
from .portfolio import router as portfolio_router
from .watchlist import router as watchlist_router

api_router = APIRouter(prefix="/api")
api_router.include_router(health_router)
api_router.include_router(portfolio_router)
api_router.include_router(watchlist_router)
api_router.include_router(chat_router)


# Catch-all, registered LAST: any /api path no route above claims gets the JSON
# NOT_FOUND error instead of falling through to the static frontend mount at "/"
# (which would serve the Next.js 404.html or answer 405 for non-GET methods).
@api_router.api_route(
    "/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
    include_in_schema=False,
)
async def api_not_found(path: str) -> None:
    raise ApiError("NOT_FOUND", f"Unknown API path: /api/{path}", 404)

__all__ = ["api_router", "register_exception_handlers"]
