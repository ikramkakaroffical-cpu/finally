import pytest

PORTFOLIO_KEYS = {"cash_balance", "positions_value", "total_value", "unrealized_pnl", "positions"}
POSITION_KEYS = {
    "ticker", "quantity", "avg_cost", "current_price",
    "market_value", "unrealized_pnl", "pnl_percent", "weight",
}
DEFAULT = ["AAPL", "GOOGL", "MSFT", "AMZN", "TSLA", "NVDA", "META", "JPM", "V", "NFLX"]


def assert_error(resp, status, code):
    assert resp.status_code == status, resp.text
    body = resp.json()
    assert set(body) == {"error", "code"}
    assert body["code"] == code
    assert isinstance(body["error"], str) and body["error"]


# --- health ---

def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json() == {"status": "ok"}


def test_unknown_api_path_uses_error_shape(client):
    assert_error(client.get("/api/nope"), 404, "NOT_FOUND")


@pytest.fixture
def with_static(client, tmp_path):
    """Mount a fake frontend export at "/" (as production does when STATIC_DIR exists),
    then remove it so other tests are unaffected."""
    from fastapi.staticfiles import StaticFiles
    from starlette.routing import Mount

    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>home</html>", encoding="utf-8")
    (static / "404.html").write_text("<html>not found page</html>", encoding="utf-8")
    mount = Mount("/", app=StaticFiles(directory=str(static), html=True), name="static")
    client.app.router.routes.append(mount)
    try:
        yield client
    finally:
        client.app.router.routes.remove(mount)


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "DELETE"])
def test_unknown_api_path_with_static_mount(with_static, method):
    r = with_static.request(method, "/api/does-not-exist", json={})
    assert_error(r, 404, "NOT_FOUND")
    assert r.headers["content-type"].startswith("application/json")


def test_static_mount_still_serves_frontend(with_static):
    r = with_static.get("/")
    assert r.status_code == 200 and "home" in r.text
    assert with_static.get("/api/health").json() == {"status": "ok"}
    assert with_static.get("/api/portfolio").status_code == 200


# --- portfolio ---

def test_portfolio_initial(client):
    r = client.get("/api/portfolio")
    assert r.status_code == 200
    body = r.json()
    assert set(body) == PORTFOLIO_KEYS
    assert body["cash_balance"] == 10000.0
    assert body["total_value"] == 10000.0
    assert body["positions"] == []


def test_history_has_startup_snapshot(client):
    r = client.get("/api/portfolio/history")
    assert r.status_code == 200
    snaps = r.json()["snapshots"]
    assert len(snaps) >= 1
    assert set(snaps[0]) == {"total_value", "recorded_at"}
    assert snaps[0]["total_value"] == pytest.approx(10000.0)


def test_buy_then_sell_flow(client):
    r = client.post("/api/portfolio/trade", json={"ticker": "aapl", "quantity": 2, "side": "buy"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert set(body) == {"trade", "portfolio"}
    trade = body["trade"]
    assert set(trade) >= {"id", "ticker", "side", "quantity", "price", "executed_at"}
    assert trade["ticker"] == "AAPL" and trade["side"] == "buy" and trade["quantity"] == 2
    port = body["portfolio"]
    assert set(port) == PORTFOLIO_KEYS
    assert port["cash_balance"] == pytest.approx(10000 - 2 * trade["price"], abs=0.01)
    assert len(port["positions"]) == 1
    assert set(port["positions"][0]) == POSITION_KEYS

    snaps_before = len(client.get("/api/portfolio/history").json()["snapshots"])
    r = client.post("/api/portfolio/trade", json={"ticker": "AAPL", "quantity": 2, "side": "sell"})
    assert r.status_code == 200
    assert r.json()["portfolio"]["positions"] == []
    assert len(client.get("/api/portfolio/history").json()["snapshots"]) == snaps_before + 1


@pytest.mark.parametrize(
    "body,code",
    [
        ({"ticker": "12", "quantity": 1, "side": "buy"}, "INVALID_TICKER"),
        ({"ticker": "AAPL", "quantity": 0, "side": "buy"}, "INVALID_QUANTITY"),
        ({"ticker": "AAPL", "quantity": -1, "side": "buy"}, "INVALID_QUANTITY"),
        ({"ticker": "AAPL", "quantity": 1, "side": "short"}, "INVALID_SIDE"),
        ({"ticker": "AAPL", "quantity": 1_000_000, "side": "buy"}, "INSUFFICIENT_CASH"),
        ({"ticker": "AAPL", "quantity": 1, "side": "sell"}, "INSUFFICIENT_SHARES"),
        ({"ticker": "ZZZZ", "quantity": 1, "side": "buy"}, "NO_PRICE"),
    ],
)
def test_trade_errors(client, body, code):
    assert_error(client.post("/api/portfolio/trade", json=body), 400, code)


def test_trade_missing_field_is_422(client):
    assert_error(
        client.post("/api/portfolio/trade", json={"ticker": "AAPL", "side": "buy"}),
        422,
        "VALIDATION_ERROR",
    )


def test_trade_pnl_with_pinned_price(client):
    r = client.post("/api/portfolio/trade", json={"ticker": "NVDA", "quantity": 1, "side": "buy"})
    cost = r.json()["trade"]["price"]
    # Pin a price, then read the portfolio. The simulator may tick between the two,
    # so check internal consistency rather than an exact number.
    client.app.state.price_cache.update("NVDA", cost * 1.1)
    pos = client.get("/api/portfolio").json()["positions"][0]
    assert pos["avg_cost"] == pytest.approx(cost, abs=0.01)
    assert pos["unrealized_pnl"] == pytest.approx(
        (pos["current_price"] - pos["avg_cost"]) * pos["quantity"], abs=0.02
    )
    assert pos["weight"] == pytest.approx(1.0)


# --- watchlist ---

def test_watchlist_default(client):
    r = client.get("/api/watchlist")
    assert r.status_code == 200
    rows = r.json()["tickers"]
    assert [x["ticker"] for x in rows] == DEFAULT
    assert set(rows[0]) == {
        "ticker", "price", "previous_price", "session_open",
        "change_percent", "direction", "timestamp",
    }
    assert rows[0]["price"] is not None  # simulator seeds prices at startup
    assert rows[0]["session_open"] is not None


def test_watchlist_add_and_remove(client):
    r = client.post("/api/watchlist", json={"ticker": "pypl"})
    assert r.status_code == 201 and r.json() == {"ticker": "PYPL"}
    rows = client.get("/api/watchlist").json()["tickers"]
    assert rows[-1]["ticker"] == "PYPL"
    assert rows[-1]["price"] is not None  # simulator seeds new tickers immediately
    assert "PYPL" in client.app.state.market_source.get_tickers()

    r = client.delete("/api/watchlist/pypl")
    assert r.status_code == 200 and r.json() == {"ticker": "PYPL", "removed": True}
    assert "PYPL" not in [x["ticker"] for x in client.get("/api/watchlist").json()["tickers"]]
    assert "PYPL" not in client.app.state.market_source.get_tickers()


def test_watchlist_errors(client):
    assert_error(client.post("/api/watchlist", json={"ticker": "1"}), 400, "INVALID_TICKER")
    assert_error(client.post("/api/watchlist", json={"ticker": "AAPL"}), 409, "ALREADY_WATCHED")
    assert_error(client.delete("/api/watchlist/PYPL"), 404, "NOT_WATCHED")
    assert_error(client.post("/api/watchlist", json={}), 422, "VALIDATION_ERROR")


def test_watchlist_full(client):
    for i in range(20):
        r = client.post("/api/watchlist", json={"ticker": "QA" + "ABCDEFGHIJKLMNOPQRST"[i]})
        assert r.status_code == 201
    assert_error(client.post("/api/watchlist", json={"ticker": "ZZZZ"}), 400, "WATCHLIST_FULL")


def test_remove_held_ticker_keeps_streaming(client):
    client.post("/api/portfolio/trade", json={"ticker": "TSLA", "quantity": 1, "side": "buy"})
    assert client.delete("/api/watchlist/TSLA").status_code == 200
    assert "TSLA" in client.app.state.market_source.get_tickers()
    assert client.app.state.price_cache.get("TSLA") is not None
    # Selling the last share of an unwatched ticker drops it from the feed.
    client.post("/api/portfolio/trade", json={"ticker": "TSLA", "quantity": 1, "side": "sell"})
    assert "TSLA" not in client.app.state.market_source.get_tickers()


# --- chat (LLM_MOCK=true) ---

def test_chat_empty_history(client):
    r = client.get("/api/chat")
    assert r.status_code == 200 and r.json() == {"messages": []}


def test_chat_blank_message(client):
    assert_error(client.post("/api/chat", json={"message": "   "}), 400, "EMPTY_MESSAGE")
    assert_error(client.post("/api/chat", json={}), 422, "VALIDATION_ERROR")


def test_chat_plain_reply(client):
    r = client.post("/api/chat", json={"message": "hello"})
    assert r.status_code == 200, r.text
    msg = r.json()["message"]
    assert set(msg) == {"id", "role", "content", "actions", "created_at"}
    assert msg["role"] == "assistant"
    assert msg["content"] == "Mock: I received your message."
    assert msg["actions"] == {"trades": [], "watchlist_changes": []}


def test_chat_buy_executes_trade(client):
    r = client.post("/api/chat", json={"message": "please BUY something"})
    msg = r.json()["message"]
    assert msg["content"] == "Mock: buying 1 share of AAPL."
    t = msg["actions"]["trades"][0]
    assert t["ticker"] == "AAPL" and t["side"] == "buy" and t["status"] == "executed"
    assert t["price"] > 0
    positions = client.get("/api/portfolio").json()["positions"]
    assert positions[0]["ticker"] == "AAPL" and positions[0]["quantity"] == 1


def test_chat_sell_without_shares_fails_inline(client):
    msg = client.post("/api/chat", json={"message": "sell"}).json()["message"]
    t = msg["actions"]["trades"][0]
    assert t["status"] == "failed" and t["error"]


def test_chat_watch_adds_ticker(client):
    msg = client.post("/api/chat", json={"message": "watch pypl"}).json()["message"]
    assert msg["actions"]["watchlist_changes"][0] == {
        "ticker": "PYPL", "action": "add", "status": "executed",
    }
    assert "PYPL" in [x["ticker"] for x in client.get("/api/watchlist").json()["tickers"]]


def test_chat_history_persisted(client):
    client.post("/api/chat", json={"message": "hello"})
    msgs = client.get("/api/chat").json()["messages"]
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    assert msgs[0]["content"] == "hello" and msgs[0]["actions"] is None
