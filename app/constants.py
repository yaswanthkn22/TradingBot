"""
TradingBot Global Constants.
Centralizes all magic numbers, default configuration parameters,
instrument tokens, and system polling intervals.
"""

# NIFTY Index Constants
NIFTY_INDEX_TOKEN: int = 256265
NIFTY_INDEX_SYMBOL: str = "NSE:NIFTY 50"
NIFTY_UNDERLYING_NAME: str = "NIFTY"
NIFTY_STRIKE_STEP: float = 50.0
DEFAULT_FALLBACK_SPOT: float = 25000.0

# Positional Strangle Default Strategy Parameters
DEFAULT_POSITION_QUANTITY: int = 50  # Default position units (1 lot)
DEFAULT_STRIKE_WINDOW_SIZE: int = 40  # 40 strikes above & below ATM
DEFAULT_TARGET_POINTS: float = 50.0  # 50 combined points decay target
DEFAULT_OVERALL_STOP_LOSS_POINTS: float = 25.0  # 25 combined points stop loss
DEFAULT_TRAILING_ACTIVATION_POINTS: float = 40.0  # 80% of 50-pt target = 40 pts
DEFAULT_TRAILING_ACTIVATION_PERCENTAGE: float = 0.80  # 80% of target points
DEFAULT_TRAILING_LOCK_PERCENTAGE: float = 80.0  # 80% locked of peak profit
DEFAULT_INDIVIDUAL_LEG_STOP_LOSS_PERCENTAGE: float = 50.0  # 50% increase triggers individual leg stop
DEFAULT_IMBALANCE_THRESHOLD: float = 40.0  # 40% premium divergence threshold
DEFAULT_MAXIMUM_REBALANCES: int = 5
DEFAULT_ORDER_RETRY_COUNT: int = 3
DEFAULT_DAY_AVERAGE_THRESHOLD: float = 150.0  # Safety rule 3: day-average threshold

# Worker Engine & Polling Intervals
DEFAULT_PNL_SNAPSHOT_INTERVAL_SECONDS: float = 5.0
DEFAULT_WORKER_POLL_INTERVAL_SECONDS: float = 1.0
