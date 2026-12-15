from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app import portfolio

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


class TradeRequest(BaseModel):
    ticker: str
    quantity: float
    side: str


@router.get("")
async def get_portfolio(request: Request) -> dict:
    return await run_in_threadpool(portfolio.get_portfolio, request.app.state.price_cache)


@router.post("/trade")
async def trade(body: TradeRequest, request: Request) -> dict:
    cache = request.app.state.price_cache
    result = await run_in_threadpool(
        portfolio.execute_trade, body.ticker, body.side, body.quantity, cache
    )
    await portfolio.sync_feed_after_trade(result["ticker"], request.app.state.market_source)
    snapshot = await run_in_threadpool(portfolio.get_portfolio, cache)
    return {"trade": result, "portfolio": snapshot}


@router.get("/history")
async def history() -> dict:
    return {"snapshots": await run_in_threadpool(portfolio.get_history)}
