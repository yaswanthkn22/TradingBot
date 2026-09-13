from abc import ABC, abstractmethod
from enum import Enum
from typing import Any

from pydantic import BaseModel

from app.domain.enums import ActionReason, OptionType


class DecisionType(str, Enum):
    NO_ACTION = "NO_ACTION"
    REBALANCE = "REBALANCE"
    EXIT = "EXIT"


class StrategyDecision(BaseModel):
    decision_type: DecisionType
    action_reason: ActionReason
    message: str = ""
    details: dict[str, Any] = {}


class CandidateStrike(BaseModel):
    strike: float
    option_type: OptionType
    tradingsymbol: str
    instrument_token: str
    ltp: float
    average_price: float = 0.0
    open_interest: float = 0.0
    is_safe: bool = True
    rejection_reason: str | None = None
    imbalance_error: float = 0.0


class Strategy(ABC):
    @classmethod
    @abstractmethod
    def code(cls) -> str:
        """Returns the registered code for this strategy."""
        pass

    @abstractmethod
    def validate_configuration(self, parameters: dict[str, Any]) -> Any:
        """Validates configuration parameters and returns typed schema."""
        pass

    @abstractmethod
    def build_entry_plan(self, context: dict[str, Any]) -> dict[str, Any]:
        """Builds initial short and hedge leg instructions based on market state."""
        pass

    @abstractmethod
    def evaluate(self, context: dict[str, Any]) -> StrategyDecision:
        """Evaluates ticks and current positions against strategy rules."""
        pass

    @abstractmethod
    def build_exit_plan(self, context: dict[str, Any], reason: ActionReason) -> dict[str, Any]:
        """Builds plan to close all active exposure."""
        pass

