from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app import portfolio

router = APIRouter(prefix="/watchlist", tags=["watchlist"])


class WatchlistAdd(BaseModel):
    ticker: str


@router.get("")
async def get_watchlist(request: Request) -> dict:
    return {"tickers": portfolio.get_watchlist_view(request.app.state.price_cache)}


@router.post("", status_code=201)
async def add_ticker(body: WatchlistAdd, request: Request) -> JSONResponse:
    t = await portfolio.add_watchlist_ticker(body.ticker, request.app.state.market_source)
    return JSONResponse(status_code=201, content={"ticker": t})


@router.delete("/{ticker}")
async def remove_ticker(ticker: str, request: Request) -> dict:
    t = await portfolio.remove_watchlist_ticker(ticker, request.app.state.market_source)
    return {"ticker": t, "removed": True}
