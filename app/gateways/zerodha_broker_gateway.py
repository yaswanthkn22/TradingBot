from typing import Any

from kiteconnect import KiteConnect

from app.domain.enums import TransactionType
from app.gateways.broker_gateway import (
    BrokerGateway,
    BrokerOrderRequest,
    BrokerOrderResponse,
    BrokerPosition,
)


class ZerodhaBrokerGateway(BrokerGateway):
    def __init__(
        self,
        api_key: str,
        api_secret: str,
        access_token: str | None = None,
    ):
        self.api_key = api_key
        self.api_secret = api_secret
        self.access_token = access_token
        self.kite = KiteConnect(api_key=api_key)
        if access_token:
            self.kite.set_access_token(access_token)

    def get_login_url(self) -> str:
        return self.kite.login_url()

    def exchange_request_token(self, request_token: str) -> dict[str, Any]:
        data = self.kite.generate_session(
            request_token=request_token, api_secret=self.api_secret
        )
        self.access_token = data.get("access_token")
        self.kite.set_access_token(self.access_token)
        return data

    def validate_connection(self) -> bool:
        if not self.access_token:
            return False
        try:
            profile = self.kite.profile()
            return bool(profile and profile.get("user_id"))
        except Exception:
            return False

    def place_order(self, request: BrokerOrderRequest) -> BrokerOrderResponse:
        transaction_type = (
            self.kite.TRANSACTION_TYPE_BUY
            if request.transaction_type == TransactionType.BUY
            else self.kite.TRANSACTION_TYPE_SELL
        )
        order_type = self.kite.ORDER_TYPE_MARKET if request.order_type.value == "MARKET" else self.kite.ORDER_TYPE_LIMIT
        try:
            order_id = self.kite.place_order(
                variety=self.kite.VARIETY_REGULAR,
                exchange=request.exchange,
                tradingsymbol=request.tradingsymbol,
                transaction_type=transaction_type,
                quantity=request.quantity,
                product=request.product,
                order_type=order_type,
                price=request.price,
                trigger_price=request.trigger_price,
                tag=request.tag or str(request.internal_order_id)[:8],
            )
            return BrokerOrderResponse(
                broker_order_id=str(order_id),
                status="ACCEPTED",
            )
        except Exception as exc:
            return BrokerOrderResponse(
                broker_order_id="",
                status="REJECTED",
                message=str(exc),
            )

    def get_order(self, broker_order_id: str) -> BrokerOrderResponse | None:
        try:
            history = self.kite.order_history(order_id=broker_order_id)
            if not history:
                return None
            latest = history[-1]
            status = latest.get("status", "UNKNOWN")
            return BrokerOrderResponse(
                broker_order_id=broker_order_id,
                status=status,
                filled_quantity=int(latest.get("filled_quantity", 0)),
                average_price=float(latest.get("average_price", 0.0) or 0.0),
                message=latest.get("status_message"),
            )
        except Exception as exc:
            return BrokerOrderResponse(
                broker_order_id=broker_order_id,
                status="UNKNOWN",
                message=str(exc),
            )

    def get_positions(self) -> list[BrokerPosition]:
        try:
            raw = self.kite.positions()
            net_positions = raw.get("net", [])
            results = []
            for p in net_positions:
                results.append(
                    BrokerPosition(
                        tradingsymbol=p.get("tradingsymbol", ""),
                        exchange=p.get("exchange", "NFO"),
                        instrument_token=str(p.get("instrument_token", "")),
                        quantity=int(p.get("quantity", 0)),
                        buy_quantity=int(p.get("buy_quantity", 0)),
                        sell_quantity=int(p.get("sell_quantity", 0)),
                        buy_price=float(p.get("buy_price", 0.0)),
                        sell_price=float(p.get("sell_price", 0.0)),
                        pnl=float(p.get("pnl", 0.0)),
                    )
                )
            return results
        except Exception:
            return []

    def cancel_order(self, broker_order_id: str) -> bool:
        try:
            self.kite.cancel_order(
                variety=self.kite.VARIETY_REGULAR, order_id=broker_order_id
            )
            return True
        except Exception:
            return False

