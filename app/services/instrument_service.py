from datetime import date, datetime, timedelta, timezone
import json
import logging
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.constants import (
    DEFAULT_FALLBACK_SPOT,
    DEFAULT_POSITION_QUANTITY,
    DEFAULT_STRIKE_WINDOW_SIZE,
    NIFTY_INDEX_SYMBOL,
    NIFTY_STRIKE_STEP,
)
from app.domain.enums import BrokerCode, OptionType, TokenStatus
from app.gateways.broker_gateway_factory import BrokerGatewayFactory
from app.models.broker_connection import BrokerConnection
from app.repositories.broker_connection_repository import BrokerConnectionRepository
from app.security import decrypt_credential

logger = logging.getLogger(__name__)


class InstrumentService:
    """
    Fetches and caches Zerodha NFO instruments master.
    Resolves the following Tuesday weekly expiry and the exact ±40 strike
    contracts with official Zerodha instrument_tokens and tradingsymbols.
    """

    def __init__(self, db: Session | None = None, cache_dir: Path | None = None):
        self.db = db
        self.cache_dir = cache_dir or (Path(__file__).resolve().parents[2] / ".cache")
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self._memory_cache: dict[str, Any] = {}

    def _get_cache_file(self) -> Path:
        today_str = datetime.now(timezone.utc).strftime("%Y%m%d")
        return self.cache_dir / f"instruments_nfo_{today_str}.json"

    def fetch_instruments(
        self, connection: BrokerConnection | None = None, force_refresh: bool = False
    ) -> list[dict[str, Any]]:
        cache_file = self._get_cache_file()

        if not force_refresh and cache_file.exists():
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as exc:
                logger.warning("Failed to load instrument cache: %s", exc)

        # If connection is provided and has a valid Kite session, fetch from Zerodha
        if connection and connection.token_status == TokenStatus.VALID:
            try:
                api_key = decrypt_credential(connection.encrypted_api_key_ref)
                access_token = decrypt_credential(connection.encrypted_access_token_ref)
                from kiteconnect import KiteConnect

                kite = KiteConnect(api_key=api_key)
                kite.set_access_token(access_token)

                raw_instruments = kite.instruments(exchange="NFO")
                # Filter only NIFTY options to keep cache lightweight
                nifty_opts = [
                    {
                        "instrument_token": item["instrument_token"],
                        "tradingsymbol": item["tradingsymbol"],
                        "name": item["name"],
                        "strike": float(item["strike"]),
                        "expiry": item["expiry"].strftime("%Y-%m-%d") if isinstance(item["expiry"], (date, datetime)) else str(item["expiry"]),
                        "instrument_type": item["instrument_type"],
                        "lot_size": item.get("lot_size", 50),
                    }
                    for item in raw_instruments
                    if item.get("name") == "NIFTY" and item.get("segment") == "NFO-OPT"
                ]

                with open(cache_file, "w", encoding="utf-8") as f:
                    json.dump(nifty_opts, f)

                return nifty_opts
            except Exception as exc:
                logger.warning("Failed to download instruments from Zerodha: %s", exc)

        return []

    def get_following_tuesday_expiry(
        self, connection: BrokerConnection | None = None, reference_date: date | None = None
    ) -> date:
        """
        Determines the target Tuesday expiry for the strategy.
        According to specifications: entered on Wednesday, held through the following Tuesday expiry.
        """
        ref = reference_date or datetime.now(timezone.utc).date()
        instruments = self.fetch_instruments(connection=connection)

        if instruments:
            # Parse unique Tuesday expiries
            tuesday_expiries = set()
            for item in instruments:
                try:
                    exp = datetime.strptime(item["expiry"], "%Y-%m-%d").date()
                    if exp > ref and exp.weekday() == 1:  # Tuesday is weekday 1
                        tuesday_expiries.add(exp)
                except Exception:
                    continue

            sorted_tuesdays = sorted(list(tuesday_expiries))
            if sorted_tuesdays:
                # If entered Wednesday, the immediately upcoming Tuesday is sorted_tuesdays[0],
                # and the following Tuesday is sorted_tuesdays[1] if available.
                return sorted_tuesdays[1] if len(sorted_tuesdays) > 1 else sorted_tuesdays[0]

        # Synthetic fallback: find next Tuesday + 7 days
        days_ahead = (1 - ref.weekday()) % 7
        if days_ahead == 0:
            days_ahead = 7
        next_tuesday = ref + timedelta(days=days_ahead)
        following_tuesday = next_tuesday + timedelta(days=7)
        return following_tuesday

    def get_option_chain_instruments(
        self,
        expiry: date,
        spot: float = DEFAULT_FALLBACK_SPOT,
        window_size: int = DEFAULT_STRIKE_WINDOW_SIZE,
        connection: BrokerConnection | None = None,
    ) -> list[dict[str, Any]]:
        """
        Returns official Zerodha tokens and symbols for ±window_size strikes around ATM.
        """
        atm_strike = round(spot / NIFTY_STRIKE_STEP) * NIFTY_STRIKE_STEP
        min_strike = atm_strike - (window_size * NIFTY_STRIKE_STEP)
        max_strike = atm_strike + (window_size * NIFTY_STRIKE_STEP)
        exp_str = expiry.strftime("%Y-%m-%d")

        instruments = self.fetch_instruments(connection=connection)
        matched = []

        if instruments:
            for item in instruments:
                if item["expiry"] == exp_str and min_strike <= item["strike"] <= max_strike:
                    matched.append({
                        "instrument_token": str(item["instrument_token"]),
                        "tradingsymbol": item["tradingsymbol"],
                        "strike": item["strike"],
                        "option_type": OptionType.CE if item["instrument_type"] == "CE" else OptionType.PE,
                        "expiry": expiry,
                        "lot_size": item.get("lot_size", DEFAULT_POSITION_QUANTITY),
                    })

        if matched:
            return matched

        # Fallback to realistic synthetic contracts for paper trading / tests
        month_code = expiry.strftime("%b").upper()
        year_code = expiry.strftime("%y")
        day_code = expiry.strftime("%d")

        results = []
        for i in range(-window_size, window_size + 1):
            strike = float(atm_strike + (i * NIFTY_STRIKE_STEP))
            # CE
            ce_symbol = f"NIFTY{year_code}{month_code}{int(strike)}CE"
            ce_token = str(int(strike) * 10 + 1)
            results.append({
                "instrument_token": ce_token,
                "tradingsymbol": ce_symbol,
                "strike": strike,
                "option_type": OptionType.CE,
                "expiry": expiry,
                "lot_size": DEFAULT_POSITION_QUANTITY,
            })
            # PE
            pe_symbol = f"NIFTY{year_code}{month_code}{int(strike)}PE"
            pe_token = str(int(strike) * 10 + 2)
            results.append({
                "instrument_token": pe_token,
                "tradingsymbol": pe_symbol,
                "strike": strike,
                "option_type": OptionType.PE,
                "expiry": expiry,
                "lot_size": DEFAULT_POSITION_QUANTITY,
            })

        return results

    def get_live_market_context(
        self,
        connection: BrokerConnection | None,
        window_size: int = DEFAULT_STRIKE_WINDOW_SIZE,
        target_expiry: date | None = None,
    ) -> dict[str, Any] | None:
        """
        Fetches live NIFTY 50 spot, ATM straddle, Point of Conjunction,
        and option chain candidate strikes with real LTP and OI from Zerodha.
        Returns None if connection is invalid or market data cannot be reached.
        """
        if not connection or connection.token_status != TokenStatus.VALID:
            return None

        try:
            api_key = decrypt_credential(connection.encrypted_api_key_ref)
            access_token = decrypt_credential(connection.encrypted_access_token_ref)
            if not api_key or not access_token:
                return None

            from kiteconnect import KiteConnect
            from app.domain.strategies.base import CandidateStrike
            from app.domain.strategies.positional_strangle import PositionalStrangleStrategy

            kite = KiteConnect(api_key=api_key)
            kite.set_access_token(access_token)

            # 1. Fetch live NIFTY 50 spot price
            spot_quotes = kite.quote([NIFTY_INDEX_SYMBOL])
            spot_data = spot_quotes.get(NIFTY_INDEX_SYMBOL, {})
            last_price = spot_data.get("last_price") or spot_data.get("ohlc", {}).get("close")
            if not last_price:
                return None
            spot = float(last_price)

            # 2. Target expiry (user selected or following Tuesday)
            expiry_to_use = target_expiry or self.get_following_tuesday_expiry(connection=connection)

            # 3. Target option chain instruments
            chain = self.get_option_chain_instruments(
                expiry=expiry_to_use,
                spot=spot,
                window_size=window_size,
                connection=connection,
            )
            if not chain:
                return None

            # 4. Fetch quotes for all chain instruments
            all_symbols = [f"NFO:{item['tradingsymbol']}" for item in chain]
            quotes: dict[str, Any] = {}
            for i in range(0, len(all_symbols), 200):
                chunk = all_symbols[i : i + 200]
                quotes.update(kite.quote(chunk))

            # 5. Calculate ATM straddle range
            atm_strike = round(spot / 50.0) * 50
            atm_ce_ltp = 100.0
            atm_pe_ltp = 100.0

            for item in chain:
                if item["strike"] == atm_strike:
                    key = f"NFO:{item['tradingsymbol']}"
                    q_data = quotes.get(key) or quotes.get(item["tradingsymbol"], {})
                    ltp = float(q_data.get("last_price", 0.0) or 0.0)
                    if item["option_type"] == OptionType.CE and ltp > 0:
                        atm_ce_ltp = ltp
                    elif item["option_type"] == OptionType.PE and ltp > 0:
                        atm_pe_ltp = ltp

            straddle_prem = atm_ce_ltp + atm_pe_ltp
            straddle_lower = spot - straddle_prem
            straddle_upper = spot + straddle_prem

            # 6. Build candidate strikes with real LTP, avg price, and OI
            ce_candidates = []
            pe_candidates = []
            chain_dicts = []

            for item in chain:
                key = f"NFO:{item['tradingsymbol']}"
                q_data = quotes.get(key) or quotes.get(item["tradingsymbol"], {})
                ltp = float(q_data.get("last_price", 0.0) or 0.0)
                avg_price = float(q_data.get("average_price", 0.0) or 0.0)
                oi = float(q_data.get("oi", 0.0) or 0.0)

                cand = CandidateStrike(
                    strike=item["strike"],
                    option_type=item["option_type"],
                    tradingsymbol=item["tradingsymbol"],
                    instrument_token=item["instrument_token"],
                    ltp=ltp,
                    average_price=avg_price,
                    open_interest=oi,
                )
                if item["option_type"] == OptionType.CE:
                    ce_candidates.append(cand)
                else:
                    pe_candidates.append(cand)

                chain_dicts.append({"strike": item["strike"], "open_interest": oi})

            point_of_conjunction = PositionalStrangleStrategy.compute_point_of_conjunction(chain_dicts)

            return {
                "spot": spot,
                "straddle_lower": straddle_lower,
                "straddle_upper": straddle_upper,
                "point_of_conjunction": point_of_conjunction,
                "ce_candidates": ce_candidates,
                "pe_candidates": pe_candidates,
                "quotes": {
                    item["tradingsymbol"]: (
                        quotes.get(f"NFO:{item['tradingsymbol']}", {}).get("last_price")
                        or quotes.get(item["tradingsymbol"], {}).get("last_price", 0.0)
                    )
                    for item in chain
                },
            }
        except Exception as exc:
            logger.warning("Failed to fetch live market context from Zerodha: %s", exc)
            return None


