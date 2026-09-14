from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.constants import (
    DEFAULT_FALLBACK_SPOT,
    DEFAULT_STRIKE_WINDOW_SIZE,
    NIFTY_INDEX_SYMBOL,
    NIFTY_INDEX_TOKEN,
)
from app.domain.enums import LegStatus
from app.gateways.market_data_gateway import MarketDataGateway
from app.models.strategy_run import StrategyRun
from app.repositories.strategy_leg_repository import StrategyLegRepository
from app.repositories.strategy_run_repository import StrategyRunRepository
from app.services.instrument_service import InstrumentService


class SubscriptionManager:
    """
    Manages the unified subscription set for active runs sharing a broker connection.
    Computes required strike window (e.g. ±40 strikes from ATM) using InstrumentService.
    """

    def __init__(self, db: Session, gateway: MarketDataGateway, quote_store: Any | None = None):
        self.db = db
        self.gateway = gateway
        self.quote_store = quote_store
        self.run_repo = StrategyRunRepository(db)
        self.leg_repo = StrategyLegRepository(db)
        self.instrument_service = InstrumentService(db)
        self.token_to_symbol: dict[str, str] = {}
        self.symbol_to_token: dict[str, str] = {}

    def get_subscribed_tokens(
        self, active_runs: list[StrategyRun], current_spot: float = DEFAULT_FALLBACK_SPOT
    ) -> list[int]:
        tokens: set[int] = set()

        # Always include NIFTY 50 index token for live spot tracking
        index_token_str = str(NIFTY_INDEX_TOKEN)
        tokens.add(NIFTY_INDEX_TOKEN)
        self.token_to_symbol[index_token_str] = NIFTY_INDEX_SYMBOL
        self.symbol_to_token[NIFTY_INDEX_SYMBOL] = index_token_str

        spot = current_spot
        if self.quote_store:
            live_spot = self.quote_store.get_ltp(NIFTY_INDEX_SYMBOL) or self.quote_store.get_ltp(index_token_str)
            if live_spot and live_spot > 0:
                spot = live_spot

        for run in active_runs:
            # 1. Add all open strategy legs
            open_legs = [l for l in run.legs if l.status in [LegStatus.OPEN, LegStatus.PARTIALLY_CLOSED]]
            for leg in open_legs:
                if leg.instrument_token and leg.instrument_token.isdigit():
                    tok = int(leg.instrument_token)
                    tokens.add(tok)
                    self.token_to_symbol[str(tok)] = leg.tradingsymbol
                    self.symbol_to_token[leg.tradingsymbol] = str(tok)

            # 2. Add ±40 strike window around current ATM using official or synthetic contracts
            window_size = DEFAULT_STRIKE_WINDOW_SIZE
            if run.snapshot:
                window_size = run.snapshot.parameters.get("strike_window_size", DEFAULT_STRIKE_WINDOW_SIZE)

            target_expiry = self.instrument_service.get_following_tuesday_expiry(
                connection=run.broker_connection
            )
            instruments = self.instrument_service.get_option_chain_instruments(
                expiry=target_expiry,
                spot=spot,
                window_size=window_size,
                connection=run.broker_connection,
            )

            for inst in instruments:
                tok_str = inst["instrument_token"]
                sym_str = inst["tradingsymbol"]
                if tok_str.isdigit():
                    tok_int = int(tok_str)
                    tokens.add(tok_int)
                    self.token_to_symbol[tok_str] = sym_str
                    self.symbol_to_token[sym_str] = tok_str

        token_list = list(tokens)
        if token_list:
            self.gateway.subscribe(token_list)
        return token_list
