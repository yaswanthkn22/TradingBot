from abc import ABC, abstractmethod
from typing import Any
import uuid

from pydantic import BaseModel

from app.domain.enums import OrderType, TransactionType


class BrokerOrderRequest(BaseModel):
    internal_order_id: uuid.UUID
    tradingsymbol: str
    exchange: str = "NFO"
    transaction_type: TransactionType
    order_type: OrderType = OrderType.MARKET
    quantity: int
    price: float | None = None
    trigger_price: float | None = None
    product: str = "NRML"
    tag: str | None = None


class BrokerOrderResponse(BaseModel):
    broker_order_id: str
    status: str
    message: str | None = None
    filled_quantity: int = 0
    average_price: float | None = None


class BrokerPosition(BaseModel):
    tradingsymbol: str
    exchange: str
    instrument_token: str
    quantity: int
    buy_quantity: int
    sell_quantity: int
    buy_price: float
    sell_price: float
    pnl: float


class BrokerGateway(ABC):
    @abstractmethod
    def get_login_url(self) -> str:
        """Returns the OAuth login URL for the broker."""
        pass

    @abstractmethod
    def exchange_request_token(self, request_token: str) -> dict[str, Any]:
        """Exchanges a one-time request token for an access token."""
        pass

    @abstractmethod
    def validate_connection(self) -> bool:
        """Checks if the broker connection is currently valid and reachable."""
        pass

    @abstractmethod
    def place_order(self, request: BrokerOrderRequest) -> BrokerOrderResponse:
        """Places an order with the broker or simulation engine."""
        pass

    @abstractmethod
    def get_order(self, broker_order_id: str) -> BrokerOrderResponse | None:
        """Fetches the latest status and fill info for an order."""
        pass

    @abstractmethod
    def get_positions(self) -> list[BrokerPosition]:
        """Fetches currently open positions from the broker."""
        pass

    @abstractmethod
    def cancel_order(self, broker_order_id: str) -> bool:
        """Cancels an open order."""
        pass

