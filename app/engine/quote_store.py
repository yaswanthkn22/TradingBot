from datetime import datetime, timezone
import threading
from typing import Any

from pydantic import BaseModel


class Quote(BaseModel):
    instrument_token: str
    tradingsymbol: str
    last_price: float
    average_price: float = 0.0
    open_interest: float = 0.0
    exchange_timestamp: datetime | None = None
    received_at: datetime = datetime.now(timezone.utc)

    def is_fresh(self, max_age_seconds: int = 15) -> bool:
        age = (datetime.now(timezone.utc) - self.received_at).total_seconds()
        return age <= max_age_seconds


class QuoteStore:
    """
    In-memory thread-safe store for the latest quotes.
    Indexed by instrument_token and tradingsymbol.
    """

    def __init__(self):
        self._lock = threading.RLock()
        self._quotes_by_token: dict[str, Quote] = {}
        self._quotes_by_symbol: dict[str, Quote] = {}

    def update(self, quotes: list[Quote]) -> None:
        with self._lock:
            for q in quotes:
                self._quotes_by_token[q.instrument_token] = q
                self._quotes_by_symbol[q.tradingsymbol] = q

    def update_raw_ticks(self, ticks: list[dict[str, Any]], token_to_symbol: dict[str, str]) -> None:
        with self._lock:
            now = datetime.now(timezone.utc)
            for tick in ticks:
                token = str(tick.get("instrument_token", ""))
                symbol = token_to_symbol.get(token, token)
                ltp = float(tick.get("last_price", 0.0) or 0.0)
                avg_price = float(tick.get("average_price", 0.0) or 0.0)
                oi = float(tick.get("oi", 0.0) or 0.0)
                ts = tick.get("exchange_timestamp")

                q = Quote(
                    instrument_token=token,
                    tradingsymbol=symbol,
                    last_price=ltp,
                    average_price=avg_price,
                    open_interest=oi,
                    exchange_timestamp=ts,
                    received_at=now,
                )
                self._quotes_by_token[token] = q
                self._quotes_by_symbol[symbol] = q

    def get_by_token(self, token: str) -> Quote | None:
        with self._lock:
            return self._quotes_by_token.get(str(token))

    def get_by_symbol(self, symbol: str) -> Quote | None:
        with self._lock:
            return self._quotes_by_symbol.get(symbol)

    def get_ltp(self, symbol: str) -> float | None:
        q = self.get_by_symbol(symbol)
        return q.last_price if q else None

    def get_all_quotes(self) -> list[Quote]:
        with self._lock:
            return list(self._quotes_by_token.values())

