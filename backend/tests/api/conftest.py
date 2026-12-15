import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_PATH", str(tmp_path / "api.db"))
    monkeypatch.setenv("LLM_MOCK", "true")
    monkeypatch.setenv("MASSIVE_API_KEY", "")
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def set_price(client):
    """Pin a ticker's price. The simulator keeps moving it, so tests read back
    the actual fill price from responses instead of assuming it."""

    def _set(ticker: str, price: float):
        client.app.state.price_cache.update(ticker, price)

    return _set
