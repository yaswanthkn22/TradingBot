import logging
from typing import Any, Callable

from kiteconnect import KiteTicker

from app.gateways.market_data_gateway import MarketDataGateway

logger = logging.getLogger(__name__)


class ZerodhaMarketDataGateway(MarketDataGateway):
    def __init__(self, api_key: str, access_token: str):
        self.api_key = api_key
        self.access_token = access_token
        self.kws = KiteTicker(api_key=api_key, access_token=access_token)
        self._subscribed_tokens: set[int] = set()

    def connect(
        self,
        on_ticks: Callable[[list[dict[str, Any]]], None],
        on_connect: Callable[[], None] | None = None,
        on_close: Callable[[int, str], None] | None = None,
    ) -> None:
        def _on_ticks(_ws, ticks):
            on_ticks(ticks)

        def _on_connect(_ws, response):
            if on_connect:
                on_connect()
            if self._subscribed_tokens:
                self.kws.subscribe(list(self._subscribed_tokens))
                self.kws.set_mode(self.kws.MODE_FULL, list(self._subscribed_tokens))

        def _on_close(_ws, code, reason):
            if on_close:
                on_close(code, reason)

        self.kws.on_ticks = _on_ticks
        self.kws.on_connect = _on_connect
        self.kws.on_close = _on_close
        self.kws.connect(threaded=True)

    def subscribe(self, instrument_tokens: list[int]) -> None:
        new_tokens = set(instrument_tokens) - self._subscribed_tokens
        if new_tokens:
            self._subscribed_tokens.update(new_tokens)
            try:
                self.kws.subscribe(list(new_tokens))
                self.kws.set_mode(self.kws.MODE_FULL, list(new_tokens))
            except Exception as exc:
                logger.warning("Failed to subscribe to tokens: %s", exc)

    def unsubscribe(self, instrument_tokens: list[int]) -> None:
        remove_tokens = set(instrument_tokens).intersection(self._subscribed_tokens)
        if remove_tokens:
            self._subscribed_tokens.difference_update(remove_tokens)
            try:
                self.kws.unsubscribe(list(remove_tokens))
            except Exception as exc:
                logger.warning("Failed to unsubscribe: %s", exc)

    def disconnect(self) -> None:
        try:
            self.kws.close()
        except Exception:
            pass


class MockMarketDataGateway(MarketDataGateway):
    """
    Mock/Paper ticker for simulation and test environments.
    """

    def __init__(self):
        self._subscribed_tokens: set[int] = set()
        self._on_ticks_callback: Callable[[list[dict[str, Any]]], None] | None = None

    def connect(
        self,
        on_ticks: Callable[[list[dict[str, Any]]], None],
        on_connect: Callable[[], None] | None = None,
        on_close: Callable[[int, str], None] | None = None,
    ) -> None:
        self._on_ticks_callback = on_ticks
        if on_connect:
            on_connect()

    def subscribe(self, instrument_tokens: list[int]) -> None:
        self._subscribed_tokens.update(instrument_tokens)

    def unsubscribe(self, instrument_tokens: list[int]) -> None:
        self._subscribed_tokens.difference_update(instrument_tokens)

    def disconnect(self) -> None:
        pass

    def emit_ticks(self, ticks: list[dict[str, Any]]) -> None:
        if self._on_ticks_callback:
            self._on_ticks_callback(ticks)

