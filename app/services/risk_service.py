import re
import time
from typing import Any
import uuid

from sqlalchemy.orm import Session

from app.constants import (
    DEFAULT_FALLBACK_SPOT,
    NIFTY_INDEX_SYMBOL,
    NIFTY_INDEX_TOKEN,
    NIFTY_STRIKE_STEP,
)
from app.domain.enums import ActionReason, LegStatus, LegType, OptionType
from app.domain.strategies.base import CandidateStrike, DecisionType, StrategyDecision
from app.domain.strategies.positional_strangle import PositionalStrangleStrategy
from app.domain.strategies.schemas import PositionalStrangleParameters
from app.domain.strategies.strategy_factory import StrategyFactory
from app.engine.quote_store import QuoteStore
from app.repositories.strategy_leg_repository import StrategyLegRepository
from app.repositories.strategy_run_repository import StrategyRunRepository


def parse_strike_and_type(tradingsymbol: str) -> tuple[float | None, OptionType | None]:
    if not tradingsymbol:
        return None, None
    if "_" in tradingsymbol:
        parts = tradingsymbol.split("_")
        try:
            strike = float(parts[1])
            opt_type = OptionType.CE if parts[-1].upper() == "CE" else OptionType.PE
            return strike, opt_type
        except Exception:
            pass
    m = re.search(r"(\d{4,5})\s*[_]?(CE|PE)$", tradingsymbol, re.IGNORECASE)
    if m:
        strike = float(m.group(1))
        opt_type = OptionType.CE if m.group(2).upper() == "CE" else OptionType.PE
        return strike, opt_type
    return None, None


class RiskService:
    def __init__(self, db: Session, quote_store: QuoteStore):
        self.db = db
        self.quote_store = quote_store
        self.runs = StrategyRunRepository(db)
        self.legs = StrategyLegRepository(db)
        self._last_rebalance_eval_time: dict[uuid.UUID, float] = {}

    def evaluate_critical_risk(
        self,
        run_id: uuid.UUID,
        initial_combined_premium: float,
        trailing_active: bool,
        trailing_floor_points: float,
    ) -> StrategyDecision:
        """
        Critical risk checks evaluated on every tick batch:
        1. Overall stop loss (+25 pts adverse)
        2. Trailing stop floor breach
        3. Individual leg stop loss (+50% increase)
        """
        run = self.runs.get_by_id(run_id)
        if not run or not run.snapshot:
            return StrategyDecision(decision_type=DecisionType.NO_ACTION, action_reason=ActionReason.ENTRY)

        params = PositionalStrangleParameters.model_validate(run.snapshot.parameters)
        strategy = StrategyFactory.get(run.strategy_code)

        open_legs = self.legs.get_open_legs(run.id)
        short_ce = next((l for l in open_legs if l.leg_type == LegType.SHORT_CE), None)
        short_pe = next((l for l in open_legs if l.leg_type == LegType.SHORT_PE), None)

        if not short_ce or not short_pe:
            return StrategyDecision(decision_type=DecisionType.NO_ACTION, action_reason=ActionReason.ENTRY)

        ce_quote = self.quote_store.get_by_symbol(short_ce.tradingsymbol)
        pe_quote = self.quote_store.get_by_symbol(short_pe.tradingsymbol)

        ce_ltp = ce_quote.last_price if ce_quote else (short_ce.entry_reference_price or 50.0)
        pe_ltp = pe_quote.last_price if pe_quote else (short_pe.entry_reference_price or 50.0)
        ce_day_avg = ce_quote.average_price if ce_quote else 0.0
        pe_day_avg = pe_quote.average_price if pe_quote else 0.0

        decision = strategy.evaluate({
            "parameters": params,
            "ce_ltp": ce_ltp,
            "pe_ltp": pe_ltp,
            "ce_ref_price": short_ce.entry_reference_price,
            "pe_ref_price": short_pe.entry_reference_price,
            "ce_day_avg": ce_day_avg,
            "pe_day_avg": pe_day_avg,
            "initial_combined_premium": initial_combined_premium,
            "trailing_active": trailing_active,
            "trailing_floor_points": trailing_floor_points,
            "rebalance_count": len(run.rebalance_actions),
        })

        # Return immediately if an EXIT is required
        if decision.decision_type == DecisionType.EXIT:
            return decision

        return decision

    def evaluate_rebalance(
        self,
        run_id: uuid.UUID,
        spot: float = DEFAULT_FALLBACK_SPOT,
    ) -> StrategyDecision:
        """
        Rebalance check evaluated at most once per second.
        Checks 40% imbalance and evaluates safe candidate strikes from the ±40 strike window.
        """
        now_ts = time.time()
        last_eval = self._last_rebalance_eval_time.get(run_id, 0.0)
        if (now_ts - last_eval) < 1.0:
            return StrategyDecision(decision_type=DecisionType.NO_ACTION, action_reason=ActionReason.ENTRY)

        self._last_rebalance_eval_time[run_id] = now_ts

        run = self.runs.get_by_id(run_id)
        if not run or not run.snapshot:
            return StrategyDecision(decision_type=DecisionType.NO_ACTION, action_reason=ActionReason.ENTRY)

        # Resolve live spot from QuoteStore if available
        live_spot = self.quote_store.get_ltp(NIFTY_INDEX_SYMBOL) or self.quote_store.get_ltp(str(NIFTY_INDEX_TOKEN))
        if live_spot and live_spot > 0:
            spot = live_spot

        params = PositionalStrangleParameters.model_validate(run.snapshot.parameters)
        strategy: PositionalStrangleStrategy = StrategyFactory.get(run.strategy_code)

        open_legs = self.legs.get_open_legs(run.id)
        short_ce = next((l for l in open_legs if l.leg_type == LegType.SHORT_CE), None)
        short_pe = next((l for l in open_legs if l.leg_type == LegType.SHORT_PE), None)

        if not short_ce or not short_pe:
            return StrategyDecision(decision_type=DecisionType.NO_ACTION, action_reason=ActionReason.ENTRY)

        ce_quote = self.quote_store.get_by_symbol(short_ce.tradingsymbol)
        pe_quote = self.quote_store.get_by_symbol(short_pe.tradingsymbol)

        ce_ltp = ce_quote.last_price if ce_quote else (short_ce.entry_reference_price or 50.0)
        pe_ltp = pe_quote.last_price if pe_quote else (short_pe.entry_reference_price or 50.0)

        # Imbalance check
        higher = max(ce_ltp, pe_ltp)
        lower = min(ce_ltp, pe_ltp)
        if higher <= 0:
            return StrategyDecision(decision_type=DecisionType.NO_ACTION, action_reason=ActionReason.ENTRY)

        imbalance_percent = ((higher - lower) / higher) * 100.0
        if imbalance_percent < params.imbalance_threshold:
            return StrategyDecision(decision_type=DecisionType.NO_ACTION, action_reason=ActionReason.ENTRY)

        if len(run.rebalance_actions) >= params.maximum_rebalances:
            return StrategyDecision(
                decision_type=DecisionType.NO_ACTION,
                action_reason=ActionReason.PREMIUM_IMBALANCE,
                message="Maximum rebalances reached",
            )

        # Winning leg is the cheaper leg
        winning_is_ce = ce_ltp < pe_ltp
        winning_leg = short_ce if winning_is_ce else short_pe
        losing_leg = short_pe if winning_is_ce else short_ce
        losing_ltp = pe_ltp if winning_is_ce else ce_ltp
        losing_quote = pe_quote if winning_is_ce else ce_quote
        losing_day_avg = losing_quote.average_price if losing_quote else 0.0

        all_quotes = self.quote_store.get_all_quotes()
        atm_strike = round(spot / NIFTY_STRIKE_STEP) * NIFTY_STRIKE_STEP
        atm_ce_ltp = 100.0
        atm_pe_ltp = 100.0

        for q in all_quotes:
            stk, opt = parse_strike_and_type(q.tradingsymbol)
            if stk == atm_strike:
                if opt == OptionType.CE:
                    atm_ce_ltp = q.last_price
                elif opt == OptionType.PE:
                    atm_pe_ltp = q.last_price

        straddle_lower, straddle_upper = strategy.compute_straddle_range(spot, atm_ce_ltp, atm_pe_ltp)

        chain_dicts = []
        for q in all_quotes:
            stk, _ = parse_strike_and_type(q.tradingsymbol)
            if stk is not None and stk > 0:
                chain_dicts.append({"strike": stk, "open_interest": q.open_interest})
        point_of_conjunction = strategy.compute_point_of_conjunction(chain_dicts)

        # Build candidate strikes from quote store
        opt_type = OptionType.CE if winning_is_ce else OptionType.PE
        candidates = []
        for q in all_quotes:
            stk, parsed_type = parse_strike_and_type(q.tradingsymbol)
            if parsed_type == opt_type and stk is not None and stk > 0:
                candidates.append(
                    CandidateStrike(
                        strike=stk,
                        option_type=opt_type,
                        tradingsymbol=q.tradingsymbol,
                        instrument_token=q.instrument_token,
                        ltp=q.last_price,
                        average_price=q.average_price,
                        open_interest=q.open_interest,
                    )
                )

        best_cand = strategy.select_best_rebalance_candidate(
            candidates,
            target_premium=losing_ltp,
            spot=spot,
            straddle_lower=straddle_lower,
            straddle_upper=straddle_upper,
            point_of_conjunction=point_of_conjunction,
        )

        if not best_cand:
            return StrategyDecision(
                decision_type=DecisionType.NO_ACTION,
                action_reason=ActionReason.PREMIUM_IMBALANCE,
                message="No safe replacement candidate strike found satisfying all 3 structural rules",
            )

        return StrategyDecision(
            decision_type=DecisionType.REBALANCE,
            action_reason=ActionReason.PREMIUM_IMBALANCE,
            message=f"Rebalance triggered at {imbalance_percent:.1f}% imbalance",
            details={
                "old_leg_id": winning_leg.id,
                "new_candidate": best_cand,
                "imbalance_percent": imbalance_percent,
            },
        )

