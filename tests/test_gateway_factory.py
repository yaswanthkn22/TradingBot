import os
import pytest

from app.database import Base, SessionLocal, engine, init_db
from app.domain.enums import TokenStatus
from app.gateways.market_data_gateway_factory import (
    BrokerNotAuthorizedError,
    get_market_data_gateway,
)
from app.repositories.broker_connection_repository import BrokerConnectionRepository
from app.repositories.user_repository import UserRepository
from tests.mocks.mock_market_data_gateway import MockMarketDataGateway


@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.drop_all(bind=engine)
    init_db()


def test_factory_returns_mock_when_explicitly_configured():
    with SessionLocal() as db:
        gw = get_market_data_gateway(db, provider="mock")
        assert isinstance(gw, MockMarketDataGateway)


def test_factory_fails_fast_when_zerodha_has_no_valid_connection():
    with SessionLocal() as db:
        user_repo = UserRepository(db)
        user = user_repo.create("failfast@example.com", "pass")

        conn_repo = BrokerConnectionRepository(db)
        # Connection created with default EXPIRED token status
        conn = conn_repo.create(user.id, "CLIENT123", "encrypted_key", "encrypted_secret")

        with pytest.raises(BrokerNotAuthorizedError) as exc_info:
            get_market_data_gateway(db, provider="zerodha")

        assert "no valid Zerodha broker connection is authenticated" in str(exc_info.value)
        assert "http://127.0.0.1:8000/broker" in str(exc_info.value)


def test_factory_raises_value_error_for_invalid_provider():
    with SessionLocal() as db:
        with pytest.raises(ValueError) as exc_info:
            get_market_data_gateway(db, provider="unsupported_provider")
        assert "Unsupported MARKET_DATA_PROVIDER" in str(exc_info.value)

