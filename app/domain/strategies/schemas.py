from pydantic import BaseModel, Field, field_validator, model_validator

from app.constants import (
    DEFAULT_IMBALANCE_THRESHOLD,
    DEFAULT_INDIVIDUAL_LEG_STOP_LOSS_PERCENTAGE,
    DEFAULT_MAXIMUM_REBALANCES,
    DEFAULT_ORDER_RETRY_COUNT,
    DEFAULT_OVERALL_STOP_LOSS_POINTS,
    DEFAULT_POSITION_QUANTITY,
    DEFAULT_STRIKE_WINDOW_SIZE,
    DEFAULT_TARGET_POINTS,
    DEFAULT_TRAILING_ACTIVATION_PERCENTAGE,
    DEFAULT_TRAILING_ACTIVATION_POINTS,
    DEFAULT_TRAILING_LOCK_PERCENTAGE,
    NIFTY_UNDERLYING_NAME,
)


class PositionalStrangleParameters(BaseModel):
    # Underlying & Schedule
    underlying: str = Field(default=NIFTY_UNDERLYING_NAME, description="Underlying index")
    expiry_rule: str = Field(
        default="FOLLOWING_TUESDAY",
        description="Target expiry rule: FOLLOWING_TUESDAY, CURRENT_WEEK, or SPECIFIC_DATE",
    )
    selected_expiry_date: str | None = Field(
        default=None, description="Explicit target expiry date (YYYY-MM-DD) if chosen by user"
    )
    entry_day: str = Field(default="WEDNESDAY", description="Scheduled entry day")
    entry_time: str = Field(default="09:30", description="Scheduled entry time (HH:MM)")

    # Execution Mode & Sizing
    position_quantity: int = Field(
        default=DEFAULT_POSITION_QUANTITY, gt=0, description="Quantity in units (e.g. 50 for 1 lot)"
    )
    live_or_paper_mode: str = Field(
        default="PAPER", description="Execution mode: PAPER or LIVE"
    )
    strike_window_size: int = Field(
        default=DEFAULT_STRIKE_WINDOW_SIZE,
        ge=5,
        le=100,
        description="Number of strikes above and below ATM to evaluate and stream",
    )

    # Mandatory Leg Strikes Decided by User
    short_ce_strike: float = Field(
        ..., gt=0, description="Mandatory Short CE strike price decided by user (e.g. 25200)"
    )
    short_pe_strike: float = Field(
        ..., gt=0, description="Mandatory Short PE strike price decided by user (e.g. 24800)"
    )
    short_ce_instrument: str | None = Field(
        default=None, description="Optional explicit short CE tradingsymbol (e.g. NIFTY2692225200CE)"
    )
    short_pe_instrument: str | None = Field(
        default=None, description="Optional explicit short PE tradingsymbol (e.g. NIFTY2692224800PE)"
    )

    # Mandatory Protective Hedges Decided by User
    ce_hedge_strike: float = Field(
        ..., gt=0, description="Mandatory protective CE hedge strike price (e.g. 25600)"
    )
    pe_hedge_strike: float = Field(
        ..., gt=0, description="Mandatory protective PE hedge strike price (e.g. 24400)"
    )
    ce_hedge_instrument: str | None = Field(
        default=None, description="Optional explicit CE protective hedge tradingsymbol"
    )
    pe_hedge_instrument: str | None = Field(
        default=None, description="Optional explicit PE protective hedge tradingsymbol"
    )
    ce_hedge_quantity: int = Field(
        default=DEFAULT_POSITION_QUANTITY, gt=0, description="Hedge CE quantity, must match or exceed short quantity"
    )
    pe_hedge_quantity: int = Field(
        default=DEFAULT_POSITION_QUANTITY, gt=0, description="Hedge PE quantity, must match or exceed short quantity"
    )

    # Target & Stop Loss Rules
    target_points: float = Field(
        default=DEFAULT_TARGET_POINTS, gt=0, description="Target premium decay in points (default 50 pts)"
    )
    overall_stop_loss_points: float = Field(
        default=DEFAULT_OVERALL_STOP_LOSS_POINTS, gt=0, description="Combined premium adverse stop loss in points (25 pts)"
    )
    trailing_activation_percentage: float = Field(
        default=80.0,
        gt=0,
        le=100,
        description="Percentage of target points to activate trailing stop (80% of target)",
    )
    trailing_activation_points: float = Field(
        default=DEFAULT_TRAILING_ACTIVATION_POINTS,
        gt=0,
        description="Profit points at which trailing stop activates (auto-calculated from target * trailing_activation_percentage)",
    )
    trailing_lock_percentage: float = Field(
        default=DEFAULT_TRAILING_LOCK_PERCENTAGE,
        gt=0,
        le=100,
        description="Percentage of peak profit locked as floor once activated (80%)",
    )
    individual_leg_stop_loss_percentage: float = Field(
        default=DEFAULT_INDIVIDUAL_LEG_STOP_LOSS_PERCENTAGE,
        gt=0,
        description="Percentage increase in leg premium that triggers individual stop (50%)",
    )

    # Imbalance & Rebalancing Rules
    imbalance_threshold: float = Field(
        default=DEFAULT_IMBALANCE_THRESHOLD,
        gt=0,
        le=100,
        description="Premium difference percentage triggering rebalance (default 40%)",
    )
    maximum_rebalances: int = Field(
        default=DEFAULT_MAXIMUM_REBALANCES, ge=0, description="Maximum rebalances permitted per strategy run"
    )
    order_retry_count: int = Field(
        default=DEFAULT_ORDER_RETRY_COUNT, ge=0, le=5, description="Maximum bounded retries on failed orders"
    )

    @field_validator("ce_hedge_quantity")
    @classmethod
    def validate_ce_hedge(cls, v, info):
        qty = info.data.get("position_quantity", 0)
        if v < qty:
            raise ValueError(f"CE hedge quantity ({v}) must be at least short position quantity ({qty})")
        return v

    @field_validator("pe_hedge_quantity")
    @classmethod
    def validate_pe_hedge(cls, v, info):
        qty = info.data.get("position_quantity", 0)
        if v < qty:
            raise ValueError(f"PE hedge quantity ({v}) must be at least short position quantity ({qty})")
        return v

    @model_validator(mode="after")
    def validate_strikes_and_trailing(self) -> "PositionalStrangleParameters":
        if self.short_ce_strike <= self.short_pe_strike:
            raise ValueError(
                f"Short CE strike ({self.short_ce_strike}) must be strictly greater than Short PE strike ({self.short_pe_strike})"
            )
        if self.ce_hedge_strike <= self.short_ce_strike:
            raise ValueError(
                f"CE hedge strike ({self.ce_hedge_strike}) must be further OTM (strictly greater than) Short CE strike ({self.short_ce_strike})"
            )
        if self.pe_hedge_strike >= self.short_pe_strike:
            raise ValueError(
                f"PE hedge strike ({self.pe_hedge_strike}) must be further OTM (strictly less than) Short PE strike ({self.short_pe_strike})"
            )

        # If trailing_activation_points was not customized or equals default, synchronize with target * %
        expected_act = round(self.target_points * (self.trailing_activation_percentage / 100.0), 2)
        if abs(self.trailing_activation_points - DEFAULT_TRAILING_ACTIVATION_POINTS) < 0.01 and abs(self.target_points - DEFAULT_TARGET_POINTS) > 0.01:
            self.trailing_activation_points = expected_act
        return self
