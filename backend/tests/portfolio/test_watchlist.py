import pytest

from app import db
from app.portfolio import (
    MAX_WATCHLIST,
    SessionOpenTracker,
    WatchlistError,
    add_watchlist_ticker,
    execute_trade,
    get_watchlist_view,
    remove_watchlist_ticker,
    session_tracker,
    sync_feed_after_trade,
    tracked_tickers,
)


def _watch():
    with db.get_conn() as conn:
        return db.get_watchlist(conn)


async def test_add_normalizes_and_feeds(db_path, source):
    t = await add_watchlist_ticker("  pypl ", source)
    assert t == "PYPL"
    assert _watch()[-1] == "PYPL"
    assert source.added == ["PYPL"]


@pytest.mark.parametrize("bad", ["", "1234", "ABCDEF", "AB-C", "A B"])
async def test_add_invalid(db_path, source, bad):
    with pytest.raises(WatchlistError) as e:
        await add_watchlist_ticker(bad, source)
    assert e.value.code == "INVALID_TICKER" and e.value.status_code == 400


async def test_add_duplicate(db_path, source):
    with pytest.raises(WatchlistError) as e:
        await add_watchlist_ticker("aapl", source)
    assert e.value.code == "ALREADY_WATCHED" and e.value.status_code == 409


async def test_add_full(db_path, source):
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    n = MAX_WATCHLIST - len(_watch())
    for i in range(n):
        await add_watchlist_ticker("Q" + letters[i // 26] + letters[i % 26], source)
    assert len(_watch()) == MAX_WATCHLIST
    with pytest.raises(WatchlistError) as e:
        await add_watchlist_ticker("ZZZZ", source)
    assert e.value.code == "WATCHLIST_FULL" and e.value.status_code == 400


async def test_remove_unheld_drops_feed(db_path, source):
    t = await remove_watchlist_ticker("msft", source)
    assert t == "MSFT"
    assert "MSFT" not in _watch()
    assert source.removed == ["MSFT"]


async def test_remove_held_keeps_feed(db_path, source, cache):
    execute_trade("AAPL", "buy", 1, cache)
    await remove_watchlist_ticker("AAPL", source)
    assert "AAPL" not in _watch()
    assert source.removed == []
    assert "AAPL" in tracked_tickers()


async def test_remove_not_watched(db_path, source):
    with pytest.raises(WatchlistError) as e:
        await remove_watchlist_ticker("PYPL", source)
    assert e.value.code == "NOT_WATCHED" and e.value.status_code == 404
    with pytest.raises(WatchlistError) as e:
        await remove_watchlist_ticker("bad-1", source)
    assert e.value.code == "NOT_WATCHED"


async def test_sync_feed_after_closing_unwatched_position(db_path, source, cache):
    execute_trade("AAPL", "buy", 1, cache)
    await remove_watchlist_ticker("AAPL", source)
    execute_trade("AAPL", "sell", 1, cache)
    await sync_feed_after_trade("AAPL", source)
    assert source.removed == ["AAPL"]


async def test_sync_feed_keeps_watched(db_path, source, cache):
    execute_trade("AAPL", "buy", 1, cache)
    execute_trade("AAPL", "sell", 1, cache)
    await sync_feed_after_trade("AAPL", source)
    assert source.removed == []


def test_tracked_tickers_union(db_path, cache):
    cache.update("XYZ", 5.0)
    execute_trade("XYZ", "buy", 1, cache)
    tracked = tracked_tickers()
    assert tracked[: len(db.DEFAULT_TICKERS)] == list(db.DEFAULT_TICKERS)
    assert tracked[-1] == "XYZ"


def test_session_tracker_keeps_first_price(cache):
    tr = SessionOpenTracker()
    tr.observe(cache)
    cache.update("AAPL", 150.0)
    tr.observe(cache)
    assert tr.get("AAPL") == 100.0
    assert tr.get("NOPE") is None


def test_watchlist_view(db_path, cache):
    session_tracker.reset()
    session_tracker.observe(cache)
    cache.update("AAPL", 110.0)
    view = get_watchlist_view(cache)
    assert [r["ticker"] for r in view] == list(db.DEFAULT_TICKERS)
    aapl = view[0]
    assert aapl["price"] == 110.0
    assert aapl["previous_price"] == 100.0
    assert aapl["session_open"] == 100.0
    assert aapl["change_percent"] == pytest.approx(10.0)
    assert aapl["direction"] == "up"
    assert isinstance(aapl["timestamp"], float)
    msft = next(r for r in view if r["ticker"] == "MSFT")
    assert all(msft[k] is None for k in msft if k != "ticker")
    session_tracker.reset()
