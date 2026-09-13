from abc import ABC, abstractmethod
from typing import Any, Callable


class MarketDataGateway(ABC):
    @abstractmethod
    def connect(
        self,
        on_ticks: Callable[[list[dict[str, Any]]], None],
        on_connect: Callable[[], None] | None = None,
        on_close: Callable[[int, str], None] | None = None,
    ) -> None:
        """Connects to the market data stream."""
        pass

    @abstractmethod
    def subscribe(self, instrument_tokens: list[int]) -> None:
        """Subscribes to market data ticks for given tokens."""
        pass

    @abstractmethod
    def unsubscribe(self, instrument_tokens: list[int]) -> None:
        """Unsubscribes from given tokens."""
        pass

    @abstractmethod
    def disconnect(self) -> None:
        """Disconnects the streaming feed."""
        pass

