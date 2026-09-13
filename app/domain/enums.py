from enum import Enum


class UserStatus(str, Enum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"


class BrokerCode(str, Enum):
    ZERODHA = "ZERODHA"


class TokenStatus(str, Enum):
    VALID = "VALID"
    EXPIRED = "EXPIRED"


class BrokerStatus(str, Enum):
    CONNECTED = "CONNECTED"
    UNAVAILABLE = "UNAVAILABLE"


class RunMode(str, Enum):
    PAPER = "PAPER"
    LIVE = "LIVE"


class RunStatus(str, Enum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    EXITED = "EXITED"
    COMPLETED = "COMPLETED"


class LegType(str, Enum):
    SHORT_CE = "SHORT_CE"
    SHORT_PE = "SHORT_PE"
    HEDGE_CE = "HEDGE_CE"
    HEDGE_PE = "HEDGE_PE"


class OptionType(str, Enum):
    CE = "CE"
    PE = "PE"


class LegStatus(str, Enum):
    PLANNED = "PLANNED"
    OPEN = "OPEN"
    PARTIALLY_CLOSED = "PARTIALLY_CLOSED"
    CLOSED = "CLOSED"


class OrderGroupType(str, Enum):
    ENTRY = "ENTRY"
    REBALANCE = "REBALANCE"
    EXIT = "EXIT"


class OrderGroupStatus(str, Enum):
    PLANNED = "PLANNED"
    SUBMITTING = "SUBMITTING"
    RECONCILING = "RECONCILING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REQUIRES_ATTENTION = "REQUIRES_ATTENTION"


class OrderOperation(str, Enum):
    ENTRY = "ENTRY"
    REBALANCE_EXIT = "REBALANCE_EXIT"
    REBALANCE_ENTRY = "REBALANCE_ENTRY"
    HEDGE = "HEDGE"
    EXIT = "EXIT"


class OrderStatus(str, Enum):
    PLANNED = "PLANNED"
    SUBMISSION_FAILED = "SUBMISSION_FAILED"
    ACCEPTED = "ACCEPTED"
    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    UNKNOWN = "UNKNOWN"


class TransactionType(str, Enum):
    BUY = "BUY"
    SELL = "SELL"


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class FillSource(str, Enum):
    BROKER = "BROKER"
    SIMULATED = "SIMULATED"


class ActionReason(str, Enum):
    ENTRY = "ENTRY"
    PREMIUM_IMBALANCE = "PREMIUM_IMBALANCE"
    INDIVIDUAL_LEG_STOP = "INDIVIDUAL_LEG_STOP"
    OVERALL_STOP_LOSS = "OVERALL_STOP_LOSS"
    TARGET_ACTIVATION = "TARGET_ACTIVATION"
    TRAILING_STOP = "TRAILING_STOP"
    MANUAL_EXIT = "MANUAL_EXIT"
    COMPLETION = "COMPLETION"
    OPERATIONAL_FAILURE = "OPERATIONAL_FAILURE"


class EventSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class RebalanceStatus(str, Enum):
    PLANNED = "PLANNED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"

