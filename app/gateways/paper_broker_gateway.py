from typing import Any, Callable
import uuid

from app.domain.enums import TransactionType
from app.gateways.broker_gateway import (
    BrokerGateway,
    BrokerOrderRequest,
    BrokerOrderResponse,
    BrokerPosition,
)


class PaperBrokerGateway(BrokerGateway):
    """
    Simulated Paper Trading Gateway.
    Uses real market data (LTP) when available via price_feed callback,
    or falls back to requested price/simulated execution.
    Never sends orders to external broker.
    """

    def __init__(self, price_feed: Callable[[str], float | None] | None = None):
        self.price_feed = price_feed
        self._orders: dict[str, dict[str, Any]] = {}
        self._positions: dict[str, BrokerPosition] = {}

    def get_login_url(self) -> str:
        return "/broker/paper/login-simulated"

    def exchange_request_token(self, request_token: str) -> dict[str, Any]:
        return {
            "access_token": f"paper-token-{request_token}",
            "user_id": "PAPER_TRADER",
        }

    def validate_connection(self) -> bool:
        return True

    def place_order(self, request: BrokerOrderRequest) -> BrokerOrderResponse:
        order_id = f"SIM-{uuid.uuid4().hex[:10].upper()}"

        fill_price = None
        if self.price_feed:
            fill_price = self.price_feed(request.tradingsymbol)

        if fill_price is None:
            fill_price = request.price if request.price is not None else 100.0

        order_record = {
            "broker_order_id": order_id,
            "status": "FILLED",
            "tradingsymbol": request.tradingsymbol,
            "exchange": request.exchange,
            "quantity": request.quantity,
            "filled_quantity": request.quantity,
            "average_price": fill_price,
            "transaction_type": request.transaction_type,
        }
        self._orders[order_id] = order_record

        # Update in-memory positions
        sym = request.tradingsymbol
        current = self._positions.get(sym)
        delta_qty = request.quantity if request.transaction_type == TransactionType.BUY else -request.quantity

        if not current:
            self._positions[sym] = BrokerPosition(
                tradingsymbol=sym,
                exchange=request.exchange,
                instrument_token="0",
                quantity=delta_qty,
                buy_quantity=request.quantity if request.transaction_type == TransactionType.BUY else 0,
                sell_quantity=request.quantity if request.transaction_type == TransactionType.SELL else 0,
                buy_price=fill_price if request.transaction_type == TransactionType.BUY else 0.0,
                sell_price=fill_price if request.transaction_type == TransactionType.SELL else 0.0,
                pnl=0.0,
            )
        else:
            new_qty = current.quantity + delta_qty
            current.quantity = new_qty
            if request.transaction_type == TransactionType.BUY:
                current.buy_quantity += request.quantity
                current.buy_price = fill_price
            else:
                current.sell_quantity += request.quantity
                current.sell_price = fill_price

        return BrokerOrderResponse(
            broker_order_id=order_id,
            status="FILLED",
            filled_quantity=request.quantity,
            average_price=fill_price,
        )

    def get_order(self, broker_order_id: str) -> BrokerOrderResponse | None:
        rec = self._orders.get(broker_order_id)
        if not rec:
            return None
        return BrokerOrderResponse(
            broker_order_id=rec["broker_order_id"],
            status=rec["status"],
            filled_quantity=rec["filled_quantity"],
            average_price=rec["average_price"],
        )

    def get_positions(self) -> list[BrokerPosition]:
        return list(self._positions.values())

    def cancel_order(self, broker_order_id: str) -> bool:
        if broker_order_id in self._orders:
            self._orders[broker_order_id]["status"] = "CANCELLED"
            return True
        return False

