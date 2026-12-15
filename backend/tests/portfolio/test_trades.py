import pytest

from app import db
from app.portfolio import TradeError, execute_trade, get_portfolio, record_snapshot


def _cash():
    with db.get_conn() as conn:
        return db.get_cash(conn)


def _pos(t):
    with db.get_conn() as conn:
        return db.get_position(conn, t)


def _snap_count():
    with db.get_conn() as conn:
        return len(db.get_snapshots(conn))


def test_buy_creates_position_and_debits_cash(db_path, cache):
    trade = execute_trade("aapl", "buy", 10, cache)
    assert trade["ticker"] == "AAPL" and trade["side"] == "buy"
    assert trade["quantity"] == 10 and trade["price"] == 100.0
    assert _cash() == pytest.approx(9000.0)
    p = _pos("AAPL")
    assert p["quantity"] == 10 and p["avg_cost"] == pytest.approx(100.0)


def test_buy_twice_weighted_average(db_path, cache):
    execute_trade("AAPL", "buy", 10, cache)
    cache.update("AAPL", 130.0)
    execute_trade("AAPL", "buy", 5, cache)
    p = _pos("AAPL")
    assert p["quantity"] == 15
    assert p["avg_cost"] == pytest.approx((10 * 100 + 5 * 130) / 15)
    assert _cash() == pytest.approx(10000 - 1000 - 650)


def test_partial_sell_keeps_avg_cost(db_path, cache):
    execute_trade("AAPL", "buy", 10, cache)
    cache.update("AAPL", 120.0)
    execute_trade("AAPL", "sell", 4, cache)
    p = _pos("AAPL")
    assert p["quantity"] == 6 and p["avg_cost"] == pytest.approx(100.0)
    assert _cash() == pytest.approx(9000 + 480)


def test_sell_at_a_loss(db_path, cache):
    execute_trade("AAPL", "buy", 10, cache)
    cache.update("AAPL", 80.0)
    execute_trade("AAPL", "sell", 10, cache)
    assert _cash() == pytest.approx(9800.0)


def test_full_close_deletes_row(db_path, cache):
    execute_trade("AAPL", "buy", 2.5, cache)
    execute_trade("AAPL", "sell", 2.5, cache)
    assert _pos("AAPL") is None
    assert get_portfolio(cache)["positions"] == []


def test_fractional_quantity_rounded_to_4dp(db_path, cache):
    trade = execute_trade("AAPL", "buy", 0.123456, cache)
    assert trade["quantity"] == pytest.approx(0.1235)


def test_insufficient_cash(db_path, cache):
    with pytest.raises(TradeError) as e:
        execute_trade("AAPL", "buy", 101, cache)
    assert e.value.code == "INSUFFICIENT_CASH"
    assert _cash() == pytest.approx(10000.0)
    assert _pos("AAPL") is None


def test_buy_exactly_all_cash_ok(db_path, cache):
    execute_trade("AAPL", "buy", 100, cache)
    assert _cash() == pytest.approx(0.0)


def test_oversell(db_path, cache):
    execute_trade("AAPL", "buy", 1, cache)
    with pytest.raises(TradeError) as e:
        execute_trade("AAPL", "sell", 2, cache)
    assert e.value.code == "INSUFFICIENT_SHARES"
    assert _pos("AAPL")["quantity"] == 1


def test_sell_with_no_position(db_path, cache):
    with pytest.raises(TradeError) as e:
        execute_trade("GOOGL", "sell", 1, cache)
    assert e.value.code == "INSUFFICIENT_SHARES"


def test_no_price(db_path, cache):
    with pytest.raises(TradeError) as e:
        execute_trade("ZZZZ", "buy", 1, cache)
    assert e.value.code == "NO_PRICE"
    assert "ZZZZ" in e.value.message


@pytest.mark.parametrize(
    "ticker,side,qty,code",
    [
        ("123", "buy", 1, "INVALID_TICKER"),
        ("TOOLONG", "buy", 1, "INVALID_TICKER"),
        ("", "buy", 1, "INVALID_TICKER"),
        ("AAPL", "hold", 1, "INVALID_SIDE"),
        ("AAPL", "buy", 0, "INVALID_QUANTITY"),
        ("AAPL", "buy", -5, "INVALID_QUANTITY"),
        ("AAPL", "buy", 0.00001, "INVALID_QUANTITY"),
        ("AAPL", "buy", float("nan"), "INVALID_QUANTITY"),
    ],
)
def test_validation_errors(db_path, cache, ticker, side, qty, code):
    with pytest.raises(TradeError) as e:
        execute_trade(ticker, side, qty, cache)
    assert e.value.code == code


def test_trade_is_logged_and_snapshot_recorded(db_path, cache):
    before = _snap_count()
    execute_trade("AAPL", "buy", 1, cache)
    assert _snap_count() == before + 1
    with db.get_conn() as conn:
        rows = conn.execute("SELECT ticker, side, quantity, price FROM trades").fetchall()
    assert [tuple(r) for r in rows] == [("AAPL", "buy", 1.0, 100.0)]


def test_failed_trade_rolls_back(db_path, cache):
    with pytest.raises(TradeError):
        execute_trade("AAPL", "buy", 1000, cache)
    with db.get_conn() as conn:
        assert conn.execute("SELECT COUNT(*) FROM trades").fetchone()[0] == 0


def test_get_portfolio_math(db_path, cache):
    execute_trade("AAPL", "buy", 10, cache)  # 1000
    execute_trade("GOOGL", "buy", 5, cache)  # 1000
    cache.update("AAPL", 110.0)
    cache.update("GOOGL", 180.0)
    p = get_portfolio(cache)
    assert p["cash_balance"] == pytest.approx(8000.0)
    assert p["positions_value"] == pytest.approx(1100 + 900)
    assert p["total_value"] == pytest.approx(10000.0)
    assert p["unrealized_pnl"] == pytest.approx(0.0)
    by = {r["ticker"]: r for r in p["positions"]}
    assert [r["ticker"] for r in p["positions"]] == ["AAPL", "GOOGL"]
    assert by["AAPL"]["unrealized_pnl"] == pytest.approx(100.0)
    assert by["AAPL"]["pnl_percent"] == pytest.approx(10.0)
    assert by["GOOGL"]["unrealized_pnl"] == pytest.approx(-100.0)
    assert by["AAPL"]["weight"] == pytest.approx(0.55)
    assert by["GOOGL"]["weight"] == pytest.approx(0.45)
    assert set(by["AAPL"]) == {
        "ticker", "quantity", "avg_cost", "current_price",
        "market_value", "unrealized_pnl", "pnl_percent", "weight",
    }


def test_current_price_falls_back_to_avg_cost(db_path, cache):
    execute_trade("AAPL", "buy", 3, cache)
    cache.remove("AAPL")
    row = get_portfolio(cache)["positions"][0]
    assert row["current_price"] == pytest.approx(100.0)
    assert row["unrealized_pnl"] == 0


def test_empty_portfolio(db_path, cache):
    p = get_portfolio(cache)
    assert p == {
        "cash_balance": 10000.0,
        "positions_value": 0.0,
        "total_value": 10000.0,
        "unrealized_pnl": 0.0,
        "positions": [],
    }


def test_record_snapshot_value(db_path, cache):
    execute_trade("AAPL", "buy", 10, cache)
    cache.update("AAPL", 150.0)
    record_snapshot(cache)
    with db.get_conn() as conn:
        snaps = db.get_snapshots(conn)
    assert snaps[-1]["total_value"] == pytest.approx(9000 + 1500)
