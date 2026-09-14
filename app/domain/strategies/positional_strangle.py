from typing import Any

from app.domain.enums import ActionReason, OptionType
from app.domain.strategies.base import (
    CandidateStrike,
    DecisionType,
    Strategy,
    StrategyDecision,
)
from app.domain.strategies.schemas import PositionalStrangleParameters


class PositionalStrangleStrategy(Strategy):
    CODE = "NIFTY_POSITIONAL_STRANGLE"

    @classmethod
    def code(cls) -> str:
        return cls.CODE

    def validate_configuration(self, parameters: dict[str, Any]) -> PositionalStrangleParameters:
        return PositionalStrangleParameters.model_validate(parameters)

    @staticmethod
    def compute_straddle_range(spot: float, atm_ce_ltp: float, atm_pe_ltp: float) -> tuple[float, float]:
        straddle_premium = atm_ce_ltp + atm_pe_ltp
        lower_bound = spot - straddle_premium
        upper_bound = spot + straddle_premium
        return lower_bound, upper_bound

    @staticmethod
    def compute_point_of_conjunction(chain_quotes: list[dict[str, Any]]) -> float | None:
        """
        Calculates Point of Conjunction (strike with maximum combined OI = CE OI + PE OI).
        """
        strike_oi: dict[float, float] = {}
        for q in chain_quotes:
            strike = float(q.get("strike", 0.0))
            oi = float(q.get("open_interest", 0.0) or 0.0)
            if strike > 0:
                strike_oi[strike] = strike_oi.get(strike, 0.0) + oi

        if not strike_oi:
            return None
        return max(strike_oi.items(), key=lambda item: item[1])[0]

    @staticmethod
    def is_strike_safe(
        strike: float,
        option_type: OptionType,
        spot: float,
        straddle_lower: float,
        straddle_upper: float,
        point_of_conjunction: float | None = None,
    ) -> tuple[bool, str | None]:
        # Rule 1: Outside combined straddle premium boundary
        if option_type == OptionType.CE:
            if strike <= straddle_upper:
                return False, f"CE strike {strike} is inside ATM straddle upper range {straddle_upper:.1f}"
        elif option_type == OptionType.PE:
            if strike >= straddle_lower:
                return False, f"PE strike {strike} is inside ATM straddle lower range {straddle_lower:.1f}"

        # Rule 2: Outside Point of Conjunction (max combined OI) boundary
        if point_of_conjunction is not None:
            if option_type == OptionType.CE:
                if point_of_conjunction >= spot and strike <= point_of_conjunction:
                    return False, f"CE strike {strike} is inside conjunction restricted zone <= {point_of_conjunction}"
            elif option_type == OptionType.PE:
                if point_of_conjunction <= spot and strike >= point_of_conjunction:
                    return False, f"PE strike {strike} is inside conjunction restricted zone >= {point_of_conjunction}"

        return True, None

    @staticmethod
    def is_losing_leg_adverse(losing_leg_ltp: float, losing_leg_day_avg: float | None) -> bool:
        """
        Rule 3: If current price of the losing leg is above its current-day market average price,
        the leg is deteriorating and dangerous.
        """
        if losing_leg_day_avg and losing_leg_day_avg > 0:
            return losing_leg_ltp > losing_leg_day_avg
        return False

    def select_best_rebalance_candidate(
        self,
        candidates: list[CandidateStrike],
        target_premium: float,
        spot: float,
        straddle_lower: float,
        straddle_upper: float,
        point_of_conjunction: float | None = None,
    ) -> CandidateStrike | None:
        evaluated: list[CandidateStrike] = []
        for c in candidates:
            safe, reason = self.is_strike_safe(
                c.strike,
                c.option_type,
                spot,
                straddle_lower,
                straddle_upper,
                point_of_conjunction,
            )
            c.is_safe = safe
            c.rejection_reason = reason
            c.imbalance_error = abs(c.ltp - target_premium)
            if safe:
                evaluated.append(c)

        if not evaluated:
            return None

        # Sort by minimum error to target premium
        evaluated.sort(key=lambda x: x.imbalance_error)
        return evaluated[0]

    def build_entry_plan(self, context: dict[str, Any]) -> dict[str, Any]:
        """
        Constructs initial plan for short CE, short PE, and mandatory hedges.
        """
        params: PositionalStrangleParameters = context["parameters"]
        spot: float = float(context["spot"])
        straddle_lower: float = float(context["straddle_lower"])
        straddle_upper: float = float(context["straddle_upper"])
        point_of_conjunction: float | None = context.get("point_of_conjunction")
        ce_candidates: list[CandidateStrike] = context.get("ce_candidates", [])
        pe_candidates: list[CandidateStrike] = context.get("pe_candidates", [])

        # Resolve all 4 legs explicitly configured by user
        chosen_ce = next(
            (
                c for c in ce_candidates
                if abs(c.strike - params.short_ce_strike) < 0.1
                or (params.short_ce_instrument and c.tradingsymbol == params.short_ce_instrument)
            ),
            None,
        )
        if not chosen_ce:
            raise ValueError(
                f"Short CE strike {params.short_ce_strike} not found in available option contracts for target expiry"
            )

        chosen_pe = next(
            (
                c for c in pe_candidates
                if abs(c.strike - params.short_pe_strike) < 0.1
                or (params.short_pe_instrument and c.tradingsymbol == params.short_pe_instrument)
            ),
            None,
        )
        if not chosen_pe:
            raise ValueError(
                f"Short PE strike {params.short_pe_strike} not found in available option contracts for target expiry"
            )

        chosen_ce_hedge = next(
            (
                c for c in ce_candidates
                if abs(c.strike - params.ce_hedge_strike) < 0.1
                or (params.ce_hedge_instrument and c.tradingsymbol == params.ce_hedge_instrument)
            ),
            None,
        )
        if not chosen_ce_hedge:
            raise ValueError(
                f"CE hedge strike {params.ce_hedge_strike} not found in available option contracts for target expiry"
            )

        chosen_pe_hedge = next(
            (
                c for c in pe_candidates
                if abs(c.strike - params.pe_hedge_strike) < 0.1
                or (params.pe_hedge_instrument and c.tradingsymbol == params.pe_hedge_instrument)
            ),
            None,
        )
        if not chosen_pe_hedge:
            raise ValueError(
                f"PE hedge strike {params.pe_hedge_strike} not found in available option contracts for target expiry"
            )

        return {
            "short_ce": chosen_ce,
            "short_pe": chosen_pe,
            "hedge_ce": chosen_ce_hedge,
            "hedge_pe": chosen_pe_hedge,
            "quantity": params.position_quantity,
            "ce_hedge_quantity": params.ce_hedge_quantity,
            "pe_hedge_quantity": params.pe_hedge_quantity,
            "ce_hedge_instrument": chosen_ce_hedge.tradingsymbol,
            "pe_hedge_instrument": chosen_pe_hedge.tradingsymbol,
        }

    def evaluate(self, context: dict[str, Any]) -> StrategyDecision:
        params: PositionalStrangleParameters = context["parameters"]
        ce_ltp: float = float(context.get("ce_ltp", 0.0))
        pe_ltp: float = float(context.get("pe_ltp", 0.0))
        ce_ref_price: float | None = context.get("ce_ref_price")
        pe_ref_price: float | None = context.get("pe_ref_price")
        ce_day_avg: float | None = context.get("ce_day_avg")
        pe_day_avg: float | None = context.get("pe_day_avg")
        initial_combined: float = float(context.get("initial_combined_premium", 0.0))
        trailing_active: bool = bool(context.get("trailing_active", False))
        trailing_floor_points: float = float(context.get("trailing_floor_points", -params.overall_stop_loss_points))
        rebalance_count: int = int(context.get("rebalance_count", 0))

        current_combined = ce_ltp + pe_ltp
        profit_points = initial_combined - current_combined
        adverse_points = current_combined - initial_combined

        # 1. Critical Risk Check: Overall Stop Loss (e.g. 25 points adverse movement)
        if adverse_points >= params.overall_stop_loss_points:
            return StrategyDecision(
                decision_type=DecisionType.EXIT,
                action_reason=ActionReason.OVERALL_STOP_LOSS,
                message=f"Combined premium adverse movement reached {adverse_points:.1f} pts >= SL {params.overall_stop_loss_points} pts",
                details={"current_combined": current_combined, "adverse_points": adverse_points},
            )

        # 2. Critical Risk Check: Trailing Stop
        if trailing_active and profit_points <= trailing_floor_points:
            return StrategyDecision(
                decision_type=DecisionType.EXIT,
                action_reason=ActionReason.TRAILING_STOP,
                message=f"Current profit {profit_points:.1f} pts breached trailing floor {trailing_floor_points:.1f} pts",
                details={"profit_points": profit_points, "floor": trailing_floor_points},
            )

        # 3. Critical Risk Check: Individual Leg Stop Loss (+50% from reference)
        leg_stop_mult = 1.0 + (params.individual_leg_stop_loss_percentage / 100.0)
        if ce_ref_price and ce_ltp >= ce_ref_price * leg_stop_mult:
            return StrategyDecision(
                decision_type=DecisionType.REBALANCE if rebalance_count < params.maximum_rebalances else DecisionType.EXIT,
                action_reason=ActionReason.INDIVIDUAL_LEG_STOP,
                message=f"CE leg price {ce_ltp:.1f} breached individual 50% SL from {ce_ref_price:.1f}",
                details={"breached_leg": "CE", "ltp": ce_ltp, "reference": ce_ref_price},
            )
        if pe_ref_price and pe_ltp >= pe_ref_price * leg_stop_mult:
            return StrategyDecision(
                decision_type=DecisionType.REBALANCE if rebalance_count < params.maximum_rebalances else DecisionType.EXIT,
                action_reason=ActionReason.INDIVIDUAL_LEG_STOP,
                message=f"PE leg price {pe_ltp:.1f} breached individual 50% SL from {pe_ref_price:.1f}",
                details={"breached_leg": "PE", "ltp": pe_ltp, "reference": pe_ref_price},
            )

        # 4. Premium Imbalance Check (default 40%)
        higher = max(ce_ltp, pe_ltp)
        lower = min(ce_ltp, pe_ltp)
        if higher > 0:
            imbalance_percent = ((higher - lower) / higher) * 100.0
            if imbalance_percent >= params.imbalance_threshold:
                if rebalance_count >= params.maximum_rebalances:
                    return StrategyDecision(
                        decision_type=DecisionType.NO_ACTION,
                        action_reason=ActionReason.PREMIUM_IMBALANCE,
                        message="Imbalance threshold reached but maximum rebalances already exhausted",
                    )

                is_ce_losing = ce_ltp > pe_ltp
                losing_leg_type = OptionType.CE if is_ce_losing else OptionType.PE
                winning_leg_type = OptionType.PE if is_ce_losing else OptionType.CE
                losing_ltp = ce_ltp if is_ce_losing else pe_ltp
                losing_avg = ce_day_avg if is_ce_losing else pe_day_avg

                # Rule 3: Check day average price condition on losing leg
                losing_adverse = self.is_losing_leg_adverse(losing_ltp, losing_avg)

                return StrategyDecision(
                    decision_type=DecisionType.REBALANCE,
                    action_reason=ActionReason.PREMIUM_IMBALANCE,
                    message=f"Premium imbalance reached {imbalance_percent:.1f}% (threshold {params.imbalance_threshold}%)",
                    details={
                        "imbalance_percent": imbalance_percent,
                        "losing_leg": losing_leg_type.value,
                        "winning_leg": winning_leg_type.value,
                        "losing_adverse": losing_adverse,
                        "target_premium": losing_ltp,
                    },
                )

        return StrategyDecision(
            decision_type=DecisionType.NO_ACTION,
            action_reason=ActionReason.ENTRY,
            message="Market state within normal operating boundaries",
        )

    def build_exit_plan(self, context: dict[str, Any], reason: ActionReason) -> dict[str, Any]:
        return {
            "action_reason": reason,
            "close_all": True,
        }

