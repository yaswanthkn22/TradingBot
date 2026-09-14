import os
import pytest
from app.config import get_settings

@pytest.fixture(autouse=True)
def setup_test_settings(monkeypatch):
    # Tests run without active broker credentials by default using mock market data
    monkeypatch.setenv("TRADINGBOT_MARKET_DATA_PROVIDER", "mock")
    monkeypatch.setenv("MARKET_DATA_PROVIDER", "mock")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()

