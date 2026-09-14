from typing import Any, Callable

from app.gateways.market_data_gateway import MarketDataGateway


class MockMarketDataGateway(MarketDataGateway):
    """
    Mock/Paper ticker for simulation and test environments.
    Strictly isolated in tests/ and never packaged in production code.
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

