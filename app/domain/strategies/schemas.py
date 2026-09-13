from pydantic import BaseModel, Field, field_validator


class PositionalStrangleParameters(BaseModel):
    underlying: str = Field(default="NIFTY", description="Underlying index")
    expiry_rule: str = Field(default="FOLLOWING_TUESDAY", description="Target expiry rule")
    entry_day: str = Field(default="WEDNESDAY", description="Scheduled entry day")
    entry_time: str = Field(default="09:30", description="Scheduled entry time (HH:MM)")
    strike_window_size: int = Field(
        default=40,
        ge=5,
        le=100,
        description="Number of strikes above and below ATM to evaluate and stream",
    )
    position_quantity: int = Field(default=50, gt=0, description="Quantity in units (e.g. 50 for 1 lot)")
    target_points: float = Field(
        default=50.0, gt=0, description="Target premium decay in points (50 pts)"
    )
    overall_stop_loss_points: float = Field(
        default=25.0, gt=0, description="Combined premium adverse stop loss in points (25 pts)"
    )
    trailing_activation_points: float = Field(
        default=40.0,
        gt=0,
        description="Profit points at which trailing stop activates (80% of 50-pt target = 40 pts)",
    )
    trailing_lock_percentage: float = Field(
        default=80.0,
        gt=0,
        le=100,
        description="Percentage of peak profit locked as floor (80%)",
    )
    individual_leg_stop_loss_percentage: float = Field(
        default=50.0,
        gt=0,
        description="Percentage increase in leg premium that triggers individual stop (50%)",
    )
    imbalance_threshold: float = Field(
        default=40.0,
        gt=0,
        le=100,
        description="Premium difference percentage triggering rebalance (default 40%)",
    )
    maximum_rebalances: int = Field(
        default=5, ge=0, description="Maximum rebalances permitted per strategy run"
    )
    order_retry_count: int = Field(
        default=3, ge=0, le=5, description="Maximum bounded retries on failed orders"
    )
    ce_hedge_instrument: str | None = Field(
        default=None, description="Tradingsymbol of CE protective hedge (optional override)"
    )
    pe_hedge_instrument: str | None = Field(
        default=None, description="Tradingsymbol of PE protective hedge (optional override)"
    )
    ce_hedge_quantity: int = Field(
        default=50, gt=0, description="Hedge CE quantity, must match or exceed short quantity"
    )
    pe_hedge_quantity: int = Field(
        default=50, gt=0, description="Hedge PE quantity, must match or exceed short quantity"
    )
    live_or_paper_mode: str = Field(
        default="PAPER", description="Execution mode: PAPER or LIVE"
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

