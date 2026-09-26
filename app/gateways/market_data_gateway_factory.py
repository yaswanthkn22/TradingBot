import logging
from sqlalchemy.orm import Session

from app.config import get_settings
from app.domain.enums import BrokerCode, TokenStatus
from app.gateways.market_data_gateway import MarketDataGateway
from app.gateways.zerodha_market_data_gateway import ZerodhaMarketDataGateway
from app.models.broker_connection import BrokerConnection
from app.repositories.broker_connection_repository import BrokerConnectionRepository
from app.security import decrypt_credential

logger = logging.getLogger(__name__)


class BrokerNotAuthorizedError(Exception):
    """Raised when broker market data is required but no active authorized token exists."""
    pass


def get_market_data_gateway_for_connection(
    connection: BrokerConnection | None,
    provider: str | None = None,
) -> MarketDataGateway:
    """
    Instantiates the market data gateway for a specific broker connection.
    Selects gateway based on the connection's broker_code or explicit provider override.
    """
    settings = get_settings()
    
    if provider is not None:
        chosen_provider = provider.strip().lower()
    elif settings.market_data_provider.strip().lower() == "mock":
        chosen_provider = "mock"
    elif connection is not None and connection.broker_code:
        chosen_provider = connection.broker_code.value.lower()
    else:
        chosen_provider = settings.market_data_provider.strip().lower()

    if chosen_provider == "mock":
        logger.info("Initializing MockMarketDataGateway (dev/test mode)...")
        from tests.mocks.mock_market_data_gateway import MockMarketDataGateway
        return MockMarketDataGateway()

    if chosen_provider == "zerodha":
        if not connection:
            raise BrokerNotAuthorizedError(
                "Zerodha market data provider configured, but no broker connection was provided."
            )

        if connection.token_status != TokenStatus.VALID and not connection.encrypted_access_token_ref:
            raise BrokerNotAuthorizedError(
                f"Zerodha broker connection {connection.id} is not authenticated or access token has expired. "
                "Please authenticate your broker connection at http://127.0.0.1:8000/broker"
            )

        api_key = decrypt_credential(connection.encrypted_api_key_ref) if connection.encrypted_api_key_ref else None
        access_token = decrypt_credential(connection.encrypted_access_token_ref) if connection.encrypted_access_token_ref else None
        
        if not api_key or not access_token:
            raise BrokerNotAuthorizedError(
                f"Zerodha broker connection {connection.id} credentials could not be decrypted or are missing. "
                "Please re-authenticate your broker connection at http://127.0.0.1:8000/broker"
            )

        logger.info(
            "Initializing ZerodhaMarketDataGateway for connection_id=%s, broker_user_id=%s",
            connection.id,
            connection.broker_user_id,
        )
        return ZerodhaMarketDataGateway(api_key=api_key, access_token=access_token)

    raise ValueError(
        f"Unsupported MARKET_DATA_PROVIDER '{chosen_provider}'. Expected 'zerodha' or 'mock'."
    )


def get_market_data_gateway(db: Session, provider: str | None = None) -> MarketDataGateway:
    """
    Backward-compatible gateway factory: selects a valid connection from DB
    or falls back to mock if configured.
    """
    settings = get_settings()
    chosen_provider = (provider or settings.market_data_provider).strip().lower()

    if chosen_provider == "mock":
        return get_market_data_gateway_for_connection(None, provider="mock")

    if chosen_provider == "zerodha":
        conn_repo = BrokerConnectionRepository(db)
        conn = conn_repo.get_any_valid_connection()
        if not conn:
            raise BrokerNotAuthorizedError(
                "Zerodha market data provider configured, but no valid Zerodha broker connection is authenticated. "
                "Please authenticate your broker connection at http://127.0.0.1:8000/broker"
            )
        return get_market_data_gateway_for_connection(conn, provider="zerodha")

    raise ValueError(
        f"Unsupported MARKET_DATA_PROVIDER '{chosen_provider}'. Expected 'zerodha' or 'mock'."
    )
