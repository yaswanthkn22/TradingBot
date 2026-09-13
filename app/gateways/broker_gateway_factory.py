from typing import Callable

from app.domain.enums import BrokerCode, RunMode
from app.gateways.broker_gateway import BrokerGateway
from app.gateways.paper_broker_gateway import PaperBrokerGateway
from app.gateways.zerodha_broker_gateway import ZerodhaBrokerGateway
from app.models.broker_connection import BrokerConnection
from app.security import decrypt_credential


class BrokerGatewayFactory:
    @staticmethod
    def get(
        broker_code: BrokerCode,
        mode: RunMode,
        connection: BrokerConnection | None = None,
        price_feed: Callable[[str], float | None] | None = None,
    ) -> BrokerGateway:
        if mode == RunMode.PAPER:
            return PaperBrokerGateway(price_feed=price_feed)

        if broker_code == BrokerCode.ZERODHA:
            if not connection:
                raise ValueError("BrokerConnection is required for LIVE Zerodha gateway")
            api_key = decrypt_credential(connection.encrypted_api_key_ref)
            api_secret = decrypt_credential(connection.encrypted_api_secret_ref)
            access_token = (
                decrypt_credential(connection.encrypted_access_token_ref)
                if connection.encrypted_access_token_ref
                else None
            )
            return ZerodhaBrokerGateway(
                api_key=api_key,
                api_secret=api_secret,
                access_token=access_token,
            )

        raise ValueError(f"Unsupported broker code: {broker_code}")

