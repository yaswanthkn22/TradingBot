from __future__ import annotations

import threading
from typing import Any


class TickBuffer:
    """Thread-safe handoff between the ticker callback and the runner loop.

    The buffer keeps only the newest tick for each instrument.  Strategy
    evaluation uses the latest quote, so retaining every intermediate tick
    would only create an unbounded backlog when processing is slower than the
    market-data stream.
    """

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._latest_by_token: dict[str, dict[str, Any]] = {}

    def publish(self, ticks: list[dict[str, Any]]) -> None:
        with self._condition:
            for tick in ticks:
                token = str(tick.get("instrument_token", ""))
                if token:
                    self._latest_by_token[token] = tick
            if ticks:
                self._condition.notify()

    def wait_and_drain(self, timeout: float | None = None) -> list[dict[str, Any]]:
        with self._condition:
            if not self._latest_by_token:
                self._condition.wait(timeout=timeout)

            ticks = list(self._latest_by_token.values())
            self._latest_by_token.clear()
            return ticks

    def wake(self) -> None:
        """Wake a runner waiting for ticks, normally during shutdown."""
        with self._condition:
            self._condition.notify_all()
