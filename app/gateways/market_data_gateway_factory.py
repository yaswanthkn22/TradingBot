import logging
from sqlalchemy.orm import Session

from app.config import get_settings
from app.gateways.market_data_gateway import MarketDataGateway
from app.gateways.zerodha_market_data_gateway import ZerodhaMarketDataGateway
from app.repositories.broker_connection_repository import BrokerConnectionRepository
from app.security import decrypt_credential

logger = logging.getLogger(__name__)


class BrokerNotAuthorizedError(Exception):
    """Raised when Zerodha market data is required but no active authorized token exists."""
    pass


def get_market_data_gateway(db: Session, provider: str | None = None) -> MarketDataGateway:
    """
    Instantiates the market data gateway based on explicit provider configuration.
    Fails fast with BrokerNotAuthorizedError if Zerodha is requested without a valid token.
    Loads MockMarketDataGateway only if explicitly requested ('mock') for test/dev.
    """
    settings = get_settings()
    chosen_provider = (provider or settings.market_data_provider).strip().lower()

    if chosen_provider == "zerodha":
        conn_repo = BrokerConnectionRepository(db)
        conn = conn_repo.get_any_valid_connection()
        if not conn:
            raise BrokerNotAuthorizedError(
                "Zerodha market data provider configured, but no valid Zerodha broker connection is authenticated. "
                "Please authenticate your broker connection at http://127.0.0.1:8000/broker"
            )

        api_key = decrypt_credential(conn.encrypted_api_key_ref)
        access_token = decrypt_credential(conn.encrypted_access_token_ref)
        if not api_key or not access_token:
            raise BrokerNotAuthorizedError(
                "Zerodha broker connection credentials could not be decrypted or are missing. "
                "Please re-authenticate your broker connection at http://127.0.0.1:8000/broker"
            )

        logger.info("Initializing ZerodhaMarketDataGateway for broker_user_id=%s", conn.broker_user_id)
        return ZerodhaMarketDataGateway(api_key=api_key, access_token=access_token)

    if chosen_provider == "mock":
        logger.info("Initializing MockMarketDataGateway (dev/test mode)...")
        from tests.mocks.mock_market_data_gateway import MockMarketDataGateway
        return MockMarketDataGateway()

    raise ValueError(
        f"Unsupported MARKET_DATA_PROVIDER '{chosen_provider}'. Expected 'zerodha' or 'mock'."
    )

