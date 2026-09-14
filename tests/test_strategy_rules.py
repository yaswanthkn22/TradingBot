from app.domain.enums import ActionReason, OptionType
from app.domain.strategies.base import CandidateStrike, DecisionType
from app.domain.strategies.positional_strangle import PositionalStrangleStrategy
from app.domain.strategies.schemas import PositionalStrangleParameters


def test_straddle_range_and_safety():
    strategy = PositionalStrangleStrategy()
    spot = 25000.0
    atm_ce_ltp = 100.0
    atm_pe_ltp = 80.0

    lower, upper = strategy.compute_straddle_range(spot, atm_ce_ltp, atm_pe_ltp)
    assert lower == 24820.0
    assert upper == 25180.0

    # CE strike 25150 is INSIDE upper bound 25180 -> unsafe
    safe_ce_bad, reason = strategy.is_strike_safe(25150.0, OptionType.CE, spot, lower, upper)
    assert not safe_ce_bad
    assert "inside ATM straddle upper range" in reason

    # CE strike 25200 is OUTSIDE upper bound 25180 -> safe
    safe_ce_ok, _ = strategy.is_strike_safe(25200.0, OptionType.CE, spot, lower, upper)
    assert safe_ce_ok

    # PE strike 24850 is INSIDE lower bound 24820 -> unsafe
    safe_pe_bad, reason = strategy.is_strike_safe(24850.0, OptionType.PE, spot, lower, upper)
    assert not safe_pe_bad
    assert "inside ATM straddle lower range" in reason

    # PE strike 24800 is OUTSIDE lower bound 24820 -> safe
    safe_pe_ok, _ = strategy.is_strike_safe(24800.0, OptionType.PE, spot, lower, upper)
    assert safe_pe_ok


def test_point_of_conjunction():
    strategy = PositionalStrangleStrategy()
    quotes = [
        {"strike": 25000.0, "open_interest": 1000.0},
        {"strike": 25000.0, "open_interest": 1500.0},  # total 25000 = 2500
        {"strike": 25200.0, "open_interest": 3000.0},
        {"strike": 25200.0, "open_interest": 2000.0},  # total 25200 = 5000 (highest)
        {"strike": 25300.0, "open_interest": 1200.0},
    ]
    conjunction = strategy.compute_point_of_conjunction(quotes)
    assert conjunction == 25200.0

    # If conjunction is 25200 and spot is 25000 (conjunction >= spot):
    # Short CE must not be <= 25200
    safe_ce_conj, _ = strategy.is_strike_safe(
        25200.0, OptionType.CE, spot=25000.0, straddle_lower=24800.0, straddle_upper=25100.0, point_of_conjunction=25200.0
    )
    assert not safe_ce_conj

    safe_ce_valid, _ = strategy.is_strike_safe(
        25250.0, OptionType.CE, spot=25000.0, straddle_lower=24800.0, straddle_upper=25100.0, point_of_conjunction=25200.0
    )
    assert safe_ce_valid


def test_losing_leg_day_average_price_rule():
    strategy = PositionalStrangleStrategy()
    # Market price 25.0 > day average 20.0 -> adverse / dangerous
    assert strategy.is_losing_leg_adverse(25.0, 20.0)
    # Market price 18.0 <= day average 20.0 -> not adverse
    assert not strategy.is_losing_leg_adverse(18.0, 20.0)


def test_candidate_selection():
    strategy = PositionalStrangleStrategy()
    spot = 25000.0
    straddle_lower = 24800.0
    straddle_upper = 25150.0

    candidates = [
        # Unsafe (inside straddle range)
        CandidateStrike(strike=25100.0, option_type=OptionType.CE, tradingsymbol="NIFTY25100CE", instrument_token="1", ltp=15.0),
        # Safe, premium = 12.0
        CandidateStrike(strike=25200.0, option_type=OptionType.CE, tradingsymbol="NIFTY25200CE", instrument_token="2", ltp=12.0),
        # Safe, premium = 10.0
        CandidateStrike(strike=25250.0, option_type=OptionType.CE, tradingsymbol="NIFTY25250CE", instrument_token="3", ltp=10.0),
    ]

    # Target premium is 10.5 -> candidate 25250 (error 0.5) is better than 25200 (error 1.5)
    best = strategy.select_best_rebalance_candidate(
        candidates, target_premium=10.5, spot=spot, straddle_lower=straddle_lower, straddle_upper=straddle_upper
    )
    assert best is not None
    assert best.strike == 25250.0


def test_trailing_stop_and_overall_stop_evaluation():
    strategy = PositionalStrangleStrategy()
    params = PositionalStrangleParameters()
    params = PositionalStrangleParameters(
        short_ce_strike=25200.0,
        short_pe_strike=24800.0,
        ce_hedge_strike=25600.0,
        pe_hedge_strike=24400.0,
    )

    # 1. Normal state: Initial = 100, current = 90 -> profit 10 pts -> NO_ACTION
    dec = strategy.evaluate({
        "parameters": params,
        "ce_ltp": 45.0,
        "pe_ltp": 45.0,
        "initial_combined_premium": 100.0,
        "trailing_active": False,
        "rebalance_count": 0,
    })
    assert dec.decision_type == DecisionType.NO_ACTION

    # 2. Overall Stop Loss: Initial = 100, current = 130 -> adverse 30 pts >= 25 pts SL
    dec_sl = strategy.evaluate({
        "parameters": params,
        "ce_ltp": 80.0,
        "pe_ltp": 50.0,
        "initial_combined_premium": 100.0,
        "trailing_active": False,
        "rebalance_count": 0,
    })
    assert dec_sl.decision_type == DecisionType.EXIT
    assert dec_sl.action_reason == ActionReason.OVERALL_STOP_LOSS

    # 3. Trailing Stop active: Floor locked at 35.0, current profit dropped to 30.0 -> EXIT
    dec_trail = strategy.evaluate({
        "parameters": params,
        "ce_ltp": 35.0,
        "pe_ltp": 35.0,  # current combined = 70, profit = 30 pts
        "initial_combined_premium": 100.0,
        "trailing_active": True,
        "trailing_floor_points": 35.0,
        "rebalance_count": 0,
    })
    assert dec_trail.decision_type == DecisionType.EXIT
    assert dec_trail.action_reason == ActionReason.TRAILING_STOP


def test_parse_strike_and_type_formats():
    from app.domain.enums import OptionType
    from app.services.risk_service import parse_strike_and_type

    # Underscore syntax
    stk1, opt1 = parse_strike_and_type("NIFTY_25000_CE")
    assert stk1 == 25000.0 and opt1 == OptionType.CE

    stk2, opt2 = parse_strike_and_type("NIFTY_24750_PE")
    assert stk2 == 24750.0 and opt2 == OptionType.PE

    # Zerodha monthly syntax
    stk3, opt3 = parse_strike_and_type("NIFTY24OCT25200CE")
    assert stk3 == 25200.0 and opt3 == OptionType.CE

    # Zerodha weekly syntax
    stk4, opt4 = parse_strike_and_type("NIFTY2692224600PE")
    assert stk4 == 24600.0 and opt4 == OptionType.PE


